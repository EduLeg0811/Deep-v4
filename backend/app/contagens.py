"""As contagens da base de entrada (docs/DECISOES.md, 0001, leitura da língua).

A formação da base de entrada é o único lugar que lê o corpus. Além dos trechos (bases.py e as etapas de busca), ela
conta, em cada obra, as formas que a pesquisa precisa (termo, variantes, família, derivados) e acha a posição do
primeiro parágrafo com o termo em cada obra — só números e posições, sem trazer trechos. Neologia, família, Termos
Associados e Cronologia leem estes números daqui, não do MainServer.

Módulo leve (só o cliente do MainServer e o tesauro local), para quem conta não importar a pesquisa inteira.
"""
from __future__ import annotations

import logging
import threading
from typing import Any

from . import corpus_gate, mainserver as ms

log = logging.getLogger("deepresearch.contagens")

_TOTALS: dict[str, int] = {}
_TOTALS_LOCK = threading.Lock()


def scoped_counts(forms: list[str], sources: list[str]) -> dict[str, int]:
    """Parágrafos com cada forma, somadas as obras dadas (o tesauro local pergunta ao MainServer)."""
    from .thesaurus import service

    return service.corpus_stats().scoped_counts(forms, sources)


def warm_vocab() -> None:
    """Carrega o vocabulário do corpus (em cache no tesauro): a família pelo radical o lê (1.5.000)."""
    from .thesaurus import service

    service.corpus_stats().vocab()


def words_with_root(root: str, prefixed=lambda before: False) -> dict[str, int]:
    """1.5.000: as palavras do vocabulário do corpus inteiro (sem acento, como o FTS5 as guarda) que começam pelo
    radical ou que o têm depois de um prefixo (`prefixed(o que vem antes)`), com os parágrafos de cada uma."""
    from .thesaurus import service

    stats = service.corpus_stats()
    vocab = stats.vocab()
    out = {w: vocab[w] for w in stats.words_with_prefix(root)}
    for w, n in vocab.items():
        i = w.find(root)
        if i > 0 and prefixed(w[:i]):
            out[w] = n
    return out


def words_with_suffix(ends: set[str], prefixed) -> dict[str, int]:
    """1.5.024: palavras prefixadas do vocabulário cujo final coincide com uma das formas-alvo (`ends`) e cujo
    prefixo é validado por `prefixed(antes, fim)` — usado para cabeças curtas de 4 letras (ex.: «soma», «foco»)."""
    from .thesaurus import service

    vocab = service.corpus_stats().vocab()
    return {
        w: n for w, n in vocab.items()
        if any(w.endswith(t) and len(w) > len(t) and prefixed(w[:-len(t)], t) is not None for t in ends)
    }


def counts_by_source(forms: list[str], sources: list[str]) -> dict[str, dict[str, int]]:
    """Parágrafos com cada forma, obra por obra (~50 ms por obra)."""
    forms = list(dict.fromkeys(f for f in forms if f))
    if not forms or not sources:
        return {}
    out: dict[str, dict[str, int]] = {}
    def one(s: str) -> tuple[str, dict[str, int] | None]:
        try:
            return s, {k: int(v or 0) for k, v in (scoped_counts(forms, [s]) or {}).items()}
        except Exception:  # noqa: BLE001
            log.warning("Contagem indisponível em %s", s, exc_info=True)
            return s, None

    for s, res in ms.map_io(one, sources):
        if res is not None:
            out[s] = res
    return out


def form_total(form: str, sources: tuple[str, ...]) -> int:
    """Parágrafos com `form` nas obras `sources` (a medida do genérico dos Termos Associados)."""
    try:
        corpus = ms.corpus_fingerprint() or ""
    except ms.SERVICE_ERRORS:
        corpus = ""
    key = f"{corpus}|{form}|{','.join(sources)}"
    with _TOTALS_LOCK:
        if key in _TOTALS:
            return _TOTALS[key]
    try:
        total = int(scoped_counts([form], list(sources)).get(form) or 0)
    except Exception:  # noqa: BLE001
        log.warning("Total de %r indisponível", form, exc_info=True)
        return 0
    with _TOTALS_LOCK:
        _TOTALS[key] = total
    return total


def first_paragraph(forms: list[str], source: str, scan: int) -> dict[str, Any]:
    """A posição do parágrafo mais antigo com o termo numa obra (na ordem dela; `scan` registros nas datadas) e o
    total: a Cronologia lê a obra, o ano e o total; o trecho só entra se estiver na base canônica."""
    return corpus_gate.lingua.occurrences_ordered(forms[0], forms[1:], [source], scan)

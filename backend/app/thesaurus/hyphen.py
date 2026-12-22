"""As formas que o vocabulário do MainServer devolve coladas: o hífen e os parênteses.

O texto de busca do MainServer (`__match_norm`) apaga a pontuação: «Paradireito-Paradever» vira «paradireitoparadever»
e «paradireitólogo(a)» vira «paradireitologoa», palavras que o corpus nunca escreveu. O tesauro, montado sobre esse
vocabulário, guarda a forma colada, e o app a mostrava assim. A correção fica toda aqui (o MainServer não muda):

- hífen: a forma colada é a junção de duas palavras (ou mais, até MAX_PARTS: «reurbex-ofiex-transmigrex») que o
  tesauro conhece, e o corpus traz essas palavras em sequência pelo menos tantas vezes quanto a forma colada (então
  toda ocorrência dela é o hífen). A forma passa a ser
  «paradireito-paradever»: acha os mesmos parágrafos, porque o MainServer também apaga o hífen da consulta, e a contagem
  casa as duas palavras em sequência. Palavra de fato unida («tenepessografia», «assedioextrafísico») fica como está.
- parênteses: «x(a)», a marca de gênero, conferida no texto de alguns parágrafos da forma colada. Só a grafia exibida
  muda (`display`): a forma colada segue sendo a que busca e conta (a grafia com parênteses conta zero no MainServer).
- acentos: a grafia exibida leva os acentos das palavras que o tesauro conhece («conscin-líder»).

A tabela é calculada uma vez por versão do tesauro (data e tamanho) e gravada ao lado dele (`thesaurus_spelling.json`):
as consultas só a leem. `display_map` dá a grafia de exibição das formas de uma pesquisa já gravada (as antigas,
de antes da correção, guardam as coladas).
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
from typing import Any, Iterable

from ..storage import write_text_atomic
from .config import THESAURUS_PATH

log = logging.getLogger("deepresearch.thesaurus")

MIN_PART = 3
MAX_PARTS = 4  # «reurbex-ofiex-transmigrex» (o trinômio) tem 3; mais que 4 não aparece no tesauro
GENDER = ("a", "as")
GENDER_SAMPLE = 8  # parágrafos da forma colada lidos para conferir os parênteses
TABLE_PATH = THESAURUS_PATH.with_name("thesaurus_spelling.json")
TABLE_VERSION = 4  # sobe quando a tabela muda de conteúdo

_lock = threading.Lock()
_words: tuple[int, frozenset[str]] | None = None
_done: dict[str, str] = {}  # rejoin fora da tabela: forma colada → grafia (com hífen ou a mesma)
_table: tuple[str, dict[str, dict[str, str]]] | None = None
_failed: tuple[str, float] | None = None  # sem o MainServer: não tenta de novo antes de RETRY_S
RETRY_S = 60.0


def _known(th: Any) -> frozenset[str]:
    """As palavras simples do tesauro (termos-cabeça e formas), sem acento."""
    global _words
    with _lock:
        if _words is None or _words[0] != id(th):
            out: set[str] = set()
            for k, e in th.terms.items():
                if " " not in k:
                    out.add(k)
                for f in e.get("forms") or []:
                    w = f.get("form") or ""
                    if w and " " not in w and "-" not in w:
                        out.add(w)
            _words = (id(th), frozenset(out))
        return _words[1]


def _splits(form: str, known: frozenset[str], parts: int = MAX_PARTS) -> list[tuple[str, ...]]:
    """As divisões da forma em 2 a `parts` palavras que o tesauro conhece («reurbexofiextransmigrex» →
    («reurbex», «ofiex», «transmigrex»))."""
    out: list[tuple[str, ...]] = []
    for i in range(MIN_PART, len(form) - MIN_PART + 1):
        head, rest = form[:i], form[i:]
        if head not in known:
            continue
        if rest in known:
            out.append((head, rest))
        if parts > 2:
            out += [(head, *tail) for tail in _splits(rest, known, parts - 1)]
    return out


def _decide(forms: list[str], known: frozenset[str], counts_of) -> dict[str, str]:
    """Forma colada → «a-b» (só as que são junção por hífen)."""
    cands = {f: _splits(f, known) for f in forms}
    cands = {f: ss for f, ss in cands.items() if ss}
    phrases = sorted({" ".join(s) for ss in cands.values() for s in ss})
    if not phrases:
        return {}
    counts = counts_of([*cands, *phrases])
    out = {}
    for f, ss in cands.items():
        glued = int(counts.get(f) or 0)
        ok = [(int(counts.get(" ".join(s)) or 0), s) for s in ss]
        ok = [x for x in ok if x[0] > 0 and x[0] >= glued]
        # mais de uma divisão possível: a de mais ocorrências; empate, a de menos partes e, depois, a de partes mais
        # equilibradas
        best = max(ok, key=lambda x: (x[0], -len(x[1]), min(map(len, x[1])))) if ok else None
        if best:
            out[f] = "-".join(best[1])
    return out


def _accent(form: str) -> str:
    """A grafia com os acentos das palavras que o tesauro conhece, parte a parte («conscin-lider» → «conscin-líder»)."""
    from .. import family

    known = family.known_words()

    def word(w: str) -> str:
        v = known.get(w) or (known[w[:-1]] + "s" if w.endswith("s") and w[:-1] in known else w)
        return re.sub(r"[^\w-]", "", v) or w

    return "-".join(word(p) for p in form.split("-"))


def _gender(forms: list[str], known: frozenset[str]) -> dict[str, str]:
    """Forma colada → «x(a)», conferida no texto: a palavra aparece seguida da marca de gênero entre parênteses."""
    from .. import corpus_gate
    from ..textutil import strip_accents

    out = {}
    for f in forms:
        g = next((g for g in GENDER if f.endswith("o" + g) and f[:-len(g)] in known), None)
        if not g:
            continue
        stem = f[:-len(g)]
        try:
            rows = corpus_gate.lingua.occurrences_forms(f, [], GENDER_SAMPLE).get("results") or []
        except Exception:  # noqa: BLE001
            log.warning("Grafia de %r: busca indisponível", f, exc_info=True)
            continue
        pat = re.compile(rf"\b{re.escape(stem)}\s*\(\s*{g}\s*\)", re.I)
        if any(pat.search(strip_accents(str(r.get("text") or "")).replace("*", "")) for r in rows):
            out[f] = f"{stem}({g})"
    return out


def _signature(th: Any) -> str:
    return f"v{TABLE_VERSION}|{(th.meta or {}).get('built_at') or ''}|{len(th)}"


def build_table(th: Any) -> dict[str, dict[str, str]]:
    """{forma: {"form": grafia que busca, "display": grafia exibida}} de todas as formas do tesauro (as frases, só a exibida)."""
    from .equivalencia import grafia_do_corpus
    from .service import corpus_stats

    known = _known(th)
    forms = sorted({f["form"] for e in th.terms.values() for f in e.get("forms") or []
                    if f.get("form") and " " not in f["form"] and "-" not in f["form"]})
    joined = _decide(forms, known, corpus_stats().doc_counts)
    gender = _gender([f for f in forms if f not in joined], known)
    table: dict[str, dict[str, str]] = {}
    for f, h in joined.items():
        entry = {"form": h, "display": _accent(h)}
        table[f] = entry
        table[h] = {"display": entry["display"]}  # a forma já com hífen (pesquisas novas) também ganha os acentos
    for f, d in gender.items():
        table[f] = {"display": _accent(d.split("(")[0]) + d[d.index("("):]}
    phrases = {f["form"] for e in th.terms.values() for f in [*(e.get("forms") or []), *(e.get("related") or [])] if " " in f["form"]}
    for f in phrases:
        if (shown := grafia_do_corpus(f)) != f:
            table[f] = {"display": shown}
    return table


def table(th: Any) -> dict[str, dict[str, str]]:
    """A tabela desta versão do tesauro: da memória, do disco ou calculada (e gravada) agora."""
    global _table, _failed
    sig = _signature(th)
    with _lock:
        if _table is not None and _table[0] == sig:
            return _table[1]
        if _failed is not None and _failed[0] == sig and time.monotonic() - _failed[1] < RETRY_S:
            return {}
    data: dict[str, dict[str, str]] | None = None
    try:
        saved = json.loads(TABLE_PATH.read_text(encoding="utf-8"))
        if saved.get("signature") == sig:
            data = saved.get("forms") or {}
    except FileNotFoundError:
        pass
    except Exception:  # noqa: BLE001
        log.warning("Tabela de grafias ilegível; recalculando", exc_info=True)
    if data is None:
        try:
            data = build_table(th)
        except Exception:  # noqa: BLE001  (sem o MainServer: sem correção; tenta de novo depois de RETRY_S)
            log.warning("Tabela de grafias indisponível", exc_info=True)
            with _lock:
                _failed = (sig, time.monotonic())
            return {}
        try:
            write_text_atomic(TABLE_PATH, json.dumps({"signature": sig, "forms": data}, ensure_ascii=False))
        except OSError:
            log.warning("Tabela de grafias não gravada", exc_info=True)
    with _lock:
        _table = (sig, data)
    return data


def rejoin(forms: Iterable[str], th: Any) -> dict[str, str]:
    """Forma colada → «a-b», para as que são junção por hífen. A tabela do tesauro primeiro; o que não estiver nela
    (forma de fora do tesauro) é decidido agora, com a mesma regra."""
    from .service import corpus_stats

    forms = list(dict.fromkeys(forms))
    tab = table(th)
    out = {f: tab[f]["form"] for f in forms if "form" in tab.get(f, {})}
    todo = [f for f in forms if f and f not in tab and " " not in f and "-" not in f and f not in _done]
    if todo:
        try:
            fix = _decide(todo, _known(th), corpus_stats().doc_counts)
        except Exception:  # noqa: BLE001  (sem a contagem, as formas seguem como vieram)
            log.warning("Formas com hífen: contagem indisponível", exc_info=True)
            fix = None
        if fix is not None:
            with _lock:
                for f in todo:
                    _done[f] = fix.get(f, f)
    out.update({f: _done[f] for f in forms if _done.get(f, f) != f})
    return out


def apply(form_dicts: Iterable[dict[str, Any]], th: Any) -> None:
    """No lugar: a forma colada por hífen vira a com hífen (a original fica em `glued`); a grafia exibida, quando
    difere (acentos, parênteses), vai em `display`."""
    items = [d for d in form_dicts if isinstance(d, dict) and d.get("form")]
    fix = rejoin([d["form"] for d in items], th)
    tab = table(th)
    for d in items:
        if d["form"] in fix:
            d["glued"] = d["form"]
            d["form"] = fix[d["form"]]
        shown = (tab.get(d["form"]) or tab.get(d.get("glued") or "") or {}).get("display")
        if shown and shown != d["form"]:
            d["display"] = shown


def display_map(data: Any, th: Any | None = None) -> dict[str, str]:
    """A grafia de exibição de toda forma do tesauro que aparece em `data` (o resultado de uma pesquisa, a resposta de
    uma consulta): {forma: grafia}. Só lê a tabela."""
    if th is None:
        from .service import current
        th = current()
    tab = table(th)
    if not tab:
        return {}
    out: dict[str, str] = {}

    def walk(x: Any) -> None:
        if isinstance(x, str):
            if len(x) < 64:
                e = tab.get(x)
                if e and e.get("display") and e["display"] != x:
                    out[x] = e["display"]
        elif isinstance(x, dict):
            for k, v in x.items():
                walk(k)
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(data)
    return out

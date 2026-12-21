"""O entorno de um trecho citado: os parágrafos antes e depois dele, na ordem do corpus (painel de citações).

`row` e `paragraph` são posições dentro de uma revisão do corpus. O entorno só abre quando a fonte está no catálogo
atual, a revisão do trecho é a atual, confirmada no MainServer antes e depois da leitura (sem revisão, sem
confirmação ou com troca no meio, não abre) e, se o trecho tem ID nativo (`recordId`), o parágrafo nessa posição
traz exatamente esse ID. Fora disso, a tela mostra o texto salvo do trecho. O cache do primeiro parágrafo de cada
obra é por revisão."""
from __future__ import annotations

import re
import threading
from typing import Any

from . import corpus_gate, mainserver as ms

EXTRA_MAX = 40  # parágrafos unidos ao trecho, a qualquer distância: o enunciado de uma lista longa fica longe do item
CONTEXT_MAX = 5  # parágrafos de cada lado; a interface recorta o que mostra

# id do primeiro parágrafo de cada obra (os ids de uma obra são seguidos), por (revisão, obra)
_first: dict[tuple[str | None, str], int] = {}
_lock = threading.Lock()
OUTRA_REVISAO = "trecho de outra revisão do corpus: as posições dele não valem na revisão atual"
SEM_REVISAO = "trecho sem a revisão do corpus em que foi lido: a posição dele não pode ser conferida"
FORA_DO_CATALOGO = "fonte fora do corpus atual"
OUTRO_REGISTRO = "o trecho nessa posição do corpus não é mais o citado"
SEM_CONFIRMACAO = "a revisão atual do corpus não pôde ser conferida no MainServer"
SEM_LEITURA = "o MainServer não respondeu à leitura do entorno"
MUDOU_NA_LEITURA = "o corpus mudou de revisão durante a leitura do entorno"


def parse_row(row: Any) -> tuple[int, tuple[int, int] | None] | None:
    """Número do parágrafo na obra e, nos trechos de livro («402:0-398»), o pedaço citado dele. None sem posição
    («verbete:402», vazio)."""
    if isinstance(row, bool):
        return None
    if isinstance(row, int):
        return (row, None) if row > 0 else None
    m = re.fullmatch(r"\s*(\d+)(?::(\d+)-(\d+))?\s*", str(row or ""))
    if not m or int(m[1]) <= 0:
        return None
    return int(m[1]), ((int(m[2]), int(m[3])) if m[2] else None)


def _first_id(source: str, revision: str | None = None) -> int | None:
    """O id do primeiro parágrafo da obra na `revision` (padrão: a do catálogo em cache)."""
    key = (revision or ms.corpus_fingerprint(), source)
    with _lock:
        if key in _first:
            return _first[key]
    rows = corpus_gate.apoio.paragraphs(source, 0, 1)
    if not rows:
        return None
    first = int(rows[0]["id"]) - int(rows[0].get("paragraph") or 1) + 1
    with _lock:
        _first[key] = first
    return first


def integrity_sample(source: str, after_id: int, limit: int) -> list[dict[str, Any]]:
    """Lê uma página para conferir localizadores e texto, para o diagnóstico editorial da obra."""
    return corpus_gate.apoio.paragraphs(source, after_id, limit)


def fetch_paragraphs(source: str, wanted: list[int], revision: str | None = None) -> dict[int, dict[str, Any]]:
    """Busca em lote os parágrafos pedidos de uma obra (agrupa faixas próximas numa só chamada)."""
    nums = sorted({int(p) for p in wanted if isinstance(p, int) and p > 0})
    if not source or not nums:
        return {}
    valid_sources = {None, source}
    first = _first_id(source, revision)
    if first is None:
        return {}
    ranges: list[list[int]] = []
    for p in nums:
        if not ranges or p - ranges[-1][1] > 25:
            ranges.append([p, p])
        else:
            ranges[-1][1] = p
    out: dict[int, dict[str, Any]] = {}
    for lo, hi in ranges:
        rows = corpus_gate.apoio.paragraphs(source, first + lo - 2, hi - lo + 1)
        for r in rows:
            if r.get("sourceId") not in valid_sources:
                continue
            num = int(r.get("paragraph") or 0)
            if lo <= num <= hi:
                out[num] = r
    return out


def _context_paragraph(row: dict[str, Any], paragraph: int, cited: bool, source: str) -> dict[str, Any]:
    record_id = row.get("recordId")
    return {"paragraph": paragraph, "title": row.get("title") or "", "text": row.get("text") or "", "cited": cited,
            **({"recordId": record_id} if source == "ec-all" and record_id else {})}


def context(source: str, row: Any, n: int = CONTEXT_MAX, extra: list[int] | None = None,
            revision: str | None = None, record_id: str | None = None,
            confirm_within: float = 0.0) -> dict[str, Any]:
    """O parágrafo `row` da obra com até `n` vizinhos de cada lado (mais eventuais `extra` unidos): {available,
    paragraphs:[{paragraph, title, text, cited}], span?}. available=False sem posição, com a fonte fora do catálogo,
    sem `revision`, com ela diferente da revisão atual, sem como confirmar a atual, com troca de revisão durante a
    leitura, com `record_id` que o parágrafo da posição não traz exatamente, ou se o corpus não confirmar o número.
    A revisão atual é confirmada no MainServer (`confirm_within` segundos de tolerância; 0 consulta agora) antes da
    leitura e de novo depois dela. Uma falha do MainServer na leitura também deixa o entorno indisponível."""
    pos = parse_row(row)
    if not source or not pos:
        return {"available": False, "reason": "sem posição no corpus"}
    if not revision:
        return {"available": False, "reason": SEM_REVISAO}
    try:
        current = ms.confirmed_fingerprint(confirm_within)
    except ms.SERVICE_ERRORS:
        return {"available": False, "reason": SEM_CONFIRMACAO}
    if source not in ms.lexical_catalog()["ids"]:
        return {"available": False, "reason": FORA_DO_CATALOGO}
    if not current or revision != current:
        return {"available": False, "reason": OUTRA_REVISAO}
    num, span = pos
    n = max(0, min(CONTEXT_MAX, int(n)))
    try:
        first = _first_id(source, current)
        if first is None:
            return {"available": False, "reason": "obra sem parágrafos"}
        start = max(1, num - n)
        rows = corpus_gate.apoio.paragraphs(source, first + start - 2, num - start + 1 + n)
        by_p: dict[int, dict[str, Any]] = {}
        cited_record: str | None = None
        for r in rows:
            if r.get("sourceId") not in (None, source):
                continue
            p = int(r.get("paragraph") or 0)
            if p > 0:
                by_p[p] = _context_paragraph(r, p, p == num, source)
                if p == num:
                    cited_record = str(r.get("recordId") or "") or None
        need_extra = [int(x) for x in (extra or []) if isinstance(x, int) and x > 0 and x not in by_p][:EXTRA_MAX]
        if num in by_p and need_extra:
            for p, r in fetch_paragraphs(source, need_extra, current).items():
                by_p.setdefault(p, _context_paragraph(r, p, p == num, source))
    except ms.SERVICE_ERRORS:
        return {"available": False, "reason": SEM_LEITURA}
    try:  # a leitura não diz a revisão: confere de novo depois dela
        after = ms.confirmed_fingerprint()
    except ms.SERVICE_ERRORS:
        return {"available": False, "reason": SEM_CONFIRMACAO}
    if after != current:
        return {"available": False, "reason": MUDOU_NA_LEITURA}
    if num not in by_p:  # numeração fora do esperado: não arrisca um entorno errado
        with _lock:
            _first.pop((current, source), None)
        return {"available": False, "reason": "parágrafo não localizado"}
    if record_id and record_id != cited_record:
        return {"available": False, "reason": OUTRO_REGISTRO}
    out = [by_p[p] for p in sorted(by_p)]
    return {"available": True, "paragraphs": out, **({"span": list(span)} if span else {})}

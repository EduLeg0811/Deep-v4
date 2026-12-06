"""O entorno de um trecho citado: os parágrafos antes e depois dele, na ordem do corpus (painel de citações)."""
from __future__ import annotations

import re
import threading
from typing import Any

from . import corpus_gate
from .encyclopedia import EC, EC_AUTHORS, EC_WV

CONTEXT_MAX = 5  # parágrafos de cada lado; a interface recorta o que mostra

_first: dict[str, int] = {}  # id do primeiro parágrafo de cada obra (os ids de uma obra são seguidos)
_lock = threading.Lock()


def _actual_source(source: str) -> str:
    s = str(source or "").strip().lower()
    return EC if s in (EC_WV, EC_AUTHORS) else source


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


def _first_id(source: str) -> int | None:
    actual = _actual_source(source)
    with _lock:
        if actual in _first:
            return _first[actual]
    rows = corpus_gate.apoio.paragraphs(actual, 0, 1)
    if not rows:
        return None
    first = int(rows[0]["id"]) - int(rows[0].get("paragraph") or 1) + 1
    with _lock:
        _first[actual] = first
    return first


def integrity_sample(source: str, after_id: int, limit: int) -> list[dict[str, Any]]:
    """Lê uma página para conferir localizadores e texto, para o diagnóstico editorial da obra."""
    return corpus_gate.apoio.paragraphs(_actual_source(source), after_id, limit)


def fetch_paragraphs(source: str, wanted: list[int]) -> dict[int, dict[str, Any]]:
    """Busca em lote os parágrafos pedidos de uma obra (agrupa faixas próximas numa só chamada)."""
    nums = sorted({int(p) for p in wanted if isinstance(p, int) and p > 0})
    if not source or not nums:
        return {}
    actual = _actual_source(source)
    valid_sources = {None, source, actual, str(source).lower(), str(actual).lower()}
    first = _first_id(actual)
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
        rows = corpus_gate.apoio.paragraphs(actual, first + lo - 2, hi - lo + 1)
        for r in rows:
            sid = r.get("sourceId")
            if sid not in valid_sources and (str(sid).lower() if sid is not None else None) not in valid_sources:
                continue
            num = int(r.get("paragraph") or 0)
            if lo <= num <= hi:
                out[num] = r
    return out


def context(source: str, row: Any, n: int = CONTEXT_MAX, extra: list[int] | None = None) -> dict[str, Any]:
    """O parágrafo `row` da obra com até `n` vizinhos de cada lado (mais eventuais `extra` unidos): {available,
    paragraphs:[{paragraph, title, text, cited}], span?}. Sem posição, ou se o corpus não confirmar o número,
    available=False."""
    pos = parse_row(row)
    if not source or not pos:
        return {"available": False, "reason": "sem posição no corpus"}
    actual = _actual_source(source)
    valid_sources = {None, source, actual, str(source).lower(), str(actual).lower()}
    num, span = pos
    n = max(0, min(CONTEXT_MAX, int(n)))
    first = _first_id(actual)
    if first is None:
        return {"available": False, "reason": "obra sem parágrafos"}
    start = max(1, num - n)
    rows = corpus_gate.apoio.paragraphs(actual, first + start - 2, num - start + 1 + n)
    by_p: dict[int, dict[str, Any]] = {}
    for r in rows:
        sid = r.get("sourceId")
        if sid not in valid_sources and (str(sid).lower() if sid is not None else None) not in valid_sources:
            continue
        p = int(r.get("paragraph") or 0)
        if p > 0:
            by_p[p] = {"paragraph": p, "title": r.get("title") or "", "text": r.get("text") or "", "cited": p == num}
    if num not in by_p:  # numeração fora do esperado: não arrisca um entorno errado
        with _lock:
            _first.pop(actual, None)
        return {"available": False, "reason": "parágrafo não localizado"}
    need_extra = [int(x) for x in (extra or []) if isinstance(x, int) and x > 0 and x not in by_p and abs(x - num) <= 30]
    if need_extra:
        for p, r in fetch_paragraphs(source, need_extra).items():
            by_p.setdefault(p, {"paragraph": p, "title": r.get("title") or "", "text": r.get("text") or "", "cited": p == num})
    out = [by_p[p] for p in sorted(by_p)]
    return {"available": True, "paragraphs": out, **({"span": list(span)} if span else {})}

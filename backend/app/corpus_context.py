"""O entorno de um trecho citado: os parágrafos antes e depois dele, na ordem do corpus (painel de citações)."""
from __future__ import annotations

import re
import threading
from typing import Any

from . import mainserver as ms

CONTEXT_MAX = 5  # parágrafos de cada lado; a interface recorta o que mostra

_first: dict[str, int] = {}  # id do primeiro parágrafo de cada obra (os ids de uma obra são seguidos)
_lock = threading.Lock()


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
    with _lock:
        if source in _first:
            return _first[source]
    rows = ms.paragraphs(source, 0, 1)
    if not rows:
        return None
    first = int(rows[0]["id"]) - int(rows[0].get("paragraph") or 1) + 1
    with _lock:
        _first[source] = first
    return first


def context(source: str, row: Any, n: int = CONTEXT_MAX) -> dict[str, Any]:
    """O parágrafo `row` da obra com até `n` vizinhos de cada lado: {available, paragraphs:[{paragraph, title, text,
    cited}], span?}. Sem posição, ou se o corpus não confirmar o número do parágrafo, available=False."""
    pos = parse_row(row)
    if not source or not pos:
        return {"available": False, "reason": "sem posição no corpus"}
    num, span = pos
    n = max(0, min(CONTEXT_MAX, int(n)))
    first = _first_id(source)
    if first is None:
        return {"available": False, "reason": "obra sem parágrafos"}
    start = max(1, num - n)
    rows = ms.paragraphs(source, first + start - 2, num - start + 1 + n)
    out = [{"paragraph": int(r.get("paragraph") or 0), "title": r.get("title") or "", "text": r.get("text") or "",
            "cited": int(r.get("paragraph") or 0) == num}
           for r in rows if r.get("sourceId") in (None, source)]
    if not any(p["cited"] for p in out):  # numeração fora do esperado: não arrisca um entorno errado
        with _lock:
            _first.pop(source, None)
        return {"available": False, "reason": "parágrafo não localizado"}
    return {"available": True, "paragraphs": out, **({"span": list(span)} if span else {})}

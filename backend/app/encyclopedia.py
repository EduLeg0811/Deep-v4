"""Identifica as versões da Enciclopédia e os blocos de cada verbete no corpus oficial."""
from __future__ import annotations

import re
from typing import Any, Iterable

from .textutil import norm

EC = "ecwv"
EC_ALL = "ec-all"
EC_INDEXES = (EC, EC_ALL)
EC_LABEL = "Enciclopédia - Seleta WV"
EC_LABELS = {EC: EC_LABEL, EC_ALL: "Enciclopédia - Todos autores"}
DEFINOLOGIA = "definologia"


def ec_index(source_ids: Iterable[str] = ()) -> str:
    """A primeira fonte selecionada para leituras de um único verbete, com a Seleta como padrão."""
    return next((source for source in source_ids if source in EC_INDEXES), EC)


def entry_key(row: dict[str, Any]) -> str:
    """O verbete de um bloco da Seleta: `metadata.entry_id`, ou o título quando o registro não o traz."""
    md = row.get("metadata") or {}
    return str(md.get("entry_id") or row.get("entry_id") or md.get("title") or row.get("title") or "")


def is_definologia(row: dict[str, Any]) -> bool:
    """O bloco é a Definologia do verbete? Pelo `metadata.kind`; sem ele, pelo rótulo no começo do texto."""
    md = row.get("metadata") or {}
    kind = str(md.get("kind") or row.get("kind") or "").strip().lower()
    if kind:
        return kind == DEFINOLOGIA
    text = str(row.get("text") or md.get("text") or "").lstrip("*_ ").lower()
    return text.startswith("definologia")


def _data_iso(value: Any) -> str:
    """«28/12/2008» ou «2008-12-28» → «2008-12-28»; vazio se não for data."""
    txt = str(value or "").strip()
    if m := re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", txt):
        return f"{m[3]}-{m[2]}-{m[1]}"
    return txt if re.fullmatch(r"\d{4}-\d{2}-\d{2}", txt) else ""


def mesmo_verbete(title: Any, date: Any, verbete: dict[str, Any], source: str = EC) -> bool:
    """Confere a identidade em trechos legados que não trazem o ID do verbete."""
    if norm(verbete.get("title")) != norm(title):
        return False
    autor = norm(verbete.get("author"))
    if source == EC and autor and autor != "waldo vieira":
        return False
    data_bloco = _data_iso(date)
    return bool(data_bloco) and data_bloco == _data_iso(verbete.get("date"))

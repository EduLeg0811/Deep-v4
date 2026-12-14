"""A Enciclopédia da Conscienciologia no corpus oficial: a Seleta (`ecwv`), uma fonte só, com os verbetes em blocos.

Cada bloco é um parágrafo de um verbete: `metadata.entry_id` diz o verbete, `metadata.kind` a seção
(`definologia`, `sinonimologia`…). Quem lê verbetes (vitrine, Remissiologia, verbete do termo, verbetes do par,
grafo) agrupa os blocos por `entry_id`. Na Seleta, Waldo Vieira tem o crédito de editor; os blocos não trazem
autoria individual.

O complemento do verbete inteiro (frase enfática, Questionologia…) vem da Verbetoteca do MainServer
(`/api/lexical/verbetes/search`), outra base: quem o mostra diz a proveniência (`VERBETOTECA`)."""
from __future__ import annotations

from typing import Any, Iterable

EC = "ecwv"
EC_INDEXES = (EC,)
EC_LABEL = "Enciclopédia — Seleta"
VERBETOTECA = "Verbetoteca"
DEFINOLOGIA = "definologia"


def ec_index(source_ids: Iterable[str] = ()) -> str:
    """A Enciclopédia da pesquisa: a Seleta (a única no corpus oficial)."""
    return EC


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

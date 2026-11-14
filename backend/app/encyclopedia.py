"""A Enciclopédia da Conscienciologia nas suas três divisões: a inteira (`ec`), só a de Waldo Vieira (`ec_wv`) e a dos
demais autores (`ec_authors`). Quem busca verbetes por conta própria (vitrine, Remissiologia, verbete do termo, verbetes
do par, grafo) segue a divisão escolhida nas obras."""
from __future__ import annotations

from typing import Any, Iterable

from .textutil import norm

EC, EC_WV, EC_AUTHORS = "ec", "ec_wv", "ec_authors"
EC_INDEXES = (EC, EC_AUTHORS, EC_WV)
ENC_MODE_INDEX = {"wv": EC_WV, "authors": EC_AUTHORS, "all": EC}
WV_AUTHOR = norm("Waldo Vieira")


def ec_index(source_ids: Iterable[str]) -> str:
    """A divisão da Enciclopédia entre as obras da pesquisa; sem nenhuma, a inteira."""
    return next((i for i in source_ids if i in EC_INDEXES), EC)


def mode_index(enc_mode: str | None, source_ids: Iterable[str]) -> str:
    """A divisão da Enciclopédia pelo ajuste `encMode` (`wv` / `authors` / `all`), ou pelas obras selecionadas."""
    return ENC_MODE_INDEX.get(enc_mode or "", "") or ec_index(source_ids)


def in_division(row: dict[str, Any], index: str) -> bool:
    """O registro (de qualquer índice da Enciclopédia) pertence à divisão? O índice semântico só tem a inteira: o
    autor, que vem em cada registro, separa as divisões."""
    if index not in (EC_WV, EC_AUTHORS):
        return True
    author = norm(str((row.get("metadata") or {}).get("author") or row.get("author") or ""))
    return (author == WV_AUTHOR) == (index == EC_WV)

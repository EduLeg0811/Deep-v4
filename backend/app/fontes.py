"""As fontes da pesquisa léxica: o catálogo oficial do MainServer (`/api/lexical/sources`), os rótulos que a tela
mostra, a migração dos IDs antigos das preferências e a validação de uma seleção.

O catálogo é a referência: `sources[].indexId` seleciona e consulta as fontes, `documents[].metadata` descreve as
obras e `corpusFingerprint` identifica a revisão. Os documentos que só aparecem no inventário (`documents` sem
fonte pesquisável) ficam fora do seletor.

Uma seleção tem três casos distintos:
- todas as fontes, de propósito: a lista com todos os IDs do catálogo (`todas()`);
- nenhuma fonte: a lista vazia, recusada (`SelecaoFontes`, `motivo="vazia"`);
- seleção inválida: algum ID fora do catálogo, recusada (`motivo="invalida"`), com os IDs da Enciclopédia antiga
  (`ec`, `ec_authors`) à parte (`motivo="retirada"`), para a tela pedir uma nova seleção.

As pesquisas salvas guardam os IDs e as posições da revisão em que rodaram: nada aqui as reescreve.
"""
from __future__ import annotations

from typing import Any, Iterable

from . import mainserver as ms
from .encyclopedia import EC_INDEXES, EC_LABELS

# Os IDs antigos das preferências com correspondência clara no catálogo oficial.
LEGADO: dict[str, str] = {
    "200teat": "tea",
    "700exp": "book-700-exp",
    "ec_wv": "ecwv",
    "lo": "lo-tab",
    "mini_arlindo": "mini-arlindo",
    "proexis": "prox",
    "proj": "projeciologia",
    "temas": "tc",
    "zefiro": "zf",
}
# As fontes legadas foram retiradas e as preferências antigas pedem nova seleção.
RETIRADAS: frozenset[str] = frozenset({"ec", "ec_authors"})

ROTULOS: dict[str, str] = {
    **EC_LABELS,
    "lo-tab": "Léxico de Ortopensatas — pensatas",
    "lo-intro": "Léxico de Ortopensatas — introdução",
}


class SelecaoFontes(ValueError):
    """Uma seleção de fontes que não vai ao MainServer: vazia, com ID desconhecido ou com fonte retirada."""

    def __init__(self, motivo: str, mensagem: str, ids: list[str] | None = None) -> None:
        super().__init__(mensagem)
        self.motivo, self.ids = motivo, list(ids or [])

    def detalhe(self) -> dict[str, Any]:
        return {"motivo": self.motivo, "mensagem": str(self), "ids": self.ids}


def migrar(ids: Iterable[Any]) -> tuple[list[str], list[str]]:
    """(os IDs com os antigos trocados pelos oficiais, sem repetir; os retirados que saíram da lista)."""
    out: list[str] = []
    retiradas: list[str] = []
    for raw in ids:
        s = str(raw or "").strip()
        if not s or s == "__none__":
            continue
        if s.lower() in RETIRADAS:
            retiradas.append(s.lower())
            continue
        s = LEGADO.get(s, LEGADO.get(s.lower(), s))
        if s not in out:
            out.append(s)
    return out, retiradas


def todas() -> list[str]:
    """Todos os IDs pesquisáveis do catálogo, na ordem dele."""
    return [str(s["indexId"]) for s in ms.lexical_sources()]


def validar(ids: Iterable[Any]) -> list[str]:
    """A seleção, se vai ao MainServer; senão, `SelecaoFontes`. Não migra: o ID antigo é inválido aqui."""
    lista = [str(s or "").strip() for s in ids]
    lista = list(dict.fromkeys(s for s in lista if s and s != "__none__"))
    retiradas = [s for s in lista if s.lower() in RETIRADAS]
    if retiradas:
        raise SelecaoFontes("retirada", "A fonte antiga da Enciclopédia foi retirada. Escolha EC-WV ou EC-ALL.", retiradas)
    if not lista:
        raise SelecaoFontes("vazia", "Nenhuma fonte selecionada.")
    enciclopedias = [s for s in lista if s in EC_INDEXES]
    if len(enciclopedias) > 1:
        raise SelecaoFontes("enciclopedia", "Escolha só uma versão da Enciclopédia, EC-WV ou EC-ALL.", enciclopedias)
    try:
        return ms.check_sources(lista)
    except ms.FonteInvalida:
        conhecidos = ms.lexical_catalog()["ids"]
        fora = [s for s in lista if s not in conhecidos]
        raise SelecaoFontes("invalida", f"Fonte fora do catálogo do corpus: {', '.join(fora)}.", fora) from None


def conferir(ids: Iterable[Any]) -> list[str]:
    """Como `validar`, mas a lista vazia passa (nas contagens e no tesauro ela é o corpus inteiro, de propósito) e
    «nenhuma obra» (`__none__`) segue como veio."""
    lista = [str(s or "").strip() for s in ids]
    if not any(s and s != "__none__" for s in lista):
        return ["__none__"] if "__none__" in lista else []
    return validar(lista)


def selecao_pesquisa(ids: Iterable[Any]) -> list[str]:
    """A seleção de uma pesquisa: `["__none__"]` (ou vazia) é «nenhuma obra», de propósito (a pesquisa segue sem
    trechos das obras); qualquer outro ID tem de estar no catálogo."""
    lista = [str(s or "").strip() for s in ids]
    if not any(s and s != "__none__" for s in lista):
        return ["__none__"] if "__none__" in lista else []
    return validar(lista)


def _documentos() -> dict[str, dict[str, Any]]:
    return {str(d.get("index_id")): dict(d.get("metadata") or {}) for d in ms.lexical_catalog()["documents"]}


def rotulos() -> dict[str, str]:
    """O rótulo de cada fonte pesquisável. Fontes de mesmo título (edições, recortes) levam o ano da edição."""
    sources = ms.lexical_sources()
    docs = _documentos()
    base = {str(s["indexId"]): str(s.get("label") or s["indexId"]) for s in sources}
    repetidos = {lab for lab in base.values() if list(base.values()).count(lab) > 1}
    out: dict[str, str] = {}
    for idx, lab in base.items():
        if idx in ROTULOS:
            out[idx] = ROTULOS[idx]
        elif lab in repetidos and docs.get(idx, {}).get("year"):
            out[idx] = f"{lab} ({docs[idx]['year']})"
        else:
            out[idx] = lab
    return out


def rotulo(index_id: str) -> str:
    """O rótulo de uma fonte; o próprio ID se o catálogo não responde ou não a tem."""
    try:
        return rotulos().get(index_id, index_id)
    except ms.SERVICE_ERRORS:
        return ROTULOS.get(index_id, index_id)


def descricao(index_id: str) -> dict[str, Any]:
    """O que a tela mostra da obra: edição pesquisada, ano dela, obra comum a várias fontes (`work_id`), parte e os
    créditos (na Seleta, Waldo Vieira é editor: os blocos não trazem autoria individual)."""
    md = _documentos().get(index_id, {})
    out = {k: md[k] for k in ("edition", "year", "work_id", "part", "record_model") if md.get(k) not in (None, "")}
    if md.get("credits"):
        out["credits"] = [{"role": c.get("role"), "name": c.get("name")} for c in md["credits"] if isinstance(c, dict)]
    return out

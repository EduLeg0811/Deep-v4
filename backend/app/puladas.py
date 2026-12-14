"""As etapas que os Ajustes desligam, num lugar só.

A pesquisa, ao ser criada, mostra estas etapas puladas no Painel com o motivo (`pipeline.Job`), e cada `start_*` da
pesquisa pergunta aqui antes de começar (`ResearchRun.pula`): a regra que pula na criação é a que pula na pesquisa.
"""
from __future__ import annotations

from typing import Any

from . import cards as cards_mod
from . import mainserver as ms
from .config import DEFAULTS


SEM_INDISPONIVEL = "sem índice semântico no MainServer"


def puladas(st: dict[str, Any]) -> dict[str, str]:
    """As etapas que os Ajustes desligam (id → motivo)."""
    out: dict[str, str] = {}
    kind = st.get("searchType") or "lexical"
    if kind == "lexical":
        out["semantica"] = "tipo de pesquisa léxica"
    elif not ms.semantic_available():
        out["semantica"] = SEM_INDISPONIVEL
    if st.get("researchMode") == "corpus":
        out.update(dict.fromkeys(("definologia", "canonica", "taxonomia", "modulos", "blocos", "tesauro", "neologia", "grafo"), "modo Busca Corpus"))
        if kind == "semantic":
            out["lexica"] = "tipo de pesquisa semântica"
    # na semântica a léxica ainda corre, sem lista: a base canônica lê os parágrafos com o termo (research.read_lex)
    if "__none__" in (st.get("sources") or []):
        out["grafo"] = "nenhuma obra selecionada"
    if st.get("multiMode") == "relation":
        out["blocos"] = "só a relação entre os conceitos"
    if int(st.get("showcaseTotal", DEFAULTS["showcaseTotal"]) or 0) <= 0:
        out["vitrines"] = "desativado nos Ajustes"
    # Ajuste «Aba em foco»: as etapas das outras abas nem começam
    focus = "aba desligada nos Ajustes (Abas)"
    if not cards_mod.tab_on("grafo", st):
        out["grafo"] = focus
    if not (cards_mod.tab_on("verbetes", st) or cards_mod.tab_on("pensatas", st)):
        out["vitrines"] = focus
    if not cards_mod.tab_on("neo", st):
        out["neologia"] = focus
    if not cards_mod.tab_on("taxonomia", st):
        out["taxonomia"] = focus
    return out

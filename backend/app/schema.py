"""A versão do esquema do `result.json` e a migração na leitura (ADR 0005).

As pesquisas gravadas antes da 1.6.000 usam nomes que saíram do código; aqui eles viram os de hoje quando a pesquisa
é lida (`pipeline.load_saved`), e o resto do código só conhece os nomes novos. O arquivo em disco não é reescrito: a
migração vale para cada leitura.

Esquema 2 (1.6.000):
- `sombra` → `ficha`, com os conceitos em `ficha.conceitos` (antes `sombra.ficha`);
- `blocosNovos` → `blocosProducao` (o custo dos lotes de cada conceito e a produção sob demanda).

Esquema 3 (1.6.003):
- a etapa `dossie` (a base canônica) → `canonica`;
- os ids de aba nos Ajustes gravados (`tabs`, `focusTab`): aprof → compreensao, inter → interrelacoes,
  cosmo → terminologia, lexexp → expandida (cards.ABAS_ANTIGAS);
- o card da Compreensão `dossie_blocos` → `sintese` (em `cardsBlocos` e em `result.sinteses`).
"""
from __future__ import annotations

from typing import Any

VERSAO = 3
CARDS_ANTIGOS = {"dossie_blocos": "sintese"}


def migrar(data: dict[str, Any] | None) -> dict[str, Any] | None:
    """Leva uma pesquisa gravada (o snapshot inteiro) ao esquema de hoje, no lugar; devolve o mesmo dicionário."""
    if not isinstance(data, dict):
        return data
    res = data.get("result")
    if not isinstance(res, dict) or int(res.get("schema") or 1) >= VERSAO:
        return data
    if int(res.get("schema") or 1) < 2:
        _v2(res)
    _v3(data, res)
    res["schema"] = VERSAO
    return data


def _v2(res: dict[str, Any]) -> None:
    if "sombra" in res and "ficha" not in res:
        old = res.pop("sombra") or {}
        res["ficha"] = {"conceitos": old.get("ficha") or {}, "versao": old.get("versao")}
    if "blocosNovos" in res and "blocosProducao" not in res:
        res["blocosProducao"] = res.pop("blocosNovos")


def _v3(data: dict[str, Any], res: dict[str, Any]) -> None:
    from .cards import aba_id

    for s in data.get("steps") or []:
        if isinstance(s, dict) and s.get("id") == "dossie":
            s["id"] = "canonica"
    st = data.get("settings")
    if isinstance(st, dict):
        if isinstance(st.get("tabs"), list):
            st["tabs"] = [aba_id(t) for t in st["tabs"]]
        if isinstance(st.get("focusTab"), str):
            st["focusTab"] = aba_id(st["focusTab"])
        if isinstance(st.get("cardsBlocos"), list):
            st["cardsBlocos"] = [CARDS_ANTIGOS.get(c, c) for c in st["cardsBlocos"]]
    for por_card in (res.get("sinteses") or {}).values():
        if isinstance(por_card, dict):
            for old, new in CARDS_ANTIGOS.items():
                if old in por_card and new not in por_card:
                    por_card[new] = por_card.pop(old)

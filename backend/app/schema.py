"""A versão do esquema do `result.json` (ADR 0005).

Desde a 1.6.004 o app só lê as pesquisas do esquema de hoje: as gravadas antes (sem `schema` ou com um menor) não
aparecem no histórico e não abrem; os arquivos ficam no disco até serem apagados. Não há migração: ao mudar um nome
gravado, sobe a versão, e as pesquisas anteriores saem de cena do mesmo jeito.
"""
from __future__ import annotations

from typing import Any

VERSAO = 4  # 4 (1.6.005): a Relação em blocos; aviso e composto no lugar de dossieNote e dossieComposite

# 1.6.007: o formato de um conceito é o mesmo nos dois lugares em que ele se grava: no topo do resultado (a pesquisa de
# um termo) e em cada `parts[i]` (a consulta de vários conceitos). As chaves abaixo são esse contrato; quem lê um
# conceito o pede a `conceito`/`conceitos`, sem saber onde ele está (tests/test_conceito.py confere os dois escritores).
CHAVES_CONCEITO = ("definologia", "glossary", "canon", "sense", "modules", "aviso", "neologia")


def conceitos(res: dict[str, Any], term: str) -> list[tuple[str, dict[str, Any]]]:
    """Os conceitos da pesquisa, (termo, onde estão os dados dele): as partes da consulta de vários conceitos ou, na de
    um termo, o próprio resultado com `term`."""
    parts = [(str(p.get("term") or ""), p) for p in res.get("parts") or []]
    return parts or [(term, res)]


def conceito(res: dict[str, Any], term: str) -> dict[str, Any]:
    """Os dados do conceito `term` (a parte dele; sem parte com esse termo, o próprio resultado)."""
    return next((p for p in res.get("parts") or [] if p.get("term") == term), res)


def atual(data: Any) -> bool:
    """A pesquisa gravada (o snapshot inteiro) é do esquema de hoje."""
    res = data.get("result") if isinstance(data, dict) else None
    return isinstance(res, dict) and res.get("schema") == VERSAO

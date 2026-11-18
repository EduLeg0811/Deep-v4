"""A versão do esquema do `result.json` (ADR 0005).

Desde a 1.6.004 o app só lê as pesquisas do esquema de hoje: as gravadas antes (sem `schema` ou com um menor) não
aparecem no histórico e não abrem; os arquivos ficam no disco até serem apagados. Não há migração: ao mudar um nome
gravado, sobe a versão, e as pesquisas anteriores saem de cena do mesmo jeito.
"""
from __future__ import annotations

from typing import Any

VERSAO = 4  # 4 (1.6.005): a Relação em blocos; aviso e composto no lugar de dossieNote e dossieComposite


def atual(data: Any) -> bool:
    """A pesquisa gravada (o snapshot inteiro) é do esquema de hoje."""
    res = data.get("result") if isinstance(data, dict) else None
    return isinstance(res, dict) and res.get("schema") == VERSAO

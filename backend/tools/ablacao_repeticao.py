"""Ablação das rotas da repetição (`conferencia.repeticao`) sobre os blocos gravados de uma auditoria.

Roda a repetição de hoje nos blocos finais de cada pesquisa gravada, com cada rota que leva um par à pergunta ligada
ou desligada, e conta os pares perguntados e os itens removidos. A diferença entre a variante completa e a que
desliga uma rota é o que só aquela rota traz. Pergunta à Decisions de verdade: precisa do MainServer de pé.

Uso (em `backend`):

    python -m tools.ablacao_repeticao ../benchmarks/auditoria-1.7.032 [saida.json]

`saida.json` guarda, por variante, os itens removidos de cada conceito (para ver quais itens só uma rota tira).
"""
from __future__ import annotations

import argparse
import copy
import json
from collections import Counter
from pathlib import Path
from typing import Any

from app import conferencia as c
from app.catalogo import BLOCOS

VARIANTES = ("completa", "sem_mesmo_trecho", "sem_inclusao", "sem_compostos", "so_cosseno")
_ORIGINAL = (c._mesmo_bloco_e_trecho, c.REPETIDO_INCLUSAO_COS, c.REPETIDO_COMPOSTO_COS)
_DESLIGADO = 9.0  # um cosseno acima do possível desliga a rota


def _aplicar(variante: str) -> None:
    c._mesmo_bloco_e_trecho, c.REPETIDO_INCLUSAO_COS, c.REPETIDO_COMPOSTO_COS = _ORIGINAL
    if variante in ("sem_mesmo_trecho", "so_cosseno"):
        c._mesmo_bloco_e_trecho = lambda a, b: False
    if variante in ("sem_inclusao", "so_cosseno"):
        c.REPETIDO_INCLUSAO_COS = _DESLIGADO
    if variante in ("sem_compostos", "so_cosseno"):
        c.REPETIDO_COMPOSTO_COS = _DESLIGADO


def medir(pasta: Path) -> tuple[dict[str, Counter[str]], dict[str, list[Any]]]:
    catalogo = "\n".join(f"- {b.id}: {b.responde} {b.fronteira}" for b in BLOCOS)
    totais = {v: Counter() for v in VARIANTES}
    removidos: dict[str, list[Any]] = {v: [] for v in VARIANTES}
    try:
        for arquivo in sorted(pasta.glob("*.json")):
            if arquivo.name == "summary.json":
                continue
            resultado = json.loads(arquivo.read_text(encoding="utf-8"))["result"]
            for termo, store in (resultado.get("blocos") or {}).items():
                inp = c.CONF_INPUT.replace("{termo}", termo).replace("{catalogo}", catalogo)
                for v in VARIANTES:
                    _aplicar(v)
                    s = copy.deepcopy(store)
                    alvo = c._conteudo(s, None)
                    antes = {(b, it["texto"]) for b in alvo for it in s[b]["itens"]}
                    reg = c.repeticao(s, alvo, inp)
                    depois = {(b, it["texto"]) for b in alvo for it in s[b]["itens"]}
                    totais[v].update(pares=reg.get("pares", 0), removidos=reg.get("removidos", 0),
                                     compostos=reg.get("compostos", 0), indisponivel=int(bool(reg.get("indisponivel"))),
                                     itens=len(antes))
                    removidos[v].append([termo, sorted(antes - depois)])
                print(termo, {v: (totais[v]["pares"], totais[v]["removidos"]) for v in VARIANTES}, flush=True)
    finally:
        _aplicar("completa")
    return totais, removidos


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("pasta", type=Path)
    p.add_argument("saida", type=Path, nargs="?")
    a = p.parse_args()
    totais, removidos = medir(a.pasta)
    print(json.dumps({v: dict(t) for v, t in totais.items()}, ensure_ascii=False, indent=1))
    if a.saida:
        a.saida.write_text(json.dumps(removidos, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

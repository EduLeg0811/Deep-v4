"""Catraca dos atributos soltos da pesquisa: `self.x = …` num método de `ResearchRun` ou dos mixins (`run_*.py`) que
não nasce no `__init__` nem é um descritor dos contêineres de `run_state.py`. Quem o lê depende da ordem das etapas.

Quando um sair (para um contêiner ou para `Tamanhos`), baixe o teto para o novo total.
"""
from __future__ import annotations

import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"
MODULOS = ("research.py", "run_context.py", "run_lexical.py", "run_side.py", "run_concept.py", "run_focus.py",
           "run_multi.py", "run_neology.py")

TETO = 14  # 08/12/2026: as chaves e os inícios das medidas de tempo, graph_on, rel_redo e o cache da semântica


def _soltos() -> set[str]:
    da_classe: set[str] = set()
    do_init: set[str] = set()
    gravados: set[str] = set()
    for nome in MODULOS:
        arvore = ast.parse((APP / nome).read_text(encoding="utf-8"))
        for cls in (n for n in arvore.body if isinstance(n, ast.ClassDef)):
            for node in cls.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    da_classe.add(node.name)
                elif isinstance(node, ast.Assign):
                    da_classe |= {t.id for t in node.targets if isinstance(t, ast.Name)}
                elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                    da_classe.add(node.target.id)
            for fn in (n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))):
                for n in ast.walk(fn):
                    alvos = n.targets if isinstance(n, ast.Assign) else [n.target] if isinstance(
                        n, (ast.AugAssign, ast.AnnAssign)) else []
                    for alvo in alvos:
                        for x in ast.walk(alvo):
                            if (isinstance(x, ast.Attribute) and isinstance(x.value, ast.Name) and x.value.id == "self"
                                    and isinstance(x.ctx, ast.Store)):
                                (do_init if (cls.name, fn.name) == ("ResearchRun", "__init__") else gravados).add(x.attr)
    return gravados - do_init - da_classe


def test_os_atributos_soltos_da_pesquisa_so_diminuem():
    soltos = _soltos()
    assert len(soltos) <= TETO, f"{len(soltos)} atributos soltos (teto {TETO}): {sorted(soltos)}"
    assert len(soltos) == TETO, f"{len(soltos)} atributos soltos: baixe TETO para {len(soltos)}"

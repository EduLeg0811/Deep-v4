"""Catraca do ciclo de imports do app (docs/STATUS.md, item 29): o maior ciclo só pode encolher.

O grafo é o dos imports entre módulos de `app` lidos pela AST: os do topo do módulo e os de dentro de funções (um import
dentro de função ainda é uma dependência; só adia a carga). Os de `if TYPE_CHECKING:` ficam de fora (só tipo).
Quando o ciclo encolher, baixe o teto para o novo tamanho.
"""
from __future__ import annotations

import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"

# medido em 08/12/2026: 4, o do grafo (graph, graph_ai, graph_extract, graph_multi)
TETO_CICLO = 4
# arestas de volta que já saíram e não voltam: as tabelas comparativas fora de `steps` (tabelas.py), as receitas dos
# cards num módulo só de dados (receitas.py) e `merge_bloco` em bloco.py
SEM_ARESTA = {("megacons", "report_docx"), ("cards", "research"), ("steps", "blocos_run"), ("planejador", "arranjos"),
              ("conferencia", "arranjos")}


def _modulo(f: Path) -> str:
    rel = f.relative_to(APP).with_suffix("")
    parts = rel.parts[:-1] if rel.name == "__init__" else rel.parts
    return ".".join(parts)


def _so_tipo(node: ast.If) -> bool:
    t = node.test
    return (isinstance(t, ast.Name) and t.id == "TYPE_CHECKING") or (
        isinstance(t, ast.Attribute) and t.attr == "TYPE_CHECKING")


def _imports(f: Path, nome: str, modulos: set[str]) -> set[str]:
    pacote = nome.split(".") if f.name == "__init__.py" else nome.split(".")[:-1]
    saida: set[str] = set()

    def alvo(base: list[str], resto: str | None) -> None:
        cand = ".".join([*base, *(resto.split(".") if resto else [])])
        while cand and cand not in modulos:
            cand = cand.rpartition(".")[0]
        if cand and cand != nome:
            saida.add(cand)

    def visita(node: ast.AST) -> None:
        if isinstance(node, ast.If) and _so_tipo(node):
            for n in node.orelse:
                visita(n)
            return
        if isinstance(node, ast.ImportFrom):
            if node.level:
                base = pacote[: len(pacote) - (node.level - 1)] if node.level > 1 else pacote
                if node.module:
                    alvo(base, node.module)
                else:
                    for a in node.names:
                        alvo(base, a.name)
            elif node.module and node.module.split(".")[0] == "app":
                rest = node.module.split(".")[1:]
                alvo([], ".".join(rest) or None)
                if not rest:
                    for a in node.names:
                        alvo([], a.name)
        elif isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] == "app":
                    alvo([], ".".join(a.name.split(".")[1:]) or None)
        for filho in ast.iter_child_nodes(node):
            visita(filho)

    visita(ast.parse(f.read_text(encoding="utf-8")))
    return saida


def grafo() -> dict[str, set[str]]:
    arquivos = {_modulo(f): f for f in APP.rglob("*.py")}
    modulos = set(arquivos) - {""}
    return {m: _imports(f, m, modulos) for m, f in arquivos.items() if m}


def maior_ciclo(g: dict[str, set[str]]) -> set[str]:
    """O maior componente fortemente conexo (Tarjan, iterativo)."""
    indice: dict[str, int] = {}
    baixo: dict[str, int] = {}
    pilha: list[str] = []
    na_pilha: set[str] = set()
    maior: set[str] = set()
    cont = 0
    for raiz in g:
        if raiz in indice:
            continue
        trabalho = [(raiz, iter(sorted(g[raiz])))]
        indice[raiz] = baixo[raiz] = cont
        cont += 1
        pilha.append(raiz)
        na_pilha.add(raiz)
        while trabalho:
            v, filhos = trabalho[-1]
            avancou = False
            for w in filhos:
                if w not in indice:
                    indice[w] = baixo[w] = cont
                    cont += 1
                    pilha.append(w)
                    na_pilha.add(w)
                    trabalho.append((w, iter(sorted(g.get(w, ())))))
                    avancou = True
                    break
                if w in na_pilha:
                    baixo[v] = min(baixo[v], indice[w])
            if avancou:
                continue
            trabalho.pop()
            if trabalho:
                baixo[trabalho[-1][0]] = min(baixo[trabalho[-1][0]], baixo[v])
            if baixo[v] == indice[v]:
                comp = set()
                while True:
                    w = pilha.pop()
                    na_pilha.discard(w)
                    comp.add(w)
                    if w == v:
                        break
                if len(comp) > len(maior):
                    maior = comp
    return maior


def test_o_maior_ciclo_de_imports_nao_cresce():
    ciclo = maior_ciclo(grafo())
    assert len(ciclo) <= TETO_CICLO, f"ciclo de {len(ciclo)} módulos (teto {TETO_CICLO}): {sorted(ciclo)}"


def test_as_arestas_de_volta_que_sairam_nao_voltam():
    g = grafo()
    voltaram = {(a, b) for a, b in SEM_ARESTA if b in g.get(a, set())}
    assert not voltaram, f"imports que fecham ciclo de novo: {voltaram}"

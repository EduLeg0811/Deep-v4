"""Catraca do código morto: um nome do nível de módulo do app (função, classe ou constante) que nenhum código do app,
de `tools/`, de `scripts/` ou o `resultado.gerado.ts` cita além da própria definição.

Os testes não contam como uso: um nome que só eles leem é código morto. Ficam de fora as funções decoradas (rotas e
registros) e os nomes com `__`. `DECLARADOS` são os vocabulários que os testes conferem contra outro lado (a tela, o
registro dos cards) e o gancho que os testes usam para limpar um cache; a lista só pode encolher.
"""
from __future__ import annotations

import ast
import re
from collections import Counter
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
APP = BACKEND / "app"
# os tipos do contrato chegam à tela pelo arquivo que `tools.exportar_registro` gera
USUARIOS = [*APP.rglob("*.py"), *(BACKEND / "tools").rglob("*.py"), *(BACKEND.parent / "scripts").rglob("*.py"),
            BACKEND.parent / "frontend" / "src" / "lib" / "resultado.gerado.ts"]

DECLARADOS = {
    "arranjos.SEM_PRODUCAO",  # test_settings_contract: os cards da tela sem produção
    "cards.SELECOES",  # test_cards_registro: o vocabulário do registro
    "cards.CONFERENCIAS",
    "clusters.invalidate_cache",  # test_clusters: limpa o cache do grafo entre casos
    "schema.CHAVES_CONCEITO",  # test_fiacao_comportamento: o formato de um conceito
}


def _nomes(tree: ast.Module) -> list[str]:
    out: list[str] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not node.decorator_list:
            out.append(node.name)
        elif isinstance(node, ast.Assign):
            out += [t.id for t in node.targets if isinstance(t, ast.Name)]
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            out.append(node.target.id)
    return [n for n in out if not n.startswith("__")]


def _orfaos() -> set[str]:
    palavras: Counter[str] = Counter()
    for f in USUARIOS:
        palavras.update(re.findall(r"[A-Za-z_]\w*", f.read_text(encoding="utf-8")))
    orfaos = set()
    for f in APP.rglob("*.py"):
        modulo = ".".join(f.relative_to(APP).with_suffix("").parts)
        for nome in _nomes(ast.parse(f.read_text(encoding="utf-8"))):
            if palavras[nome] <= 1:
                orfaos.add(f"{modulo}.{nome}")
    return orfaos


def test_nenhum_nome_do_app_sem_uso():
    orfaos = _orfaos()
    assert not orfaos - DECLARADOS, f"nomes do app que nada cita (apague ou use): {sorted(orfaos - DECLARADOS)}"
    assert not DECLARADOS - orfaos, f"já citados no app; tire de DECLARADOS: {sorted(DECLARADOS - orfaos)}"

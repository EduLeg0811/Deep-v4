"""Os nomes entre módulos: nenhum módulo do app importa nome privado (com `_`) de outro, e a marca de F401 só nas
fachadas declaradas no `ruff.toml`. Um teste pode importar o ajudante privado que ele testa.

Um nome que outro módulo usa é público: perde o `_`. Um reexport fora das fachadas some, e quem usa importa do
módulo de origem.
"""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"
PASTAS = ("app", "tests", "tools")
FACHADAS = {"app/graph.py", "app/report_docx.py"}
MARCA = "noqa: " + "F401"


def _arquivos():
    for pasta in PASTAS:
        for f in sorted((ROOT / pasta).rglob("*.py")):
            yield f.relative_to(ROOT).as_posix(), f.read_text(encoding="utf-8")


def _do_app(n: ast.ImportFrom) -> bool:
    return bool(n.level) or (bool(n.module) and (n.module == "app" or n.module.startswith("app.")))


def test_nenhum_import_de_nome_privado_entre_modulos():
    achados = [f"{rel}:{n.lineno} {a.name}" for rel, txt in _arquivos() if rel.startswith("app/")
               for n in ast.walk(ast.parse(txt)) if isinstance(n, ast.ImportFrom) and _do_app(n)
               for a in n.names if a.name.startswith("_") and not a.name.startswith("__")]
    assert not achados, "nome privado importado de outro módulo (torne-o público):\n" + "\n".join(achados)


def test_noqa_f401_so_nas_fachadas():
    fora = sorted(rel for rel, txt in _arquivos() if MARCA in txt and rel not in FACHADAS)
    assert not fora, f"reexport fora das fachadas do ruff.toml (importe do módulo de origem): {fora}"


def test_as_fachadas_sao_as_do_ruff_toml():
    toml = (ROOT / "ruff.toml").read_text(encoding="utf-8")
    assert all(f'"{f}" = ["F401"]' in toml for f in FACHADAS)

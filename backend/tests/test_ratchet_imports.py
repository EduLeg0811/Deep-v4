"""Os nomes entre módulos: nenhum módulo do app importa nome privado (com `_`) de outro, e a marca de F401 só nas
fachadas declaradas no `ruff.toml`. Um teste pode importar o ajudante privado que ele testa.

Um nome que outro módulo usa é público: perde o `_`. Um reexport fora das fachadas some, e quem usa importa do
módulo de origem.
"""
from __future__ import annotations

import ast
import importlib
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"
PASTAS = ("app", "tests", "tools", "../scripts")
FACHADAS = {"app/graph.py", "app/report_docx.py"}
# a marca sozinha ou junto de outras (E402 e ela, na mesma linha); escrita em partes para este arquivo não a conter
MARCA = re.compile(r"noqa:[^#\n]*\b" + "F4" + r"01\b")


def _arquivos():
    for pasta in PASTAS:
        for f in sorted((ROOT / pasta).resolve().rglob("*.py")):
            yield Path(os.path.relpath(f, ROOT)).as_posix(), f.read_text(encoding="utf-8")


def _do_app(n: ast.ImportFrom) -> bool:
    return bool(n.level) or (bool(n.module) and (n.module == "app" or n.module.startswith("app.")))


def test_nenhum_import_de_nome_privado_entre_modulos():
    achados = [f"{rel}:{n.lineno} {a.name}" for rel, txt in _arquivos() if rel.startswith("app/")
               for n in ast.walk(ast.parse(txt)) if isinstance(n, ast.ImportFrom) and _do_app(n)
               for a in n.names if a.name.startswith("_") and not a.name.startswith("__")]
    assert not achados, "nome privado importado de outro módulo (torne-o público):\n" + "\n".join(achados)


def test_noqa_f401_so_nas_fachadas():
    fora = sorted(rel for rel, txt in _arquivos() if MARCA.search(txt) and rel not in FACHADAS)
    assert not fora, f"reexport fora das fachadas do ruff.toml (importe do módulo de origem): {fora}"


def test_as_fachadas_sao_as_do_ruff_toml():
    toml = (ROOT / "ruff.toml").read_text(encoding="utf-8")
    assert all(f'"{f}" = ["F401"]' in toml for f in FACHADAS)


def _modulos_importados(rel: str, tree: ast.AST) -> dict[str, object]:
    """Os nomes do arquivo que são módulos do app (`from . import x as y`, `from app import x`, `import app.x as y`)."""
    pkg = ".".join(Path(rel).with_suffix("").parts[:-1])
    out: dict[str, object] = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom):
            base = n.module or ""
            if n.level:
                parts = pkg.split(".")
                base = ".".join([*parts[:len(parts) - (n.level - 1)], *([n.module] if n.module else [])])
            if not base.startswith("app"):
                continue
            for a in n.names:
                try:
                    out[a.asname or a.name] = importlib.import_module(f"{base}.{a.name}")
                except ImportError:
                    pass  # um nome do módulo, não um submódulo
        elif isinstance(n, ast.Import):
            out.update({a.asname: importlib.import_module(a.name) for a in n.names if a.name.startswith("app.") and a.asname})
    return out


def test_nenhum_acesso_a_nome_que_o_modulo_nao_tem():
    """`modulo.nome` lido de um módulo do app que não o tem: o `except` em volta esconderia o AttributeError."""
    achados = []
    for rel, txt in _arquivos():
        tree = ast.parse(txt)
        mods = _modulos_importados(rel, tree)
        achados += [f"{rel}:{n.lineno} {n.value.id}.{n.attr}" for n in ast.walk(tree)
                    if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Load) and isinstance(n.value, ast.Name)
                    and n.value.id in mods and not hasattr(mods[n.value.id], n.attr)]
    assert not achados, "nome que o módulo não tem:\n" + "\n".join(achados)


def test_variaveis_de_ambiente_so_no_config():
    """O ambiente se lê só em `app/config.py`: um ajuste novo por variável de ambiente entra lá, com o padrão."""
    fora = []
    for rel, txt in _arquivos():
        if not rel.startswith("app/") or rel == "app/config.py":
            continue
        for n in ast.walk(ast.parse(txt)):
            if (isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "os"
                    and n.attr in ("getenv", "environ", "putenv")):
                fora.append(f"{rel}:{n.lineno} os.{n.attr}")
            elif isinstance(n, ast.ImportFrom) and n.module == "os" and {a.name for a in n.names} & {"getenv", "environ"}:
                fora.append(f"{rel}:{n.lineno} from os import")
    assert not fora, "variável de ambiente lida fora de app/config.py:\n" + "\n".join(fora)

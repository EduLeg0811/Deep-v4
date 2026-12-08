"""Catraca das marcas de versão no código (docs/STATUS.md, item 30): o número de `1.x.yyy` só pode cair.

O `AGENTS.md` manda o comentário dizer o que o código faz, não a história das versões (ela fica no git). Quando uma
marca sair, baixe o teto aqui para o novo total: o teto é igual à contagem. Os arquivos `*.gerado.ts` ficam fora (são
cópias do que o backend declara, já contado na origem).
"""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
MARCA = re.compile(r"(?<![\d.])1\.\d\.\d{3}(?![\d.])")

# medido em 08/12/2026
TETOS = {
    "backend/app": (("*.py",), 212),
    "backend/tests": (("*.py",), 96),
    "frontend/src": (("*.ts", "*.tsx", "*.css"), 130),
}


def _conta(raiz: str, padroes: tuple[str, ...]) -> int:
    return sum(len(MARCA.findall(f.read_text(encoding="utf-8")))
               for p in padroes for f in (REPO / raiz).rglob(p) if not f.name.endswith(".gerado.ts"))


def test_o_codigo_nao_ganha_marca_de_versao():
    fora = {}
    for raiz, (padroes, teto) in TETOS.items():
        if not (REPO / raiz).is_dir():
            continue
        total = _conta(raiz, padroes)
        if total != teto:
            fora[raiz] = (total, teto)
    assert not fora, (f"marcas `1.x.yyy` diferentes do teto (total, teto): {fora}; acima, diga o que o código faz, sem a "
                      "versão; abaixo, baixe o teto para o total")

"""Catraca dos erros engolidos (docs/STATUS.md, item 10): o número de `noqa: BLE001` no app só pode cair.

Quando um `except Exception` sair (trocado por uma exceção tipada ou por um aviso no resultado), baixe o teto aqui
para o novo total. Meta: ≤ 150 no app e 0 no caminho crítico (funnel, bases, bloco, blocos_run, conferencia).
"""
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"
MARCA = "noqa: BLE001"

TETO_APP = 253
TETO_CRITICO = {"funnel.py": 5, "bases.py": 0, "bloco.py": 3, "blocos_run.py": 3, "conferencia.py": 4}


def _conta(f: Path) -> int:
    return f.read_text(encoding="utf-8").count(MARCA)


def test_o_app_nao_ganha_noqa_ble001():
    total = sum(_conta(f) for f in APP.rglob("*.py"))
    assert total <= TETO_APP, f"{total} `{MARCA}` no app (teto {TETO_APP}): trate o erro em vez de silenciar o linter"


def test_o_caminho_critico_nao_ganha_noqa_ble001():
    acima = {m: _conta(APP / m) for m, teto in TETO_CRITICO.items() if _conta(APP / m) > teto}
    assert not acima, f"`{MARCA}` acima do teto no caminho crítico: {acima} (tetos {TETO_CRITICO})"

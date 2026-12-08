"""Catraca dos erros engolidos (docs/STATUS.md, item 10): o número de `noqa: BLE001` e o de `except Exception` no app só
podem cair.

O ruff (BLE001) aceita o `except Exception` que registra o erro com `log.exception`, sem marca. Por isso as duas
contagens têm teto. No caminho crítico (funnel, bases, bloco, blocos_run, conferencia), a falha do serviço vem por
`mainserver.SERVICE_ERRORS`; o `except Exception` que sobra ali é a fronteira do defeito, que vai ao log como erro sem
derrubar a pesquisa. Quando um sair, baixe o teto aqui para o novo total: o teto é igual à contagem.
"""
import re
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"
MARCA = "noqa: BLE001"
EXCEPT = re.compile(r"\bexcept Exception\b")

# medido em 08/12/2026
TETO_APP = 133
TETO_EXCEPT = 190
TETO_CRITICO = {"funnel.py": 0, "bases.py": 0, "bloco.py": 2, "blocos_run.py": 3, "conferencia.py": 2}


def _marcas(f: Path) -> int:
    return f.read_text(encoding="utf-8").count(MARCA)


def _excepts(f: Path) -> int:
    return len(EXCEPT.findall(f.read_text(encoding="utf-8")))


def test_o_app_nao_ganha_noqa_ble001():
    total = sum(_marcas(f) for f in APP.rglob("*.py"))
    assert total <= TETO_APP, f"{total} `{MARCA}` no app (teto {TETO_APP}): trate o erro em vez de silenciar o linter"
    assert total == TETO_APP, f"{total} `{MARCA}` no app: baixe TETO_APP para {total}"


def test_o_app_nao_ganha_except_exception():
    total = sum(_excepts(f) for f in APP.rglob("*.py"))
    assert total <= TETO_EXCEPT, (f"{total} `except Exception` no app (teto {TETO_EXCEPT}): capture a exceção que a "
                                  "chamada levanta (`mainserver.SERVICE_ERRORS`, `ValueError`…)")
    assert total == TETO_EXCEPT, f"{total} `except Exception` no app: baixe TETO_EXCEPT para {total}"


def test_o_caminho_critico_nao_ganha_except_exception():
    fora = {m: (_excepts(APP / m), teto) for m, teto in TETO_CRITICO.items() if _excepts(APP / m) != teto}
    assert not fora, f"`except Exception` diferente do teto no caminho crítico (total, teto): {fora}"
    assert not any(_marcas(APP / m) for m in TETO_CRITICO), f"`{MARCA}` no caminho crítico"

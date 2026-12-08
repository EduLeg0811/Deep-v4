"""Entregas entre etapas (app/handoff.py): quem espera nunca fica preso."""
import ast
import threading
import time
from pathlib import Path

import pytest

from app.handoff import CANONICA, ENTREGAS, MOSTRADOS, Handoffs

APP = Path(__file__).resolve().parents[1] / "app"


def later(fn, delay=0.05):
    t = threading.Timer(delay, fn)
    t.start()
    return t


def test_espera_a_entrega_de_outra_thread():
    h = Handoffs()
    later(lambda: h.put(CANONICA, "Recin", [1, 2]))
    assert h.get(CANONICA, "Recin", timeout=2) == [1, 2]


def test_a_primeira_entrega_vale():
    h = Handoffs()
    h.put(MOSTRADOS, "Recin", {"a"})
    h.put(MOSTRADOS, "Recin", None)  # o «nada» do finally não apaga a entrega boa
    assert h.get(MOSTRADOS, "Recin") == {"a"}


def test_nome_fechado_devolve_o_padrao_e_entregas_anteriores_valem():
    h = Handoffs()
    h.put(CANONICA, "Recin", [1])
    later(lambda: h.close(CANONICA))
    assert h.get(CANONICA, "Recexis", default=[]) == []
    assert h.get(CANONICA, "Recin") == [1]


def test_prazo_passado_levanta_timeout():
    h = Handoffs()
    t0 = time.monotonic()
    with pytest.raises(TimeoutError):
        h.get(MOSTRADOS, "Recin", timeout=0.1)
    assert time.monotonic() - t0 < 2  # o prazo, com margem de 20×


def test_pesquisa_encerrada_libera_quem_espera():
    state = {"alive": True}

    def check():
        if not state["alive"]:
            raise RuntimeError("pesquisa encerrada")

    h = Handoffs(check)
    later(lambda: state.update(alive=False))
    with pytest.raises(RuntimeError):
        h.get(CANONICA, "Recin")  # sem prazo: só o fim da pesquisa a libera


def test_nome_fora_do_catalogo_e_recusado():
    h = Handoffs()
    for call in (lambda: h.put("found", "x", 1), lambda: h.get("found", "x", timeout=0), lambda: h.close("pool")):
        with pytest.raises(KeyError):
            call()


def _chamadas() -> list[tuple[str, str, ast.Call]]:
    """(arquivo, método, chamada) de cada `handoffs.put/get/close` do app."""
    out = []
    for f in sorted(APP.rglob("*.py")):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("put", "get", "close")
                    and isinstance(n.func.value, ast.Attribute) and n.func.value.attr == "handoffs"):
                out.append((f.name, n.func.attr, n))
    return out


def _nome(arg: ast.expr) -> str | None:
    """O nome da entrega pela constante do catálogo (`CANONICA`, `bases.CANONICA`, `ENTREGA_NUCLEO`)."""
    from app import handoff

    ident = arg.id if isinstance(arg, ast.Name) else arg.attr if isinstance(arg, ast.Attribute) else None
    ident = {"ENTREGA_NUCLEO": "NUCLEO"}.get(ident or "", ident)
    return getattr(handoff, ident, None) if ident else None


def test_as_entregas_do_app_sao_as_do_catalogo_e_toda_espera_sem_prazo_tem_quem_feche():
    chamadas = _chamadas()
    assert chamadas
    soltos = [(f, m, ast.unparse(c.args[0])) for f, m, c in chamadas
              if isinstance(c.args[0], ast.Constant) or _nome(c.args[0]) not in ENTREGAS]
    assert not soltos, f"entregas fora do catálogo ou por texto solto: {soltos}"
    fechados = {_nome(c.args[0]) for _f, m, c in chamadas if m == "close"}
    sem_prazo = {_nome(c.args[0]) for _f, m, c in chamadas
                 if m == "get" and len(c.args) < 3 and not any(k.arg == "timeout" for k in c.keywords)}
    assert not sem_prazo - fechados, f"espera sem prazo de entrega que ninguém fecha: {sem_prazo - fechados}"
    assert all(ENTREGAS[n].fecha for n in sem_prazo), "o catálogo diz quem fecha cada uma"

"""Entregas entre etapas (app/handoff.py): quem espera nunca fica preso."""
import threading
import time

import pytest

from app.handoff import Handoffs


def later(fn, delay=0.05):
    t = threading.Timer(delay, fn)
    t.start()
    return t


def test_espera_a_entrega_de_outra_thread():
    h = Handoffs()
    later(lambda: h.put("found", "Recin", [1, 2]))
    assert h.get("found", "Recin", timeout=2) == [1, 2]


def test_a_primeira_entrega_vale():
    h = Handoffs()
    h.put("shown", "Recin", {"a"})
    h.put("shown", "Recin", None)  # o «nada» do finally não apaga a entrega boa
    assert h.get("shown", "Recin") == {"a"}


def test_nome_fechado_devolve_o_padrao_e_entregas_anteriores_valem():
    h = Handoffs()
    h.put("found", "Recin", [1])
    later(lambda: h.close("found"))
    assert h.get("found", "Recexis", default=[]) == []
    assert h.get("found", "Recin") == [1]


def test_prazo_passado_levanta_timeout():
    h = Handoffs()
    t0 = time.monotonic()
    with pytest.raises(TimeoutError):
        h.get("shown", "Recin", timeout=0.1)
    assert time.monotonic() - t0 < 1


def test_pesquisa_encerrada_libera_quem_espera():
    state = {"alive": True}

    def check():
        if not state["alive"]:
            raise RuntimeError("pesquisa encerrada")

    h = Handoffs(check)
    later(lambda: state.update(alive=False))
    with pytest.raises(RuntimeError):
        h.get("found", "Recin")  # sem prazo: só o fim da pesquisa a libera

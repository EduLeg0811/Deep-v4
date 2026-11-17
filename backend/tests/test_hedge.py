"""Chamada em duplicata (hedging) contra picos de latência — sem rede, com chamadas simuladas."""
import threading
import time

import pytest

from app.mainserver import MainServerError, _hedged


def test_rapida_nao_duplica():
    calls = []
    assert _hedged(lambda: calls.append(1) or "ok", 0.5, "t") == "ok"
    assert len(calls) == 1


def test_lenta_dispara_segunda_e_fica_a_primeira_que_chega():
    n = {"i": 0}
    lock = threading.Lock()

    def call():
        with lock:
            n["i"] += 1
            mine = n["i"]
        time.sleep(1.0 if mine == 1 else 0.05)  # a 1ª fica presa na "fila"; a 2ª responde logo
        return f"resposta {mine}"

    t0 = time.perf_counter()
    assert _hedged(call, 0.1, "t") == "resposta 2"
    assert time.perf_counter() - t0 < 0.6


def test_erro_antes_do_prazo_propaga_sem_duplicar():
    calls = []

    def call():
        calls.append(1)
        raise MainServerError("HTTP 400")

    with pytest.raises(MainServerError):
        _hedged(call, 0.5, "t")
    assert len(calls) == 1


def test_se_uma_falha_vale_a_outra():
    n = {"i": 0}
    lock = threading.Lock()

    def call():
        with lock:
            n["i"] += 1
            mine = n["i"]
        if mine == 1:
            time.sleep(0.3)
            raise MainServerError("timeout")
        time.sleep(0.4)
        return "ok"

    assert _hedged(call, 0.1, "t") == "ok"


def test_sem_prazo_chama_direto():
    assert _hedged(lambda: 42, None, "t") == 42


def test_lenta_dispara_a_copia_alternativa():
    calls = []

    def slow():
        calls.append("original")
        time.sleep(1.0)
        return "original"

    def backup():
        calls.append("backup")
        return "metades"

    assert _hedged(slow, 0.1, "t", backup) == "metades"
    assert calls == ["original", "backup"]


def test_decisions_copia_em_metades_mantem_a_ordem_e_prazo_curto_sem_retry(monkeypatch):
    from app import mainserver as ms

    posts = []

    class Res:
        ok = True

        def __init__(self, body):
            self.body = body

        def json(self):
            return self.body

    def post(_url, json, timeout):
        posts.append((len(json["questions"]), json["timeout"], json["maxRetries"]))
        if len(json["questions"]) == 4:  # o lote inteiro fica preso no pico
            time.sleep(1.0)
        return Res({"answers": [{"name": q["name"]} for q in json["questions"]], "durationMs": 5})

    monkeypatch.setattr(ms._session, "post", post)
    monkeypatch.setattr(ms, "HEDGE_DECISIONS_AFTER", 0.1)
    qs = [{"type": "score", "name": f"s{i}"} for i in range(4)]
    t0 = time.perf_counter()
    out = ms.decide("x", qs, timeout=ms.DECISIONS_FAST)
    assert [a["name"] for a in out] == ["s0", "s1", "s2", "s3"]
    assert time.perf_counter() - t0 < 0.8
    assert sorted(p[0] for p in posts) == [2, 2, 4]
    assert all(p[1] == ms.DECISIONS_FAST and p[2] == 0 for p in posts)


def test_prazo_conta_da_vaga_nao_da_fila():
    """1.5.030: a espera pelo semáforo não dispara a cópia; só o tempo depois de conseguir a vaga."""
    calls = []
    started = threading.Event()

    def call():
        calls.append(1)
        time.sleep(0.4)  # "na fila", sem vaga
        started.set()
        time.sleep(0.05)  # resposta rápida depois da vaga
        return "ok"

    assert _hedged(call, 0.1, "t", started=started) == "ok"
    assert len(calls) == 1


def test_cancelamento_chega_a_thread_do_hedging():
    """1.5.030: o pool do hedging leva o contexto da pesquisa (o `check_cancelled` da chamada vê a pesquisa)."""
    from app import mainserver as ms

    class Cancelled(Exception):
        pass

    def check():
        raise Cancelled()

    def run():
        ms.set_cancel_check(check)
        return _hedged(lambda: ms.check_cancelled() or "rodou", 0.5, "t")

    import contextvars

    with pytest.raises(Cancelled):
        contextvars.copy_context().run(run)

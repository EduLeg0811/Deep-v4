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


def test_decisions_deadline_no_retry_and_meter_late_response(monkeypatch):
    from app import mainserver as ms

    posts = []
    release = threading.Event()
    metered = threading.Event()
    late = []

    def post(_url, json, timeout):
        posts.append((json["timeout"], json["maxRetries"]))
        release.wait(2)
        return {"answers": [{"name": "s", "type": "predicate", "probability": .9}], "usage": {"input_tokens": 17}}

    def record(row):
        late.append(row)
        metered.set()

    monkeypatch.setattr(ms, "_check", lambda res, label: res)
    monkeypatch.setattr(ms._session, "post", post)
    started = time.perf_counter()
    try:
        with ms.late_decision_scope(record):
            out = ms.decide("x", [{"name": "s", "type": "predicate", "instructions": "oui?"}], timeout=.15)
        assert out == [{"name": "s", "type": "unavailable"}]
        assert time.perf_counter() - started < .75
        assert len(posts) == 1 and 0 < posts[0][0] <= .15 and posts[0][1] == 0
    finally:
        release.set()
    assert metered.wait(2) and late[0]["inputTokens"] == 17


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


def test_responses_tardia_reconcilia_consumo_sem_duplicar(tmp_path, monkeypatch):
    import threading

    from app import mainserver as ms, pipeline, schema, usage

    directory = tmp_path
    monkeypatch.setattr(pipeline, "REPORTS_DIR", directory)
    jid = "20261119-220000-abcd98"
    store = pipeline.research_store()
    store.save(jid, {"status": "done", "result": {"schema": schema.VERSAO}}, create=True)
    entered = threading.Event()
    release = threading.Event()
    persisted = threading.Event()

    def post(*args, **kwargs):
        if not entered.is_set():
            entered.set()
            assert release.wait(5)
            tokens = 100
        else:
            tokens = 200
        return {"model": "gpt-6-luna", "content": "resultado", "usage": {"input_tokens": tokens}}

    def record(row):
        pipeline.record_attempt(jid, row)
        if row.get("inputTokens") == 100:
            persisted.set()

    monkeypatch.setattr(ms._session, "post", post)
    monkeypatch.setattr(ms, "_check", lambda data, _: data)
    trace = []
    try:
        with ms.attempt_scope(record):
            ms.llm("Sistema", "Entrada", model="gpt-6-luna", trace=trace, cache="off", hedge_after=0.01)
        store.save(jid, {"status": "done", "result": {"schema": schema.VERSAO, "llm": usage._llm_summary(trace, {})}})
        assert pipeline.load_saved(jid)["result"]["llm"]["inputTokens"] == 200
        release.set()
        assert persisted.wait(5)
        result = pipeline.load_saved(jid)["result"]
        assert result["llm"]["inputTokens"] == 300 and result["llm"]["calls"] == 2
        usage.merge_attempts(result, store.attempts(jid))
        assert result["llm"]["inputTokens"] == 300 and result["llm"]["calls"] == 2
    finally:
        release.set()

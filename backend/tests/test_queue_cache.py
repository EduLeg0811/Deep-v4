"""Fila de pesquisas, teto de chamadas ao LLM e cache das respostas (sem rede)."""
import threading
import time

from app import mainserver as ms
from app import pipeline, usage


def _wait(job, timeout=5.0):
    for t in threading.enumerate():
        if t.name == f"job-{job.id}":
            t.join(timeout)


def test_terceira_pesquisa_espera_na_fila(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "_job_slots", threading.BoundedSemaphore(2))
    gate = threading.Event()
    running: list[str] = []

    def fake(job):
        running.append(job.term)
        gate.wait(5)

    monkeypatch.setattr(pipeline, "_pipeline", fake)
    jobs = [pipeline.start_job(t, {}) for t in ("A", "B", "C")]
    time.sleep(0.3)
    assert sorted(running) == ["A", "B"]
    assert jobs[2].queued and jobs[2].snapshot()["queued"] is True
    gate.set()
    for j in jobs:
        _wait(j)
    assert sorted(running) == ["A", "B", "C"] and all(j.status == "done" and not j.queued for j in jobs)


def test_cancelar_na_fila(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    slots = threading.BoundedSemaphore(1)
    slots.acquire()  # vaga ocupada por outra pesquisa
    monkeypatch.setattr(pipeline, "_job_slots", slots)
    monkeypatch.setattr(pipeline, "_pipeline", lambda job: None)
    job = pipeline.start_job("A", {})
    time.sleep(0.2)
    assert job.queued
    job.cancelled = True
    _wait(job)
    assert job.status == "cancelled"
    slots.release()


class _Resp:
    ok = True

    def __init__(self, data):
        self._data = data

    def json(self):
        return self._data


def test_cache_do_llm(monkeypatch):
    calls = []

    def post(url, json=None, **k):
        calls.append(json)
        return _Resp({"content": f"resposta {len(calls)}", "model": "m", "usage": {"input_tokens": 10, "output_tokens": 5}})

    monkeypatch.setattr(ms._session, "post", post)
    trace: list = []
    assert ms.llm("sys", "pergunta", model="m", trace=trace) == "resposta 1"
    assert ms.llm("sys", "pergunta", model="m", trace=trace) == "resposta 1"  # do cache
    assert len(calls) == 1
    assert trace[0]["inputTokens"] == 10 and not trace[0]["cached"]
    assert trace[1]["cached"] and trace[1]["inputTokens"] == 0
    assert ms.llm("sys", "outra", model="m") == "resposta 2"  # pergunta diferente, chave diferente
    assert ms.llm("sys", "pergunta", model="m", effort="high") == "resposta 3"  # esforço diferente também
    assert ms.llm("sys", "pergunta", model="m", cache="refresh") == "resposta 4"  # ignora e renova
    assert ms.llm("sys", "pergunta", model="m") == "resposta 4"
    assert ms.llm("sys", "pergunta", model="m", cache="off") == "resposta 5"
    assert ms.llm("sys", "pergunta", model="m") == "resposta 4"  # "off" não grava


def test_resposta_rebaixada_nao_vai_ao_cache(monkeypatch):
    n = {"k": 0}

    def post(url, json=None, **k):
        n["k"] += 1
        return _Resp({"content": f"r{n['k']}", "rateLimit": {"modelDowngraded": n["k"] == 1}})

    monkeypatch.setattr(ms._session, "post", post)
    assert ms.llm("s", "u", model="m") == "r1"
    assert ms.llm("s", "u", model="m") == "r2"
    assert ms.llm("s", "u", model="m") == "r2"


def test_resumo_soma_tokens():
    trace = [{"requested": "m", "model": "m", "effort": "low", "downgraded": False, "cached": False,
              "inputTokens": 100, "outputTokens": 20},
             {"requested": "m", "model": "m", "effort": "low", "downgraded": False, "cached": True,
              "inputTokens": 0, "outputTokens": 0}]
    s = usage.llm_summary(trace, {"model": "m"})
    assert (s["calls"], s["cachedCalls"], s["inputTokens"], s["outputTokens"]) == (2, 1, 100, 20)
    assert len(s["promptsVersion"]) == 10

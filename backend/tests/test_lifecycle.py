"""Ciclo de vida de uma pesquisa (sem rede): concluída sai da memória e fica no disco (B2);
cancelada descarta as tarefas que ainda não começaram (B3)."""
import asyncio
import json
import threading
import time

from app import pipeline


def _wait(job, timeout=5.0):
    """Espera a thread da pesquisa terminar (inclui o `finally`, que persiste e libera a memória)."""
    for t in threading.enumerate():
        if t.name == f"job-{job.id}":
            t.join(timeout)


def test_concluida_sai_da_memoria_e_fica_no_disco(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "_pipeline", lambda job: job.result.update(ok=True))
    job = pipeline.start_job("Proéxis", {})
    _wait(job)
    assert job.status == "done"
    assert job.id not in pipeline.JOBS
    saved = pipeline.load_saved(job.id)
    assert saved and saved["status"] == "done" and saved["result"]["ok"] is True


def test_cancelada_descarta_tarefas_pendentes(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    started: list[int] = []
    gate = threading.Event()

    def fake(job):
        from concurrent.futures import ThreadPoolExecutor

        job.pool = ThreadPoolExecutor(max_workers=1)

        def task(i):
            started.append(i)
            gate.wait(2)

        for i in range(5):
            job.pool.submit(task, i)
        while not started:
            time.sleep(0.01)
        job.cancelled = True
        job.check()  # levanta Cancelled, como entre as etapas reais

    monkeypatch.setattr(pipeline, "_pipeline", fake)
    job = pipeline.start_job("Proéxis", {})
    _wait(job)
    gate.set()
    time.sleep(0.2)
    assert job.status == "cancelled"
    assert started == [0]  # só a que já rodava; as 4 pendentes foram descartadas


def test_snapshot_serializado_e_reaproveitado_ate_mudar():
    """1.5.034: o SSE reaproveita o snapshot serializado enquanto nada muda; o status entra na chave."""
    from app import pipeline

    job = pipeline.Job("proéxis", {})
    calls = []
    real = job._add_snapshot_result
    job._add_snapshot_result = lambda snap, reconcile: calls.append(reconcile) or real(snap, reconcile)
    a = job.snapshot_json(True)
    assert job.snapshot_json(True) is a and calls == [True]
    job.status = "done"  # o fim muda o status antes de subir a versão
    assert '"status": "done"' in job.snapshot_json(True) and len(calls) == 2
    job.touch_result()
    job.snapshot_json(True)
    assert len(calls) == 3


def test_sse_entrega_resultado_se_pesquisa_terminar_durante_evento_de_etapas(monkeypatch):
    from app.routes_research import events

    job = pipeline.Job("Proéxis", {})
    monkeypatch.setitem(pipeline.JOBS, job.id, job)
    original = job.snapshot_json

    def snapshot(full=True):
        if not full:
            with job.cond:
                job.result["ready"] = True
                job.status = "done"
                job.touch_result()
        return original(full)

    monkeypatch.setattr(job, "snapshot_json", snapshot)

    async def consume():
        stream = (await events(job.id)).body_iterator
        assert (await anext(stream)).startswith("data: ")
        job.detail("modulos", "processando")
        assert (await anext(stream)).startswith("event: steps\n")
        terminal = json.loads((await anext(stream)).removeprefix("data: "))
        assert terminal["status"] == "done" and terminal["result"]["ready"]
        assert [event async for event in stream] == []

    asyncio.run(consume())


def test_pesquisa_nao_gravada_sai_da_memoria_depois_de_uma_hora():
    from datetime import datetime, timedelta

    from app import pipeline

    old, recent, running = (pipeline.Job(t, {}) for t in ("a", "b", "c"))
    now = datetime.now()
    old.status, old.finished_at = "error", (now - timedelta(hours=2)).isoformat(timespec="seconds")
    recent.status, recent.finished_at = "error", (now - timedelta(minutes=5)).isoformat(timespec="seconds")
    for j in (old, recent, running):
        pipeline.JOBS[j.id] = j
    try:
        pipeline._prune_unsaved(now)
        assert old.id not in pipeline.JOBS and recent.id in pipeline.JOBS and running.id in pipeline.JOBS
    finally:
        for j in (old, recent, running):
            pipeline.JOBS.pop(j.id, None)

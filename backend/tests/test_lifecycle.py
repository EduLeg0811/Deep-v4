"""Ciclo de vida de uma pesquisa (sem rede): concluída sai da memória e fica no disco (B2);
cancelada descarta as tarefas que ainda não começaram (B3)."""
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

"""Tempos do Painel e da Decisions API, e o ajuste próprio da compreensão."""
import json
import time
from concurrent.futures import ThreadPoolExecutor

from app import mainserver as ms
from app import mainserver_telemetria as telemetria
from app import pipeline
from app import mainserver_cache as ms_cache


def test_etapa_recolhida_depois_mede_o_fim_do_trabalho():
    job = pipeline.Job("Proéxis", {})
    job.step("tesauro", "running")
    job.ended("tesauro")
    time.sleep(0.2)  # o resultado fica esperando a coleta no fim da pesquisa
    job.step("tesauro", "done", "10 formas")
    ms_ = next(s for s in job.snapshot()["steps"] if s["id"] == "tesauro")["ms"]
    assert ms_ < 150
    assert all(not k.startswith("_") for s in job.snapshot()["steps"] for k in s)


def test_etapa_sem_marca_de_fim_mede_ate_o_done():
    job = pipeline.Job("Proéxis", {})
    job.step("canonica", "running")
    time.sleep(0.05)
    job.step("canonica", "done")
    assert next(s for s in job.snapshot()["steps"] if s["id"] == "canonica")["ms"] >= 40




def test_decisions_registra_espera_nas_threads_da_pesquisa(monkeypatch):
    def fake_post(url, json, timeout):
        time.sleep(0.05)
        return {"answers": [{"name": q["name"], "type": "predicate", "probability": 0.9} for q in json["questions"]],
                "durationMs": 20}

    monkeypatch.setattr(ms, "_check", lambda res, label: res)
    monkeypatch.setattr(ms._session, "post", fake_post)
    calls: list[dict] = []

    def research_thread():
        ms.track_decisions(calls)
        ms_cache.cache_decisions("off")  # as perguntas são iguais (só o nome muda): o cache responderia a 2ª chamada
        with ms.ContextPool(max_workers=2) as ex:  # as threads da pesquisa herdam o registro
            ex.submit(ms.decide, "termo", [{"type": "predicate", "name": "s0"}]).result()
            ex.submit(ms.decide, "termo", [{"type": "predicate", "name": f"s{i}"} for i in range(250)]).result()

    import threading
    t = threading.Thread(target=research_thread)
    t.start()
    t.join()
    ms.decide("termo", [{"type": "predicate", "name": "s0"}])  # fora da pesquisa: não registra
    assert [c["n"] for c in calls] == [1, 250]
    assert all(c["ms"] >= 40 and c["openaiMs"] == 20 for c in calls)
    summary = telemetria.decisions_summary(calls)
    assert summary["calls"] == 2 and summary["slow"] == 0 and summary["maxMs"] >= 40


def test_andamento_so_na_etapa_em_curso_e_some_ao_terminar():
    job = pipeline.Job("Proéxis", {})
    job.progress("modulos", 0.5)  # ainda pendente: não marca
    job.step("modulos", "running")
    s = next(s for s in job.snapshot()["steps"] if s["id"] == "modulos")
    assert "progress" not in s and s["startedAt"] > 0
    job.progress("modulos", 0.4)
    job.progress("modulos", 0.2)  # o andamento não volta
    job.progress("modulos", 7)  # nem passa de 1
    assert next(s for s in job.snapshot()["steps"] if s["id"] == "modulos")["progress"] == 1.0
    job.step("modulos", "done")
    s = next(s for s in job.snapshot()["steps"] if s["id"] == "modulos")
    assert "progress" not in s and "startedAt" not in s


def test_snapshot_sse_durante_atualizacoes_de_etapas():
    job = pipeline.Job("Proéxis", {})

    def update():
        for _ in range(100):
            job.step("modulos", "running")
            job.estimate("modulos", 0.2, 1000)
            job.progress("modulos", 0.6)
            job.detail("modulos", "em andamento")
            job.ended("modulos")
            job.step("modulos", "done")

    def read():
        previous = -1
        for _ in range(100):
            snap = json.loads(job.snapshot_json(full=False))
            step = next(s for s in snap["steps"] if s["id"] == "modulos")
            assert snap["version"] >= previous
            previous = snap["version"]
            if step["status"] == "running":
                assert "startedAt" in step
            else:
                assert {"estimate", "progress", "startedAt"}.isdisjoint(step)

    with ThreadPoolExecutor(max_workers=3) as pool:
        tasks = [pool.submit(work) for work in (update, read, read)]
        for task in tasks:
            task.result()


def test_snapshot_leve_isola_estimativa():
    job = pipeline.Job("Proéxis", {})
    job.step("modulos", "running")
    job.estimate("modulos", 0.2, 1000)
    emitted = next(s for s in job.snapshot(full=False)["steps"] if s["id"] == "modulos")
    emitted["estimate"]["to"] = 0.5
    current = next(s for s in job.snapshot(full=False)["steps"] if s["id"] == "modulos")
    assert current["estimate"]["to"] == 0.95

"""Tempos do Painel e da Decisions API, e o ajuste próprio da compreensão."""
import time

from app import mainserver as ms
from app import pipeline
from app.config import DEFAULTS
from app.steps import card_model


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
    job.step("dossie", "running")
    time.sleep(0.05)
    job.step("dossie", "done")
    assert next(s for s in job.snapshot()["steps"] if s["id"] == "dossie")["ms"] >= 40


def test_compreensao_tem_modelo_e_esforco_proprios():
    st = {"model": "luna", "effort": "low", "reasoningModel": "sol", "dossieEffort": "high",
          "compModel": "sol", "compEffort": "low"}
    assert card_model("dossie", st) == ("sol", "low")
    assert card_model("relacao", st) == ("sol", "high")  # os demais cards de raciocínio seguem o ajuste comum
    assert card_model("desambiguacao", st) == ("luna", "low")  # 1.4.215: a Desambiguação, no modelo das seções
    assert card_model("sinonimia", st) == ("luna", "low")
    # sem o ajuste da compreensão: vale o padrão dela (config.DEFAULTS), não o dos cards de raciocínio
    assert card_model("dossie", {"model": "luna", "reasoningModel": "sol", "dossieEffort": "high"}) == (
        DEFAULTS["compModel"], DEFAULTS["compEffort"])


def test_decisions_registra_espera_nas_threads_da_pesquisa(monkeypatch):
    def fake_hedged(call, after, label, backup=None, **_):
        time.sleep(0.05)
        return {"answers": [{"name": "s0", "type": "score", "score": 1}], "durationMs": 20}

    monkeypatch.setattr(ms, "_hedged", fake_hedged)
    calls: list[dict] = []

    def research_thread():
        ms.track_decisions(calls)
        ms.cache_decisions("off")  # as perguntas são iguais (só o nome muda): o cache responderia a 2ª chamada
        with ms.ContextPool(max_workers=2) as ex:  # as threads da pesquisa herdam o registro
            ex.submit(ms.decide, "termo", [{"type": "score", "name": "s0"}]).result()
            ex.submit(ms.decide, "termo", [{"type": "score", "name": f"s{i}"} for i in range(250)]).result()

    import threading
    t = threading.Thread(target=research_thread)
    t.start()
    t.join()
    ms.decide("termo", [{"type": "score", "name": "s0"}])  # fora da pesquisa: não registra
    assert [c["n"] for c in calls] == [1, 250]
    assert all(c["ms"] >= 40 and c["openaiMs"] == 20 for c in calls)
    summary = ms.decisions_summary(calls)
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

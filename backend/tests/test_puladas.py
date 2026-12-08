"""As etapas que os Ajustes desligam (`app/puladas.py`): numa grade de Ajustes, o que sai pulado na criação da pesquisa
é o que a pesquisa pula, e nenhuma delas chega a correr."""
from __future__ import annotations

import pytest

from app import pipeline
from app.puladas import puladas

from .test_pipeline_offline import SETTINGS, FakeMS

GRADE = [
    {},
    {"searchType": "hybrid", "graphPrefetch": True, "showcaseTotal": 4},
    {"searchType": "semantic", "showcaseTotal": 4, "tabs": ["mapa", "caderno"]},
    {"graphPrefetch": True, "sources": ["lo", "dac", "__none__"], "tabs": ["mapa", "neo", "grafo"]},
    {"researchMode": "corpus", "searchType": "semantic"},
    {"researchMode": "corpus", "searchType": "hybrid", "showcaseTotal": 2},
]


@pytest.mark.parametrize("ajustes", GRADE, ids=[",".join(f"{k}={v}" for k, v in a.items()) or "padrao" for a in GRADE])
def test_o_que_sai_pulado_na_criacao_e_o_que_a_pesquisa_pula(tmp_path, monkeypatch, ajustes):
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    FakeMS().install(monkeypatch)
    job = pipeline.Job("Proéxis", {**SETTINGS, **ajustes})
    na_criacao = {s["id"] for s in job.steps if s["status"] == "skipped"}
    assert na_criacao == set(puladas(job.settings))

    correram: set[str] = set()
    step = job.step

    def grava(sid, status, detail=""):
        if status == "running":
            correram.add(sid)
        step(sid, status, detail)

    monkeypatch.setattr(job, "step", grava)
    pipeline._run(job)
    assert job.status == "done", job.error
    assert not na_criacao & correram, f"etapas puladas na criação que a pesquisa começou: {sorted(na_criacao & correram)}"
    no_fim = {s["id"] for s in job.steps if s["status"] == "skipped"}
    assert na_criacao <= no_fim

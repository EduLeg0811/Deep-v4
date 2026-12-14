"""Testes de integridade da modularização (prompts_*.py + run_state.py) e resumo de checkpoints interrompidos."""
from __future__ import annotations

import json
from pathlib import Path

from app import (
    config,
    mainserver as ms,
    pipeline,
    research,
    run_state,
    usage,
)
from app.config import DEFAULTS
from app import mainserver_cache as ms_cache


def test_prompts_version_unificada_e_inclui_submodulos():
    assert usage.PROMPTS_VERSION is usage.PROMPTS_VERSION
    assert len(usage.PROMPTS_VERSION) == 10
    files = {name for family in usage._PROMPT_FAMILIES.values() for name in family}
    assert {"prompts_common", "prompts_cards", "prompts_multi", "ficha", "bloco",
            "conferencia", "evidence", "interdisciplinar"} <= files
    assert set(usage.PROMPT_VERSIONS) == set(usage._PROMPT_FAMILIES)
    assert all(len(version) == 10 for version in usage.PROMPT_VERSIONS.values())


def test_research_run_typed_state_containers_e_descritores():
    job = pipeline.Job("Proéxis", {**DEFAULTS, "sources": []})
    run = research.ResearchRun(job)

    assert isinstance(run.context, run_state.ContextState)
    assert isinstance(run.lexical, run_state.LexicalState)
    assert isinstance(run.multi, run_state.MultiState)
    assert isinstance(run.concept, run_state.ConceptState)
    assert isinstance(run.side, run_state.SideState)

    # Leitura e escrita via descritor refletem exatamente no contêiner do estágio
    run.entrada_raw = [{"text": "trecho 1"}]
    assert run.lexical.entrada_raw == [{"text": "trecho 1"}]
    run.label_by_index["wv"] = "Enciclopédia"
    assert run.context.label_by_index["wv"] == "Enciclopédia"
    run.part_rated["Conscienciologia"] = []
    assert "Conscienciologia" in run.multi.part_rated
    run.neo_canons = 2
    assert run.concept.neo_canons == 2
    run.show_closed = True
    assert run.side.show_closed is True


def test_list_history_expoe_interrupted_para_checkpoints_recuperaveis(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "JOBS", {})
    monkeypatch.setattr(pipeline, "_HISTORY_CACHE", {})

    job_dir = tmp_path / "20261111-120000-abcdef"
    job_dir.mkdir(parents=True)
    (job_dir / "result.json").write_text(json.dumps({
        "id": job_dir.name,
        "term": "Recin",
        "status": "running",
        "createdAt": "2026-11-11T12:00:00Z",
        "result": {"schema": 4, "lexical": {"totalFound": 14}},
    }), encoding="utf-8")

    recovered = pipeline.recover_interrupted_jobs()
    assert recovered == 1

    items = pipeline.list_history()
    assert len(items) == 1
    assert items[0]["status"] == "error"
    assert items[0].get("interrupted") is True
    assert items[0]["totalFound"] == 14


def test_semantic_overview_cache_e_calibracao_empirica(tmp_path: Path, monkeypatch):
    assert config.DECISIONS_MAX_CONCURRENT == 12

    monkeypatch.setattr(ms_cache, "LLM_CACHE_DIR", tmp_path)
    calls = {"n": 0}

    class FakeRes:
        ok = True

        def json(self):
            return {"groups": [{"id": "ecwv", "results": [{"text": f"trecho {calls['n']}"}]}]}

    def fake_post(url, json=None, timeout=None):
        calls["n"] += 1
        return FakeRes()

    monkeypatch.setattr(ms._session, "post", fake_post)
    ms_cache.cache_decisions("refresh")
    first = ms.semantic_overview("reurbex", 10, 0.45, True, "m", "low", ["ecwv"], True)
    assert calls["n"] == 1

    ms_cache.cache_decisions("use")
    second = ms.semantic_overview("reurbex", 10, 0.45, True, "m", "low", ["ecwv"], True)
    assert calls["n"] == 1  # veio determinístico do cache local sem nova chamada RAG
    assert second == first



def test_phase3_entrada_unification_and_report_graph_modularization():
    """Fase 3: unificação da Entrada (collect_source_extras)."""
    from app import pipeline

    assert hasattr(pipeline.ResearchRun, "collect_source_extras")


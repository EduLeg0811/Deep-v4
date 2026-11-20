"""Testes de integridade da modularização (prompts_*.py + run_state.py) e resumo de checkpoints interrompidos."""
from __future__ import annotations

import json
from pathlib import Path

from app import (
    config,
    mainserver as ms,
    pipeline,
    prompts,
    prompts_cards,
    prompts_common,
    prompts_multi,
    research,
    run_state,
    steps,
    usage,
)
from app.config import DEFAULTS


def test_prompts_facade_reexports_all_submodules():
    extra_internal = {"_obj", "_near_line", "_desambiguacao_md", "_descritores_md", "_especialidades_md", "_traducao_md", "_cognatos_md"}
    for mod in (prompts_common, prompts_cards, prompts_multi):
        for name, val in vars(mod).items():
            if name in {"Any", "Callable", "annotations"} or isinstance(val, type(prompts)):
                continue
            if name.startswith("_") and name not in extra_internal:
                continue
            assert hasattr(prompts, name), f"{mod.__name__}.{name} ausente da fachada prompts.py"
            assert getattr(prompts, name) is val


def test_prompts_version_unificada_e_inclui_submodulos():
    assert steps.PROMPTS_VERSION is usage.PROMPTS_VERSION
    assert len(usage.PROMPTS_VERSION) == 10
    files = {name for family in usage._PROMPT_FAMILIES.values() for name in family}
    assert {"prompts", "prompts_common", "prompts_cards", "prompts_multi", "ficha", "bloco",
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

    monkeypatch.setattr(ms, "LLM_CACHE_DIR", tmp_path)
    calls = {"n": 0}

    class FakeRes:
        ok = True

        def json(self):
            return {"groups": [{"id": "ec", "results": [{"text": f"trecho {calls['n']}"}]}]}

    def fake_post(url, json=None, timeout=None):
        calls["n"] += 1
        return FakeRes()

    monkeypatch.setattr(ms._session, "post", fake_post)
    ms.cache_decisions("refresh")
    first = ms.semantic_overview("reurbex", 10, 0.45, True, "m", "low", ["ec"], True)
    assert calls["n"] == 1

    ms.cache_decisions("use")
    second = ms.semantic_overview("reurbex", 10, 0.45, True, "m", "low", ["ec"], True)
    assert calls["n"] == 1  # veio determinístico do cache local sem nova chamada RAG
    assert second == first



def test_phase3_entrada_unification_and_report_graph_modularization():
    """Fase 3: unificação da Entrada (collect_source_extras) e modularização de report_docx.py e graph.py."""
    import inspect
    from pathlib import Path
    from app import (
        graph,
        graph_ai,
        graph_extract,
        graph_multi,
        pipeline,
        report_docx,
        report_docx_base,
        report_docx_renders,
        report_docx_sections,
        run_lexical,
        run_multi,
    )

    assert hasattr(pipeline.ResearchRun, "collect_source_extras")
    assert "self.collect_source_extras(" in inspect.getsource(run_lexical.LexicalSteps.form_items)
    assert "self.collect_source_extras(" in inspect.getsource(run_multi.MultiSteps.form_entrada)

    # Fachada report_docx preserva reexports dos 3 submódulos
    assert report_docx.Report is report_docx_base.Report
    assert report_docx.catalog is report_docx_sections.catalog
    assert report_docx._render_neo is report_docx_renders._render_neo
    assert report_docx._canon_bases is report_docx_sections._canon_bases

    # Fachada graph preserva reexports de graph_extract, graph_ai e graph_multi
    assert graph._CANON is graph_extract._CANON
    assert graph._rank is graph_extract._rank
    assert graph._assign_themes is graph_ai._assign_themes
    assert graph._describe is graph_ai._describe
    assert graph.dossie_relations is graph_ai.dossie_relations
    assert graph._build_multi is graph_multi._build_multi

    app_dir = Path(report_docx.__file__).resolve().parent
    assert len((app_dir / "report_docx.py").read_text(encoding="utf-8").splitlines()) < 300
    assert len((app_dir / "graph.py").read_text(encoding="utf-8").splitlines()) < 600

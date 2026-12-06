"""Testes da segunda onda de otimizações, telemetria, recuperação de queda e invariantes hermenêuticos (sem rede)."""
from __future__ import annotations

import contextvars
import json

import pytest
from fastapi.testclient import TestClient

from app import tematica, funnel, main, mainserver as ms, pipeline, steps


def test_citation_bank_support_deduplica_e_reaproveita_cache(monkeypatch):
    from app.citations import CitationBank

    bank = CitationBank(check_support=True)
    bank.add("LO", {"row": 1, "title": "V1", "text": "A proéxis orienta as metas evolutivas da conscin."})
    asked: list[dict] = []

    def decide(_inp, questions, **k):
        asked.extend(questions)
        return [{"name": q["name"], "probability": 0.9} for q in questions]

    monkeypatch.setattr(ms, "decide", decide)
    txt = "- Item A: metas evolutivas da conscin [T1].\n- Item A: metas evolutivas da conscin [T1]."
    out1, weak1 = bank.support(txt)
    assert out1 == txt and weak1 == 0
    assert len(asked) == 1  # deduplicou dentro da mesma chamada

    # Segunda chamada no mesmo banco (ex.: refação de seção) reaproveita cache sem nova chamada à Decisions
    out2, weak2 = bank.support("- Item A: metas evolutivas da conscin [T1].")
    assert weak2 == 0 and "T1" in out2
    assert len(asked) == 1


def test_blocks_desambiguacao_mantem_criterios_e_aspectos(tematicas_de_teste):
    qs = tematica.TEMATICAS["desambiguacao"]["questions"]
    assert len(qs) == 3 and "DISTINGUE" in qs[0] and "vizinho" in qs[2]
    assert "contrapontos" in tematica.TEMATICAS["desambiguacao"]["aspects"]


def test_question_map_envia_lote_unico_com_excertos_deduplicados(monkeypatch):
    batches: list[list[dict]] = []

    def decide(_inp, questions, **k):
        batches.append(questions)
        return [{"name": q["name"], "type": "score", "score": 3} for q in questions]

    monkeypatch.setattr(funnel.ms, "decide", decide)
    entries = [
        {"source": "LO", "indexId": "lo", "item": {"text": "Mesmo trecho repetido sobre autocrítica."}},
        {"source": "DAC", "indexId": "dac", "item": {"text": "Mesmo trecho repetido sobre autocrítica."}},
        {"source": "EC", "indexId": "ec", "item": {"text": "Trecho diferente sobre cosmoética."}},
    ]
    out = funnel.question_map("sense", ["Pergunta 1?", "Pergunta 2?"], entries, ["T1", "T2", "T3"])
    assert len(batches) == 1
    assert len(batches[0]) == 4  # 2 perguntas × 2 excertos únicos
    assert out and out[0]["ids"] == ["T1", "T2", "T3"]


def test_cancelamento_cooperativo_no_mainserver(monkeypatch):
    called = False

    def post(*a, **k):
        nonlocal called
        called = True
        raise AssertionError("não deveria chamar HTTP após cancelamento")

    monkeypatch.setattr(ms._session, "post", post)

    def run():
        ms.set_cancel_check(lambda: (_ for _ in ()).throw(steps.Cancelled()))
        with pytest.raises(steps.Cancelled):
            ms.decide("inp", [{"type": "score", "name": "s0"}])

    contextvars.copy_context().run(run)
    assert not called


def test_recover_interrupted_jobs_e_telemetria(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "JOBS", {})
    jid = "20261111-120000-abcdef"
    job_dir = tmp_path / jid
    job_dir.mkdir()
    (job_dir / "result.json").write_text(json.dumps({
        "id": jid, "term": "Proéxis", "status": "running", "createdAt": "2026-11-11T12:00:00",
        "steps": [
            {"id": "canonica", "status": "done", "detail": "ok"},
            {"id": "modulos", "status": "running", "detail": "2/10"},
            {"id": "grafo", "status": "pending", "detail": ""},
        ],
        "result": {"schema": 4, "focus": {"content": "### Definição nuclear\nPreservado."}},
    }), encoding="utf-8")

    assert pipeline.recover_interrupted_jobs(tmp_path) == 1
    saved = pipeline.load_saved(jid)
    assert saved and saved["status"] == "error" and saved["interrupted"] is True
    assert saved["steps"][1]["status"] == "error" and saved["steps"][2]["status"] == "skipped"
    assert saved["result"]["focus"]["content"].startswith("### Definição nuclear")

    client = TestClient(main.app)
    res = client.get("/api/metrics")
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert "decisions" in body["mainserver"] and "llm" in body["mainserver"]
    assert body["pipeline"]["maxConcurrentJobs"] >= 1


def test_artigo_das_definicoes_respeita_o_genero():
    from app import prompts_common

    assert prompts_common.fix_article("O *decantação* é o processo depurador.", "decantação").startswith("A *decantação*")
    assert prompts_common.fix_article("A *paracérebro* é o cérebro extrafísico.", "paracérebro").startswith("O *paracérebro*")

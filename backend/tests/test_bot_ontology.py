"""Testes da Fase 3 do Modo BOT: Ontologia Viva (ingestão, consulta multi-salto, remoção e API)."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app import config, main, mainserver as ms, pipeline
from app.bot import ontology


def _write_research(root: Path, job_id: str, term: str) -> None:
    folder = root / job_id
    folder.mkdir(parents=True, exist_ok=True)
    payload = {
        "id": job_id,
        "term": term,
        "query": term,
        "status": "done",
        "createdAt": "2026-11-23T10:00:00",
        "settings": {"acepcao": "técnica energética"},
        "result": {
            "schema": 4,
            "corpusRevision": "2026-11",
            "canon": {"items": [
                {"id": "T1", "indexId": "ec", "source": "EC", "row": 55, "title": term,
                 "text": f"{term} exige intenção cosmoética e promove desassédio energético."},
            ]},
            "citations": [],
            "blocos": {
                term: {
                    "definologia": {
                        "nome": "Definologia",
                        "sintese": f"{term} é a prática diária de assistência energética [T1].",
                        "itens": [
                            {"titulo": "Definição", "texto": f"{term} é prática diária [T1].",
                             "tipo": "definicao", "citacoes": ["T1"], "sustentacao": "conferida"},
                        ],
                    },
                    "criteriologia": {
                        "nome": "Criteriologia",
                        "itens": [
                            {"titulo": "Intenção cosmoética", "texto": f"{term} exige intenção cosmoética [T1].",
                             "tipo": "descricao", "rotulo": "exige", "citacoes": ["T1"], "sustentacao": "conferida"},
                            {"titulo": "Sem apoio", "texto": "descartado [T1].",
                             "tipo": "descricao", "citacoes": ["T1"], "sustentacao": "indisponivel"},
                        ],
                    },
                },
            },
        },
    }
    (folder / "result.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def test_ontologia_ingestao_consulta_remocao_e_api(tmp_path: Path, monkeypatch):
    reports = tmp_path / "reports"
    db = tmp_path / "ontology.sqlite3"
    chats = tmp_path / "chats"
    monkeypatch.setattr(pipeline, "REPORTS_DIR", reports)
    monkeypatch.setattr(config, "BOT_ONTOLOGY_DB", db)
    monkeypatch.setattr(config, "BOT_CHATS_DIR", chats)

    jid = "20261123-100000-112233"
    _write_research(reports, jid, "Tenepes")

    client = TestClient(main.app)

    # 1. Rebuild via API
    reb = client.post("/api/bot/ontology/rebuild")
    assert reb.status_code == 200
    assert reb.json()["indexed"]["researches"] == 1
    assert reb.json()["stats"]["concepts"] == 1
    assert reb.json()["stats"]["assertions"] == 2  # item "indisponivel" não entra
    assert reb.json()["stats"]["edges"] == 1

    # 2. Consulta ontológica traz definição + aresta + evidência real
    got = ontology.query_ontology(["Tenepes"], db_path=db)
    assert "Tenepes" in got["summary"]
    assert "exige" in got["summary"]
    assert len(got["excerpts"]) == 1 and got["excerpts"][0]["row"] == 55

    # 3. BOT aberto usa a Ontologia Viva mesmo se busca ao vivo não trouxer nada
    monkeypatch.setattr(ms, "decide", lambda *a, **k: [])
    monkeypatch.setattr(ms, "term_context", lambda _t: {})
    monkeypatch.setattr(ms, "occurrences_multi", lambda *a, **k: {"results": []})
    monkeypatch.setattr(ms, "semantic_overview", lambda *a, **k: {"groups": []})
    seen_system: list[str] = []
    monkeypatch.setattr(
        ms, "llm",
        lambda system, user, **kw: seen_system.append(system) or "A tenepes exige intenção cosmoética [T1].",
    )
    created = client.post("/api/bot/sessions", json={"mode": "open"})
    cid = created.json()["session"]["id"]
    turn = client.post(f"/api/bot/sessions/{cid}/messages", json={
        "question": "Quais critérios a tenepes exige na prática?",
        "stream": False,
    })
    assert turn.status_code == 200
    assert any("ONTOLOGIA VIVA" in s for s in seen_system)
    assert turn.json()["message"]["citations"] == ["T1"]

    # 4. Exportação da conversa para .docx
    docx_resp = client.get(f"/api/bot/sessions/{cid}/docx")
    assert docx_resp.status_code == 200
    assert docx_resp.content.startswith(b"PK")  # zip/docx válido

    # 5. Exclusão da pesquisa pela API remove da Ontologia Viva automaticamente
    del_resp = client.delete(f"/api/research/{jid}")
    assert del_resp.status_code == 200 and del_resp.json()["ok"] is True
    st = client.get("/api/bot/ontology/stats").json()
    assert st["assertions"] == 0 and st["edges"] == 0 and st["concepts"] == 0

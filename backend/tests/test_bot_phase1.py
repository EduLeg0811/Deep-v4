"""Testes da Fase 1 do Modo BOT (NotebookLM sobre pesquisas salvas, isolamento e segurança)."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app import config, main, mainserver as ms, pipeline


def _write_research(root: Path, job_id: str, term: str, canon_items: list[dict], blocos: dict) -> None:
    folder = root / job_id
    folder.mkdir(parents=True, exist_ok=True)
    payload = {
        "id": job_id,
        "term": term,
        "query": term,
        "status": "done",
        "createdAt": "2026-11-23T09:00:00",
        "settings": {"acepcao": "o ser inteligente", "sources": ["ec_wv"]},
        "result": {
            "schema": 4,
            "canon": {"items": canon_items},
            "citations": canon_items,
            "blocos": {term: blocos},
            "sinteses": {term: {"sintese": {"texto": f"{term} é tema central [T1]."}}},
        },
    }
    (folder / "result.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def test_bot_sessao_turno_verifica_citacoes_e_sse(tmp_path: Path, monkeypatch):
    reports = tmp_path / "reports"
    chats = tmp_path / "chats"
    monkeypatch.setattr(pipeline, "REPORTS_DIR", reports)
    monkeypatch.setattr(config, "BOT_CHATS_DIR", chats)

    rid1 = "20261123-090000-aaaaaa"
    rid2 = "20261123-090100-bbbbbb"
    _write_research(
        reports, rid1, "Consciência",
        [{"id": "T1", "source": "EC", "indexId": "ec", "row": 10, "title": "Consciência",
          "text": "A consciência é o princípio inteligente do Cosmos."}],
        {"definologia": {"nome": "Definologia", "itens": [
            {"titulo": "Natureza", "texto": "a consciência é o princípio inteligente [T1].", "sustentacao": "conferida"}
        ]}},
    )
    _write_research(
        reports, rid2, "Recin",
        [{"id": "T1", "source": "DAC", "indexId": "dac", "row": 20, "title": "Recin",
          "text": "A recin é a reciclagem intraconsciencial promovida pela vontade."}],
        {"definologia": {"nome": "Definologia", "itens": [
            {"titulo": "Definição", "texto": "a recin é a reciclagem intraconsciencial [T1].", "sustentacao": "conferida"}
        ]}},
    )

    monkeypatch.setattr(ms, "embed", lambda _t: (_ for _ in ()).throw(RuntimeError("offline")))
    monkeypatch.setattr(ms, "decide", lambda _p, qs: [
        {"name": q["name"], "probabilities": [{"value": "integral", "probability": 1}]} for q in qs
    ])
    monkeypatch.setattr(
        ms, "llm",
        lambda system, user, **kw: (
            "A consciência é o princípio inteligente. [T1] A recin renova a vontade [T2]. "
            "Citação inventada [T99] deve sumir."
        ),
    )

    client = TestClient(main.app)

    # 1. Options expõe a feature flag
    opts = client.get("/api/options")
    assert opts.status_code == 200
    assert opts.json()["features"]["bot"] is True

    # 2. Cria sessão multi-pesquisa (remapeia T1 da 2ª pesquisa para T2)
    created = client.post("/api/bot/sessions", json={"researchIds": [rid1, rid2], "style": "analitico"})
    assert created.status_code == 200
    chat_id = created.json()["session"]["id"]

    # 3. Envia turno em modo JSON (stream=False)
    turn = client.post(f"/api/bot/sessions/{chat_id}/messages", json={
        "question": "Como consciência e recin se relacionam?",
        "stream": False,
    })
    assert turn.status_code == 200
    body = turn.json()
    msg = body["message"]
    assert "[T1]." in msg["content"]
    assert "[T2]." in msg["content"]
    assert "T99" not in msg["content"]
    assert msg["removedCitations"] == 1
    assert set(msg["citations"]) == {"T1", "T2"}
    assert len(body["citations"]) == 2

    # 4. Envia turno em modo SSE (stream=True)
    with client.stream("POST", f"/api/bot/sessions/{chat_id}/messages", json={
        "question": "Resuma para autopesquisa",
        "style": "autopesquisa",
        "stream": True,
    }) as resp:
        assert resp.status_code == 200
        raw_sse = "".join(resp.iter_text())
    assert "event: status" in raw_sse
    assert "event: done" in raw_sse

    # 5. Lista, recupera e apaga sessão
    listed = client.get(f"/api/bot/sessions?researchId={rid1}")
    assert listed.status_code == 200 and len(listed.json()["items"]) == 1
    assert listed.json()["items"][0]["messageCount"] == 4

    got = client.get(f"/api/bot/sessions/{chat_id}")
    assert got.status_code == 200 and len(got.json()["session"]["messages"]) == 4

    deleted = client.delete(f"/api/bot/sessions/{chat_id}")
    assert deleted.status_code == 200 and deleted.json()["ok"] is True
    assert client.get(f"/api/bot/sessions/{chat_id}").status_code == 404


def test_bot_rejeita_chat_id_invalido_e_pesquisa_inexistente(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path / "reports")
    monkeypatch.setattr(config, "BOT_CHATS_DIR", tmp_path / "chats")
    client = TestClient(main.app)

    assert client.get("/api/bot/sessions/nao-valido").status_code == 422
    assert client.post("/api/bot/sessions", json={"researchIds": ["20261123-090000-ffffff"]}).status_code == 404

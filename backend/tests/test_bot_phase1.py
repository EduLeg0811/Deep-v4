"""Testes do ciclo da conversa do Modo BOT: criar, perguntar (JSON e SSE), listar, recuperar e apagar."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app import config, main, mainserver as ms
from app.bot import engine

TRECHOS = [
    {"source": "EC", "indexId": "ec_wv", "row": 10, "title": "Consciência",
     "text": "A consciência é o princípio inteligente do Cosmos.", "via": "lexica"},
    {"source": "DAC", "indexId": "dac", "row": 20, "title": "Recin",
     "text": "A recin é a reciclagem intraconsciencial promovida pela vontade.", "via": "semantica"},
]


def _mini_funil(question: str, *_a, **_kw) -> dict:
    route = "followup" if question.startswith("Resuma") else "analitica"
    return {"route": route, "concepts": ["Consciência", "Recin"], "excerpts": [] if route == "followup" else TRECHOS,
            "sourcesUsed": ["ec_wv", "dac"]}


def test_bot_sessao_turno_verifica_citacoes_e_sse(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(config, "BOT_CHATS_DIR", tmp_path / "chats")
    monkeypatch.setattr(engine, "run_mini_funnel", _mini_funil)
    monkeypatch.setattr(ms, "embed", lambda _t: (_ for _ in ()).throw(RuntimeError("offline")))
    monkeypatch.setattr(ms, "decide", lambda _p, qs, **_kw: [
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
    assert client.get("/api/options").json()["features"]["bot"] is True

    created = client.post("/api/bot/sessions", json={"sources": ["ec_wv", "dac"], "style": "analitico"})
    assert created.status_code == 200
    session = created.json()["session"]
    assert session["mode"] == "open" and "researchIds" not in session
    chat_id = session["id"]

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
    assert [c["indexId"] for c in body["citations"]] == ["ec_wv", "dac"]
    assert "ontology" not in msg["retrievalReport"]["channels"]

    with client.stream("POST", f"/api/bot/sessions/{chat_id}/messages", json={
        "question": "Resuma para autopesquisa",
        "style": "autopesquisa",
        "stream": True,
    }) as resp:
        assert resp.status_code == 200
        raw_sse = "".join(resp.iter_text())
    assert "event: status" in raw_sse
    assert "event: done" in raw_sse

    listed = client.get("/api/bot/sessions")
    assert listed.status_code == 200 and len(listed.json()["items"]) == 1
    assert listed.json()["items"][0]["messageCount"] == 4

    got = client.get(f"/api/bot/sessions/{chat_id}")
    assert got.status_code == 200 and len(got.json()["session"]["messages"]) == 4
    # o acompanhamento não busca: refaz a resposta anterior com os trechos dela
    acompanhamento = got.json()["session"]["messages"][3]
    assert acompanhamento["route"] == "followup" and acompanhamento["retrievedIds"] == ["T1", "T2"]
    assert {c["id"] for c in got.json()["citations"]} == {"T1", "T2"}

    deleted = client.delete(f"/api/bot/sessions/{chat_id}")
    assert deleted.status_code == 200 and deleted.json()["ok"] is True
    assert client.get(f"/api/bot/sessions/{chat_id}").status_code == 404


def test_bot_rejeita_chat_id_invalido_e_conversa_inexistente(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(config, "BOT_CHATS_DIR", tmp_path / "chats")
    client = TestClient(main.app)

    assert client.get("/api/bot/sessions/nao-valido").status_code == 422
    assert client.get("/api/bot/sessions/20261123-090000-ffffff").status_code == 404


def test_bot_nao_lista_a_conversa_antiga_sobre_pesquisa_anexada(tmp_path: Path, monkeypatch):
    """As conversas gravadas antes do modo aberto único ficam no disco, mas fora da lista."""
    chats = tmp_path / "chats"
    chats.mkdir()
    monkeypatch.setattr(config, "BOT_CHATS_DIR", chats)
    antiga = {"id": "20261201-090000-aaaaaa", "title": "Conversa · Recin", "mode": "research",
              "researchIds": ["20261130-090000-bbbbbb"], "messages": []}
    (chats / "20261201-090000-aaaaaa.json").write_text(json.dumps(antiga), encoding="utf-8")

    client = TestClient(main.app)
    aberta = client.post("/api/bot/sessions", json={}).json()["session"]["id"]
    assert [s["id"] for s in client.get("/api/bot/sessions").json()["items"]] == [aberta]


def test_pergunta_de_como_vai_para_a_rota_analitica():
    from app.bot.mini_funnel import _classify_turn_fallback, classify_turn

    for q in ("como recuperar cons?", "Como fazer a tenepes?", "como posso desenvolver a lucidez?"):
        assert _classify_turn_fallback(q, has_history=False) == "analitica"
        assert classify_turn(q, has_history=False) == "analitica"  # sem chamar a IA
    assert _classify_turn_fallback("o que é recin?", has_history=False) == "simples"

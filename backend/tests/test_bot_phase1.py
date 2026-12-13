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


def _save(root: Path, job_id: str, term: str, settings: dict, result: dict) -> None:
    folder = root / job_id
    folder.mkdir(parents=True, exist_ok=True)
    from app import schema

    payload = {"id": job_id, "term": term, "query": term, "status": "done", "createdAt": "2026-12-12T10:00:00",
               "settings": settings, "result": {"schema": schema.VERSAO, **result}}
    (folder / "result.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def test_bot_le_os_trechos_da_busca_corpus_anexada(tmp_path: Path, monkeypatch):
    """A Busca Corpus não tem base canônica: o BOT lê os trechos da léxica e da semântica, numa lista só, sem repetir
    o parágrafo que as duas acharam."""
    from app.bot.context import build_session_context

    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    _save(tmp_path, "20261212-100000-cccccc", "recin", {"researchMode": "corpus", "searchType": "hybrid"}, {
        "lexical": {"sources": [{"indexId": "lo", "label": "LO", "items": [
            {"row": 7, "title": "Recin", "text": "A recin renova a vida.", "score": 9},
            {"row": 8, "title": "Recin", "text": "Recin exige autocrítica.", "score": 5},
        ]}]},
        "semantic": {"items": [
            {"indexId": "lo", "row": 7, "text": "A recin renova a vida.", "score": 0.7},
            {"indexId": "dac", "row": 30, "text": "A reciclagem íntima muda a conduta.", "score": 0.6},
        ]},
    })
    ctx = build_session_context(["20261212-100000-cccccc"])
    assert [(c["id"], c["indexId"], c["row"]) for c in ctx.canon_pool] == [("T1", "lo", 7), ("T2", "lo", 8),
                                                                          ("T3", "dac", 30)]
    assert ctx.static_text.startswith("## Busca Corpus: recin")


def test_bot_le_a_relacao_em_blocos_da_pesquisa_anexada(tmp_path: Path, monkeypatch):
    """A relação «A e B» vem em blocos nomeados (`relation.blocos`), como os da Compreensão."""
    from app.bot.context import build_session_context

    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    item = {"id": "T1", "indexId": "dac", "row": 5, "text": "Recin e recéxis andam juntas."}
    _save(tmp_path, "20261212-100100-dddddd", "recin e recéxis", {"researchMode": "deep"}, {
        "canon": {"items": [item]}, "citations": [item],
        "relation": {"blocos": {"contatos": {"nome": "Contatos", "itens": [
            {"titulo": "Ciclo", "texto": "a recin prepara a recéxis [T1].", "sustentacao": "conferida"},
        ]}}},
    })
    ctx = build_session_context(["20261212-100100-dddddd"])
    assert "### Contatos (relação entre os conceitos)" in ctx.static_text
    assert "a recin prepara a recéxis [T1]." in ctx.static_text

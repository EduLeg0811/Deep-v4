"""Testes da Fase 2 do Modo BOT: roteamento adaptativo, Mini-Funil ao vivo e modo aberto."""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app import config, main, mainserver as ms
from app.bot.mini_funnel import classify_turn


def test_classify_turn_roteamento_adaptativo():
    assert classify_turn("O que é pen?", has_history=False) == "simples"
    assert classify_turn("Defina recin", has_history=False) == "simples"
    assert classify_turn("Resuma em tabela os pontos principais", has_history=True) == "followup"
    assert classify_turn("Resuma em tabela os pontos principais", has_history=False) == "analitica"
    assert classify_turn(
        "Como diferenciar acoplamento energético áurico de assédio interconsciencial durante a tenepes?",
        has_history=False,
    ) == "analitica"


def test_bot_aberto_mini_funil_e_followup_sem_pesquisa_previa(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(config, "BOT_CHATS_DIR", tmp_path / "chats")

    lex_calls: list[str] = []
    sem_calls: list[str] = []

    monkeypatch.setattr(ms, "term_context", lambda term: {"definition": f"Definição rápida de {term}."})

    def fake_occ(term, sources, limit, order):
        lex_calls.append(term)
        return {"results": [
            {"indexId": "ec", "source": "EC", "row": 100, "title": "Tenepes",
             "text": "A tenepes exige horário fixo, local reservado e intencionalidade cosmoética."},
        ]}

    def fake_sem(query, limit, min_score, **kw):
        sem_calls.append(query)
        return {"groups": [{
            "indexId": "dac", "label": "DAC",
            "matches": [
                {"row": 200, "title": "Assistência", "text": "O acoplamento áurico sadio difere do assédio por preservar o discernimento."},
                # Duplicata do mesmo (ec, 100) — deve ser deduplicada
                {"indexId": "ec", "row": 100, "title": "Tenepes", "text": "duplicata"},
            ],
        }]}

    monkeypatch.setattr(ms, "occurrences_multi", fake_occ)
    monkeypatch.setattr(ms, "semantic_overview", fake_sem)
    monkeypatch.setattr(
        ms, "llm",
        lambda system, user, **kw: "A tenepes exige horário fixo [T1] e o acoplamento preserva discernimento [T2]. [T77]",
    )

    client = TestClient(main.app)

    # Cria sessão aberta (sem nenhuma pesquisa prévia)
    created = client.post("/api/bot/sessions", json={"mode": "open", "sources": ["ec_wv", "dac"]})
    assert created.status_code == 200
    chat_id = created.json()["session"]["id"]

    # Turno 1: pergunta complexa → rota analitica (Mini-Funil ao vivo)
    t1 = client.post(f"/api/bot/sessions/{chat_id}/messages", json={
        "question": "Como diferenciar acoplamento energético áurico de assédio durante a tenepes?",
        "stream": False,
    })
    assert t1.status_code == 200
    body1 = t1.json()
    assert body1["message"]["route"] == "analitica"
    assert body1["message"]["removedCitations"] == 1  # [T77] removido
    assert set(body1["message"]["citations"]) == {"T1", "T2"}
    assert len(body1["citations"]) == 2
    assert len(lex_calls) >= 1 and len(sem_calls) == 1

    # Turno 2: follow-up → zero busca adicional no corpus!
    lex_before, sem_before = len(lex_calls), len(sem_calls)
    t2 = client.post(f"/api/bot/sessions/{chat_id}/messages", json={
        "question": "Resuma em 2 tópicos",
        "stream": False,
    })
    assert t2.status_code == 200
    assert t2.json()["message"]["route"] == "followup"
    assert len(lex_calls) == lex_before and len(sem_calls) == sem_before

    # GET recupera as liveCitations salvas na sessão
    got = client.get(f"/api/bot/sessions/{chat_id}")
    assert got.status_code == 200
    assert len(got.json()["citations"]) == 2

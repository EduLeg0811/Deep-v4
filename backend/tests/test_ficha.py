"""Ficha do trecho (ADR 0004, fase 3): entrada em mensagens com chave de cache, perguntas por trecho e leitura das
respostas, sem rede (Decisions de mentira)."""
from app import ficha as fc
from app import mainserver as ms
from app.catalogo import BLOCOS, POR_ID


def _fake(monkeypatch):
    sent: list[dict] = []

    def decide(inp, questions, *, timeout=30, cache_key=None):
        sent.append({"input": inp, "questions": questions, "cache_key": cache_key})
        return [{"name": q["name"], "type": "score", "score": 3.0} if q["type"] == "score"
                else {"name": q["name"], "type": "predicate", "probability": 0.1} for q in questions]

    monkeypatch.setattr(ms, "decide", decide)
    return sent


def test_catalogo_tem_ids_unicos_e_escopo_com_termo():
    assert len(POR_ID) == len(BLOCOS)
    assert all("{termo}" in b.escopo for b in BLOCOS)


def test_ficha_manda_a_parte_fixa_em_cache_e_le_as_respostas(monkeypatch):
    sent = _fake(monkeypatch)
    trechos = [{"n": i, "text": t} for i, t in enumerate(["um efeito do termo", "outro trecho", "mais um"], start=1)]
    out = fc.ficha("termo", "sentido do termo", trechos, por_req=2)
    assert len(sent) == 2 and all(s["cache_key"] == fc.cache_key("termo") for s in sent)
    first = sent[0]["input"]
    assert first[0]["role"] == "developer" and "sentido do termo" in first[0]["content"]
    assert first[1]["role"] == "user" and "[n=1]" in first[1]["content"] and "[n=2]" in first[1]["content"]
    assert sent[0]["input"][0] == sent[1]["input"][0]  # a parte fixa é idêntica: é ela que o cache guarda
    assert {q["name"] for q in sent[0]["questions"]} == {"r1", "d1", "r2", "d2"}  # os blocos vão a `blocos_llm`
    assert out["fichas"][1] == {"rel": 3.0, "def": 0.1}
    assert out["stats"]["requisicoes"] == 2 and out["stats"]["falhas"] == 0


def test_grupo_que_falha_fica_de_fora(monkeypatch):
    _fake(monkeypatch)
    real = ms.decide
    calls = {"n": 0}

    def flaky(inp, qs, **kw):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("fora do ar")
        return real(inp, qs, **kw)

    monkeypatch.setattr(ms, "decide", flaky)
    out = fc.ficha("termo", "", [{"n": i, "text": "x"} for i in range(1, 5)], por_req=2, workers=1)
    assert out["stats"]["falhas"] == 2 and set(out["fichas"]) == {1, 2}


def test_decide_envia_mensagens_e_a_chave_de_cache(monkeypatch):
    seen: list[dict] = []
    monkeypatch.setattr(ms, "_hedged", lambda call, after, label, backup=None, **_: call())
    monkeypatch.setattr(ms, "_check", lambda res, label: res)
    monkeypatch.setattr(ms._session, "post", lambda url, json, timeout: seen.append(json) or {
        "answers": [{"name": q["name"], "type": "predicate", "probability": 0.5} for q in json["questions"]]})
    msgs = [{"role": "developer", "content": "fixo"}, {"role": "user", "content": "trecho"}]
    q = [{"type": "predicate", "name": "d1", "instructions": "x?"}]
    ms.decide(msgs, q, cache_key="ficha:t")
    ms.decide("texto", q)
    assert seen[0]["input"] == msgs and seen[0]["promptCacheKey"] == "ficha:t"
    assert "promptCacheKey" not in seen[1]

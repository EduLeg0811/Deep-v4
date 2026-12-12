"""1.4.201: um lote da Decisions que falha é repetido uma vez; se falhar de novo, só as perguntas dele ficam sem
resposta (antes, a falha de um lote levava a nota da obra inteira)."""
import contextvars

from app import mainserver as ms
from app import mainserver_cache as ms_cache


def _fake(monkeypatch, fails: dict[str, int]):
    """Falha `fails[primeira instrução do lote]` vezes antes de responder."""
    seen: dict[str, int] = {}

    def post(chunk):
        head = chunk[0]["instructions"]
        seen[head] = seen.get(head, 0) + 1
        if seen[head] <= fails.get(head, 0):
            raise ms.MainServerError("Decisions API: HTTP 502 — Decision inference is unavailable.")
        return {"answers": [{"name": q["name"], "type": "score", "score": 3} for q in chunk]}

    monkeypatch.setattr(ms, "_hedged", lambda call, after, label, backup=None, **_: call())
    monkeypatch.setattr(ms, "_check", lambda res, label: res)
    monkeypatch.setattr(ms._session, "post", lambda url, json, timeout: post(json["questions"]))
    monkeypatch.setattr(ms, "DECISIONS_MAX", 2)
    return seen


def _ask(texts):
    def run():
        ms_cache.cache_decisions("off")
        return ms.decide("termo", [{"type": "score", "name": f"s{i}", "instructions": t, "levels": [{"label": str(n)} for n in range(5)]} for i, t in enumerate(texts)])
    return contextvars.copy_context().run(run)


def test_lote_que_falha_uma_vez_e_repetido(monkeypatch):
    seen = _fake(monkeypatch, {"c": 1})
    out = _ask(["a", "b", "c", "d"])
    assert [x.get("score") for x in out] == [3, 3, 3, 3]
    assert seen["c"] == 2 and seen["a"] == 1


def test_lote_que_falha_duas_vezes_nao_leva_os_outros(monkeypatch):
    _fake(monkeypatch, {"c": 9})
    out = _ask(["a", "b", "c", "d", "e"])
    assert [x.get("score") for x in out] == [3, 3, None, None, 3]
    assert out[2]["type"] == "unavailable" and out[2]["name"] == "s2"


def test_todos_os_lotes_falham_registra_indisponibilidade(monkeypatch):
    _fake(monkeypatch, {"a": 9, "c": 9})
    assert {a["type"] for a in _ask(["a", "b", "c", "d"])} == {"unavailable"}

def test_lote_perdido_vai_ao_log_como_aviso(monkeypatch, caplog):
    """STATUS, item 100: o lote que falha e o que estoura o prazo aparecem no log em nível de aviso."""
    import threading

    _fake(monkeypatch, {"c": 9})
    with caplog.at_level("WARNING", logger=ms.log.name):
        _ask(["a", "b", "c", "d"])
    assert any("lote de 2 perguntas indisponível" in r.getMessage() for r in caplog.records)

    preso = threading.Event()
    monkeypatch.setattr(ms._session, "post", lambda url, json, timeout: preso.wait(5) or {"answers": []})
    caplog.clear()
    with caplog.at_level("WARNING", logger=ms.log.name):
        out = contextvars.copy_context().run(lambda: (ms_cache.cache_decisions("off"), ms.decide(
            "termo", [{"type": "score", "name": "s0", "instructions": "a", "levels": [{"label": "0"}, {"label": "1"}]}],
            timeout=0.2))[1])
    preso.set()
    assert out[0]["type"] == "unavailable"
    assert any("1 de 1 perguntas sem resposta no prazo (" in r.getMessage() for r in caplog.records)


def test_partial_response_preserves_names_types_and_explicit_refusal(monkeypatch):
    monkeypatch.setattr(ms, "_check", lambda res, label: res)
    monkeypatch.setattr(ms._session, "post", lambda *a, **k: {"answers": [
        {"name": "s3", "type": "score", "score": 4},
        {"name": "s1", "type": "refusal"},
        {"name": "s2", "type": "predicate", "probability": .95},
    ]})
    out = _ask(["a", "b", "c", "d"])
    assert [(a["name"], a["type"]) for a in out] == [
        ("s0", "unavailable"), ("s1", "refusal"), ("s2", "unavailable"), ("s3", "score")]


def test_busca_avalia_em_faixas_e_preserva_definicao_fora_do_topo(monkeypatch):
    from types import SimpleNamespace

    from app import funnel
    from app.run_lexical import LexicalSteps

    sizes = []

    def grade(sense, question, texts, **kwargs):
        sizes.append(len(texts))
        return [{"relevance": .8 if len(sizes) > 1 else .1, "ratingStatus": "avaliado"} for _ in texts]

    monkeypatch.setattr(funnel, "rate_and_tag", grade)
    run = SimpleNamespace(st={"aiCanon": 10}, lex_srcs=["obra"], warnings=set(), n=3)
    items = [{"row": i, "rank": i, "text": f"Parágrafo {i}."} for i in range(1, 150)]
    items.append({"row": 150, "rank": 150, "text": "Termo: definição curta.", "beyondTop": True})
    selected = LexicalSteps.rate_source_candidates(run, items, "sentido", "Termo", 3)
    assert sizes == [41, 40]
    assert selected[-1]["row"] == 150
    assert sum(x.get("relevance") == .8 for x in selected) == 40

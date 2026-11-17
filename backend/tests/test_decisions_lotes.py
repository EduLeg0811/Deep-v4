"""1.4.201: um lote da Decisions que falha é repetido uma vez; se falhar de novo, só as perguntas dele ficam sem
resposta (antes, a falha de um lote levava a nota da obra inteira)."""
import contextvars

import pytest

from app import mainserver as ms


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
        ms.cache_decisions("off")
        return ms.decide("termo", [{"type": "score", "name": f"s{i}", "instructions": t} for i, t in enumerate(texts)])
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
    assert out[2]["type"] == "refusal" and out[2]["name"] == "s2"


def test_todos_os_lotes_falham_levanta(monkeypatch):
    _fake(monkeypatch, {"a": 9, "c": 9})
    with pytest.raises(ms.MainServerError):
        _ask(["a", "b", "c", "d"])

"""Verso dos cards (1.4.121): cada chamada leva a etapa, o conceito e o tempo; os pedidos ficam à parte."""
import json


def _call(**kw):
    return {"requested": "gpt-6-luna", "model": "gpt-6-luna", "effort": "low", "downgraded": False, "cached": False,
            "inputTokens": 100, "outputTokens": 10, "ms": 1200, **kw}


def test_chamada_leva_o_conceito_e_o_pedido():
    import contextvars

    from app.run_common import CARD_PART, StepTrace

    base, prompts = [], []

    def in_part():
        CARD_PART.set("Leveza")
        t = StepTrace(base, "dossie", prompts)
        t.keep("sys", "user", "gpt-6-luna", "medium")
        t.append(_call())

    contextvars.copy_context().run(in_part)
    StepTrace(base, "relacao", prompts).append(_call())
    assert base[0]["part"] == "Leveza" and base[0]["step"] == "dossie" and "part" not in base[1]
    assert prompts == [{"step": "dossie", "part": "Leveza", "model": "gpt-6-luna", "effort": "medium",
                        "system": "sys", "user": "user"}]
    StepTrace(base, "x").keep("a", "b", "m", "low")  # sem onde guardar: nada acontece


def test_uso_por_card():
    from app.steps import _by_card

    got = _by_card([_call(step="secao:analogias", part="A"), _call(step="secao:analogias", part="A", ms=3000,
                                                                     effort="medium", cached=True),
                    _call(step="relacao")])
    a = got["A|secao:analogias"]
    assert (a["calls"], a["cachedCalls"], a["msMax"], a["msSum"]) == (2, 1, 3000, 4200)
    assert a["efforts"] == ["low", "medium"] and a["models"] == ["gpt-6-luna"]
    assert got["|relacao"]["calls"] == 1


def test_pedidos_salvos(tmp_path, monkeypatch):
    from app import pipeline

    jid = "20261104-120000-abcdef"
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "JOBS", {})
    assert pipeline.load_prompts(jid, "dossie") is None  # pesquisa inexistente
    (tmp_path / jid).mkdir()
    (tmp_path / jid / "result.json").write_text("{}", encoding="utf-8")
    assert pipeline.load_prompts(jid, "dossie") == []  # sem prompts.json
    rows = [{"step": "dossie", "system": "s", "user": "u"}, {"step": "dossie", "part": "A", "system": "s", "user": "u"},
            {"step": "foco", "system": "s", "user": "u"}]
    (tmp_path / jid / "prompts.json").write_text(json.dumps(pipeline._encode_prompts(rows)), encoding="utf-8")
    assert len(pipeline.load_prompts(jid, "dossie")) == 1
    assert len(pipeline.load_prompts(jid, "dossie,foco")) == 2
    assert pipeline.load_prompts(jid, "dossie", "A")[0]["part"] == "A"
    assert pipeline.load_prompts("../x", "dossie") is None

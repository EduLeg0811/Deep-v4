"""Relatório: cada chamada ao LLM marcada pela etapa, e o resumo por etapa e por modelo, com o custo."""
import pytest

from app import mainserver as ms
from app.config import usage_cost
from app.research import StepTrace
from app.steps import _llm_summary, add_graph_usage


def _call(model="gpt-6-luna", inp=100, out=10, cached=False):
    return {"requested": model, "model": model, "effort": "low", "downgraded": False,
            "cached": cached, "inputTokens": inp, "outputTokens": out}


def test_step_trace_tags_and_keeps_base():
    base: list = []
    StepTrace(base, "dossie").append(_call())
    StepTrace(base, "secao:etimologia").append(_call(inp=50, out=5))
    assert [t["step"] for t in base] == ["dossie", "secao:etimologia"]


def test_summary_by_step_and_model():
    trace = [{**_call(), "step": "dossie"}, {**_call(inp=0, out=0, cached=True), "step": "dossie"},
             {**_call("gpt-6.1-sol", 200, 20), "step": "tabelas"}, _call(inp=1, out=1)]
    s = _llm_summary(trace, {"model": "gpt-6-luna"})
    dossie = s["byStep"]["dossie"]
    assert (dossie["calls"], dossie["cachedCalls"], dossie["inputTokens"], dossie["outputTokens"]) == (2, 1, 100, 10)
    assert s["byStep"]["outros"]["calls"] == 1  # chamada sem etapa (pesquisas antigas, grafo)
    assert s["byModel"]["gpt-6.1-sol"]["inputTokens"] == 200
    assert s["inputTokens"] == 301
    # cada etapa pelo preço do seu modelo: o sol custa 20× o luna
    assert s["byStep"]["tabelas"]["cost"] == pytest.approx((200 * 2 + 20 * 10) / 1e6)
    assert s["cost"] == pytest.approx(sum(r["cost"] for r in s["byStep"].values()))


def test_usage_cost_uses_cache_prices():
    # 1.000 de entrada, dos quais 600 lidos do cache e 100 escritos nele, e 50 de saída, no gpt-6.1-terra
    row = {"inputTokens": 1000, "cachedTokens": 600, "cacheWriteTokens": 100, "outputTokens": 50}
    assert usage_cost("gpt-6.1-terra", row) == pytest.approx((300 * 1 + 600 * 0.05 + 100 * 1.25 + 50 * 5) / 1e6)


def test_decisions_enter_the_cost():
    calls = [{"n": 10, "ms": 900, "openaiMs": 800, "tokens": {"paid": 2, "inputTokens": 1_000_000, "cachedTokens": 0,
                                                              "cacheWriteTokens": 0}}]
    s = _llm_summary([{**_call(), "step": "dossie"}], {"model": "gpt-6-luna"}, ms.decisions_usage(calls))
    assert s["byStep"]["decisoes"]["calls"] == 2  # a cópia do hedging também foi paga
    assert s["byStep"]["decisoes"]["cost"] == pytest.approx(0.10)  # US$ 0,10 por 1M de entrada; saída não é cobrada
    assert s["calls"] == 1  # «Chamadas à IA» segue contando o LLM
    assert s["inputTokens"] == 1_000_100


def test_graph_usage_is_added_once():
    s = _llm_summary([{**_call(), "step": "dossie"}], {"model": "gpt-6-luna"})
    usage = {"trace": [_call(inp=1000, out=100)], "decisions": {"calls": 1, "inputTokens": 5000}}
    add_graph_usage(s, usage)
    add_graph_usage(s, usage)  # grafo refeito: substitui, não soma de novo
    assert s["byStep"]["grafo"]["calls"] == 2
    assert s["inputTokens"] == 100 + 1000 + 5000
    assert s["cost"] == pytest.approx(((100 + 1000 + 5000) * 0.10 + (10 + 100) * 0.50) / 1e6)


def test_hedge_copy_is_traced(monkeypatch):
    """Toda resposta paga entra no `trace`, inclusive a cópia do hedging (aqui, as duas chamadas respondem)."""
    import threading
    import time

    started = threading.Barrier(2, timeout=5)

    class Res:
        ok = True

        def json(self):
            return {"content": "x", "model": "gpt-6-luna", "usage": {"input_tokens": 7, "output_tokens": 3}}

    def post(*_a, **_kw):
        try:
            started.wait()  # a primeira só responde quando a cópia já saiu
        except threading.BrokenBarrierError:
            pass
        time.sleep(0.05)
        return Res()

    monkeypatch.setattr(ms._session, "post", post)
    trace: list = []
    ms.llm("s", "u", model="gpt-6-luna", trace=trace, hedge_after=0.01, cache="off")
    deadline = time.time() + 2
    while len(trace) < 2 and time.time() < deadline:
        time.sleep(0.01)
    assert len(trace) == 2 and all(t["inputTokens"] == 7 for t in trace)
def test_custo_tardio_reabre_com_total_idempotente(tmp_path, monkeypatch):
    import json

    from app import pipeline, schema

    job_id = "20261119-100000-ff1234"
    monkeypatch.setattr(pipeline, "REPORTS_DIR", tmp_path)
    folder = tmp_path / job_id
    folder.mkdir()
    path = folder / "result.json"
    path.write_text(json.dumps({"result": {"schema": schema.VERSAO,
                                          "llm": {"byStep": {"decisoes": {"cost": .01, "inputTokens": 100000}}}}}))
    pipeline.record_late_decision(job_id, {"paid": 1, "stage": "ficha", "inputTokens": 10000})
    first = pipeline.load_saved(job_id)
    assert first["result"]["llm"]["cost"] == .011
    assert first["result"]["decisions"]["lateByStage"]["ficha"]["paidResponses"] == 1
    path.write_text(json.dumps(first))
    assert pipeline.load_saved(job_id)["result"]["llm"]["cost"] == .011

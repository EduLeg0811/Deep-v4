"""A conta do custo da pesquisa (Relatório): ferramentas, cache de 12 h, contexto longo, contas próprias e hedging."""
import contextvars

import pytest

from app import mainserver as ms
from app.config import usage_cost
from app.usage import llm_summary, add_step_usage
from app import mainserver_cache as ms_cache, mainserver_telemetria as telemetria


def test_preco_por_chamada_com_ferramentas_cache_de_12h_e_contexto_longo():
    base = {"inputTokens": 1_000_000, "outputTokens": 0}
    assert usage_cost("gpt-6.1-terra", base) == pytest.approx(1.00)
    assert usage_cost("gpt-6.1-terra", {**base, "webSearches": 3, "fileSearches": 4}) == pytest.approx(1.04)
    w = {"inputTokens": 1_000_000, "cacheWriteTokens": 1_000_000, "cacheWrite12hTokens": 400_000}
    assert usage_cost("gpt-6.1-terra", w) == pytest.approx(0.6 * 1.25 + 0.4 * 2.50)
    longo = {"inputTokens": 300_000, "outputTokens": 100_000}
    assert usage_cost("gpt-6.1-terra", longo) == pytest.approx(0.3 + 0.5)  # numa soma, o preço comum
    assert usage_cost("gpt-6.1-terra", longo, one_call=True) == pytest.approx(0.6 + 0.75)


def test_uso_conta_as_buscas_da_resposta():
    data = {"usage": {"input_tokens": 50, "output_tokens": 5, "input_tokens_details": {
        "cache_write_tokens": 10, "cache_write_tokens_details": {"ttl_12h_tokens": 4}}},
        "raw": {"output": [{"type": "web_search_call", "action": {"type": "search"}},
                           {"type": "web_search_call", "action": {"type": "open_page"}},
                           {"type": "web_search_call"}, {"type": "file_search_call"}, {"type": "message"}]}}
    u = telemetria.tokens_pagos(data)
    assert u["webSearches"] == 2 and u["fileSearches"] == 1 and u["cacheWrite12hTokens"] == 4


def test_conta_propria_entra_na_da_pesquisa():
    run_trace: list = []

    def run():
        ms.sink_llm(run_trace)
        local = ms.LocalTrace("blocos")
        local.append({"model": "gpt-6-luna", "inputTokens": 10})
        return local

    local = contextvars.copy_context().run(run)
    assert len(local) == 1 and run_trace == [{"model": "gpt-6-luna", "inputTokens": 10, "step": "blocos"}]
    assert contextvars.Context().run(lambda: ms.LocalTrace("x").sink) is None  # fora da pesquisa, só a conta própria


def test_chamada_com_ferramenta_nao_tem_copia(monkeypatch):
    seen = []
    monkeypatch.setattr(ms, "_hedged", lambda call, after, *a, **k: seen.append(after) or {"content": "ok"})
    monkeypatch.setattr(ms_cache, "json_get", lambda p: None)
    monkeypatch.setattr(ms_cache, "llm_put", lambda p, d: None)
    ms.llm("s", "u", model="gpt-6.1-terra", tools=[{"type": "web_search"}])
    ms.llm("s", "u", model="gpt-6.1-terra")
    assert seen == [None, ms.HEDGE_LLM_AFTER]


def test_sob_demanda_soma_no_relatorio():
    llm = llm_summary([{"model": "gpt-6-luna", "requested": "gpt-6-luna", "effort": "low", "downgraded": False,
                         "step": "dossie", "inputTokens": 100_000}], {})
    add_step_usage(llm, "sobDemanda", [{"model": "gpt-6-luna", "inputTokens": 100_000, "webSearches": 1}],
                   [{"tokens": {"paid": 1, "inputTokens": 1_000_000}}])
    assert llm["byStep"]["sobDemanda"]["calls"] == 2
    assert llm["cost"] == pytest.approx(0.01 + 0.01 + 0.01 + 0.1)  # a Decisions somada: sem contexto longo

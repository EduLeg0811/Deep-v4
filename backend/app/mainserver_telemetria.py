"""A medida do cliente do MainServer: a telemetria operacional (chamadas, cache, duplicatas, em voo e latências; o
Painel de diagnóstico, `/api/health` e `/api/runtime`) e a conta das chamadas à Decisions de uma pesquisa (o Relatório)."""
from __future__ import annotations

import contextlib
import threading
import time
from collections import deque
from typing import Any, Literal

from .config import DECISIONS_MAX_CONCURRENT, DECISIONS_MODEL, LLM_MAX_CONCURRENT, usage_cost

SLOW_DECISIONS = 4.0          # o Relatório conta como lenta a chamada que passa disto

_lock = threading.Lock()
_contas: dict[str, Any] = {
    "decisionsCalls": 0,
    "decisionsCacheHits": 0,
    "decisionsCacheMisses": 0,
    "decisionsHedges": 0,
    "decisionsInFlight": 0,
    "decisionsLatenciesMs": deque(maxlen=100),
    "llmCalls": 0,
    "llmCacheHits": 0,
    "llmHedges": 0,
    "llmInFlight": 0,
    "llmLatenciesMs": deque(maxlen=100),
}


def soma(**deltas: int) -> None:
    with _lock:
        for k, n in deltas.items():
            _contas[k] += n


def fim(servico: Literal["decisions", "llm"], t0: float) -> None:
    """A chamada que começou em `t0` (perf_counter) terminou: sai do voo e entra nas latências."""
    with _lock:
        _contas[f"{servico}InFlight"] -= 1
        _contas[f"{servico}LatenciesMs"].append(round((time.perf_counter() - t0) * 1000))


def _pct(values: deque[int], p: float) -> int:
    if not values:
        return 0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((len(s) - 1) * p))))
    return s[idx]


def snapshot() -> dict[str, Any]:
    """Snapshot de telemetria operacional do cliente MainServer (latências, filas e uso de cache)."""
    with _lock:
        d_lat = deque(_contas["decisionsLatenciesMs"])
        l_lat = deque(_contas["llmLatenciesMs"])
        return {
            "decisions": {
                "calls": _contas["decisionsCalls"],
                "cacheHits": _contas["decisionsCacheHits"],
                "cacheMisses": _contas["decisionsCacheMisses"],
                "hedges": _contas["decisionsHedges"],
                "inFlight": _contas["decisionsInFlight"],
                "maxConcurrent": DECISIONS_MAX_CONCURRENT,
                "p50Ms": _pct(d_lat, 0.50),
                "p95Ms": _pct(d_lat, 0.95),
            },
            "llm": {
                "calls": _contas["llmCalls"],
                "cacheHits": _contas["llmCacheHits"],
                "hedges": _contas["llmHedges"],
                "inFlight": _contas["llmInFlight"],
                "maxConcurrent": LLM_MAX_CONCURRENT,
                "p50Ms": _pct(l_lat, 0.50),
                "p95Ms": _pct(l_lat, 0.95),
            },
        }


def decisions_summary(calls: list[dict[str, Any]]) -> dict[str, Any]:
    """Resumo para o Relatório: chamadas, espera somada e maior, tempo da OpenAI, quantas passaram de 4 s e
    quantas respostas vieram do cache (perguntas: total e reaproveitadas)."""
    return {
        "calls": sum(1 for c in calls if c.get("asked", 1)),  # as respondidas só pelo cache não chamaram a OpenAI
        "waitMs": sum(c["ms"] for c in calls),
        "maxMs": max((c["ms"] for c in calls), default=0),
        "openaiMs": sum(c["openaiMs"] for c in calls),
        "slow": sum(1 for c in calls if c["ms"] > SLOW_DECISIONS * 1000),
        "questions": sum(c.get("n") or 0 for c in calls),
        "cached": sum(c.get("cached") or 0 for c in calls),
        **{k: sum(c.get(k) or 0 for c in calls)
           for k in ("attempts", "failedAttempts", "pending", "unavailable", "refused")},
    }


def snapshot_decisions(calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Fecha os totais e os IDs no mesmo ponto do tempo para a conciliação."""
    snapshots = []
    for call in list(calls):
        with call.get("_payment_lock") or contextlib.nullcontext():
            snapshots.append({**{k: v for k, v in call.items() if k != "_payment_lock"},
                              "tokens": dict(call.get("tokens") or {}),
                              "attemptIds": list(call.get("attemptIds") or [])})
    return snapshots


def decisions_usage(calls: list[dict[str, Any]]) -> dict[str, int]:
    """Tokens de entrada pagos à Decisions (a saída não é cobrada), somadas as cópias do hedging."""
    out = {"calls": 0, "inputTokens": 0, "cachedTokens": 0, "cacheWriteTokens": 0}
    for c in calls:
        t = c.get("tokens") or {}
        out["calls"] += int(t.get("paid") or 0)
        for k in ("inputTokens", "cachedTokens", "cacheWriteTokens"):
            out[k] += int(t.get(k) or 0)
    return out


def decisions_by_stage(calls: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for call in calls:
        groups.setdefault(call.get("stage") or "outros", []).append(call)
    return {stage: {**decisions_summary(group), "paidResponses": usage["calls"],
                    **{k: n for k, n in usage.items() if k != "calls"},
                    "cost": round(usage_cost(DECISIONS_MODEL, usage), 6)}
            for stage, group in groups.items() if (usage := decisions_usage(group))}


def tokens_pagos(data: dict[str, Any]) -> dict[str, int]:
    """Tokens pagos de uma resposta: `inputTokens` já inclui os lidos do cache do prompt e os escritos nele
    (`cacheWrite12hTokens`, a parte com retenção de 12 h, custa o dobro); `webSearches` e `fileSearches`, as chamadas
    das ferramentas da OpenAI, cobradas à parte (na busca na web, só a ação «search»)."""
    u = data.get("usage") or {}
    d = u.get("input_tokens_details") or {}
    out = {"inputTokens": int(u.get("input_tokens") or 0), "cachedTokens": int(d.get("cached_tokens") or 0),
           "cacheWriteTokens": int(d.get("cache_write_tokens") or 0), "outputTokens": int(u.get("output_tokens") or 0)}
    w12 = int((d.get("cache_write_tokens_details") or {}).get("ttl_12h_tokens") or 0)
    if w12:
        out["cacheWrite12hTokens"] = w12
    items = [i for i in ((data.get("raw") or {}).get("output") or []) if isinstance(i, dict)]
    web = sum(1 for i in items if i.get("type") == "web_search_call"
              and str((i.get("action") or {}).get("type") or "search") == "search")
    files = sum(1 for i in items if i.get("type") == "file_search_call")
    if web:
        out["webSearches"] = web
    if files:
        out["fileSearches"] = files
    return out

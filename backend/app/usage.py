"""Contabilização de tokens, chamadas, modelos e custos da pesquisa (LLM, Decisions API e Grafo)."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from . import mainserver as ms
from .config import usage_cost

_PROMPT_FILES = (
    *sorted(p.name for p in Path(__file__).parent.glob("prompts*.py")),
    "associations.py",
    "graph.py",
    "tematica.py",
)
PROMPTS_VERSION = hashlib.sha1(b"".join(
    (Path(__file__).parent / f).read_bytes() for f in _PROMPT_FILES
)).hexdigest()[:10]

USAGE_KEYS = ("inputTokens", "cachedTokens", "cacheWriteTokens", "outputTokens", "cacheWrite12hTokens", "webSearches",
              "fileSearches")


def _llm_summary(trace: list[dict[str, Any]], st: dict[str, Any],
                 decisions: dict[str, int] | None = None) -> dict[str, Any]:
    """Modelos e esforços que o MainServer confirmou ter usado nas chamadas desta pesquisa, com os tokens e o custo.
    `decisions` (mainserver.decisions_usage): a entrada paga à Decisions API, que entra como a etapa «decisoes»."""
    order = ["none", "low", "medium", "high", "xhigh", "max"]
    trace = list(trace)  # cópias do hedging ainda podem chegar de outras threads
    out = {
        "requested": st.get("model"),
        "models": sorted({t["model"] for t in trace}),
        "efforts": sorted({t["effort"] for t in trace}, key=lambda e: order.index(e) if e in order else 99),
        "calls": len(trace),
        "cachedCalls": sum(1 for t in trace if t.get("cached")),
        "promptsVersion": PROMPTS_VERSION,
        "mismatch": any(t["model"] != t["requested"] for t in trace),
        "downgraded": any(t["downgraded"] for t in trace),
        # Relatório: tokens e custo por etapa e por modelo (preços em config.PRICES)
        "byStep": _tally(trace, "step"),
        "byModel": _tally(trace, "model"),
        # verso de cada card: as chamadas de cada etapa (e conceito), com modelo, esforço e tempo
        "byCard": _by_card(trace),
        # modelo de cada etapa (a aba Base canônica mostra que card usou qual)
        "stepModels": {str(t.get("step") or "outros"): t["model"] for t in trace},
    }
    if decisions and decisions.get("calls"):
        row = {"calls": decisions["calls"], "cachedCalls": 0, **{k: int(decisions.get(k) or 0) for k in USAGE_KEYS}}
        row["cost"] = round(usage_cost(ms.DECISIONS_MODEL, row), 6)
        out["byStep"]["decisoes"] = row
        out["stepModels"]["decisoes"] = ms.DECISIONS_MODEL
    return _usage_totals(out)


def _usage_totals(llm: dict[str, Any]) -> dict[str, Any]:
    """Totais de tokens e custo a partir das etapas (a Decisions e o grafo inclusos; as chamadas são as do LLM)."""
    rows = list((llm.get("byStep") or {}).values())
    for k in USAGE_KEYS:
        llm[k] = sum(int(r.get(k) or 0) for r in rows)
    llm["cost"] = round(sum(float(r.get("cost") or 0) for r in rows), 6)
    return llm


def _tally(trace: list[dict[str, Any]], key: str) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for t in trace:
        row = out.setdefault(str(t.get(key) or "outros"),
                             {"calls": 0, "cachedCalls": 0, **dict.fromkeys(USAGE_KEYS, 0), "cost": 0.0})
        row["calls"] += 1
        row["cachedCalls"] += 1 if t.get("cached") else 0
        for k in USAGE_KEYS:
            row[k] += int(t.get(k) or 0)
        row["cost"] += usage_cost(t["model"], t, one_call=True)
    for row in out.values():
        row["cost"] = round(row["cost"], 6)
    return out


def _by_card(trace: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """As chamadas de cada card, por conceito («conceito|card»; num conceito só, «|card»; o card é a etapa, salvo onde
    uma etapa tem vários, como as analogias): quantas, do cache,
    tokens, custo, modelos e esforços usados e o tempo (a mais demorada e a soma: as do mesmo card correm em paralelo)."""
    out: dict[str, dict[str, Any]] = {}
    for t in trace:
        key = f"{t.get('part') or ''}|{t.get('card') or t.get('step') or 'outros'}"
        row = out.setdefault(key, {"calls": 0, "cachedCalls": 0, **dict.fromkeys(USAGE_KEYS, 0), "cost": 0.0,
                                   "models": [], "efforts": [], "msMax": 0, "msSum": 0})
        row["calls"] += 1
        row["cachedCalls"] += 1 if t.get("cached") else 0
        for k in USAGE_KEYS:
            row[k] += int(t.get(k) or 0)
        row["cost"] += usage_cost(t["model"], t, one_call=True)
        for k, v in (("models", t.get("model")), ("efforts", t.get("effort"))):
            if v and v not in row[k]:
                row[k].append(v)
        row["msMax"] = max(row["msMax"], int(t.get("ms") or 0))
        row["msSum"] += int(t.get("ms") or 0)
    for row in out.values():
        row["cost"] = round(row["cost"], 6)
    return out


def add_graph_usage(llm: dict[str, Any], usage: dict[str, Any]) -> dict[str, Any]:
    """Soma ao resumo da pesquisa o que o grafo gastou (`usage` de graph.metered), como a etapa «grafo». Um grafo
    refeito substitui o anterior: a conta é a do grafo atual."""
    by_step = llm.setdefault("byStep", {})
    trace_row = _tally(usage.get("trace") or [], "step").get("outros") or {}
    dec = usage.get("decisions") or {}
    row = {"calls": int(trace_row.get("calls") or 0) + int(dec.get("calls") or 0),
           "cachedCalls": int(trace_row.get("cachedCalls") or 0),
           **{k: int(trace_row.get(k) or 0) + int(dec.get(k) or 0) for k in USAGE_KEYS}}
    row["cost"] = round(float(trace_row.get("cost") or 0) + usage_cost(ms.DECISIONS_MODEL, dec), 6)
    if row["calls"]:
        by_step["grafo"] = row
    return _usage_totals(llm)


def add_step_usage(llm: dict[str, Any], step: str, trace: list[dict[str, Any]],
                   decisions: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Soma ao resumo da pesquisa o que um passo feito depois dela gastou (a produção sob demanda dos blocos): o LLM e
    a Decisions numa etapa só, que acumula a cada vez."""
    by_step = llm.setdefault("byStep", {})
    row = by_step.setdefault(step, {"calls": 0, "cachedCalls": 0, **dict.fromkeys(USAGE_KEYS, 0), "cost": 0.0})
    for r in [*_tally(trace, "x").values()]:
        for k in ("calls", "cachedCalls", *USAGE_KEYS):
            row[k] = int(row.get(k) or 0) + int(r.get(k) or 0)
        row["cost"] = float(row.get("cost") or 0) + float(r["cost"])
    dec = ms.decisions_usage(decisions or [])
    if dec.get("calls"):
        row["calls"] += dec["calls"]
        for k in ("inputTokens", "cachedTokens", "cacheWriteTokens"):
            row[k] += int(dec.get(k) or 0)
        row["cost"] += usage_cost(ms.DECISIONS_MODEL, dec)
    row["cost"] = round(row["cost"], 6)
    llm["calls"] = int(llm.get("calls") or 0) + sum(1 for _ in trace)
    return _usage_totals(llm)


def _safe_filename(value: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "", value).strip()[:80] or "Pesquisa"

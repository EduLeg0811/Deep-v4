"""Grade 2×2 do benchmark: a recuperação (Vector Store × Mini-Funil) cruzada com a redação (padrão × Grounded).

A mesma pergunta gera quatro respostas, com o mesmo modelo e o mesmo esforço:

- Vector Store + padrão: o BOT Padrão da comparação A/B (o modelo busca no Vector Store pelo file search);
- Vector Store + Grounded: os mesmos pedaços que essa busca trouxe, numerados [T#] e redigidos pelo BOT Grounded;
- Mini-Funil + padrão: os trechos do Mini-Funil entregues ao prompt padrão, sem conferência;
- Mini-Funil + Grounded: o BOT Grounded como ele é.

A redação Grounded é o prompt, a verbosidade e a conferência dele (`engine.write_grounded`); a padrão é o
`STANDARD_SYSTEM` da comparação, sem conferência. Um juiz cego dá nota às quatro, em ordem sorteada. Módulo de
benchmark: não grava conversa nem alimenta pesquisa.
"""
from __future__ import annotations

import time
from typing import Any

from .. import acepcao, mainserver as ms
from ..config import VECTOR_STORE_LABEL, usage_cost
from .compare import STANDARD_SYSTEM, judge_blind
from .context import format_excerpts
from .engine import in_scope, write_grounded
from .mini_funnel import BOT_DEFAULT_SOURCES, run_mini_funnel
from .prompts import BotStyle

CELLS: dict[str, str] = {
    "vs_padrao": "Vector Store + prompt padrão",
    "vs_grounded": "Vector Store + prompt Grounded",
    "mf_padrao": "Mini-Funil + prompt padrão",
    "mf_grounded": "Mini-Funil + prompt Grounded",
}
VECTOR_MAX_RESULTS = 24


def _cost(model: str, trace: list[dict[str, Any]]) -> float:
    tok = {k: sum(int(t.get(k) or 0) for t in trace)
           for k in ("inputTokens", "cachedTokens", "cacheWriteTokens", "outputTokens")}
    return round(usage_cost(model, tok), 6)


def _numbered(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{**item, "id": f"T{i}"} for i, item in enumerate(items, 1)]


def vector_store_excerpts(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Os pedaços do file search como trechos [T#]: o arquivo faz as vezes de obra, e o pedaço inteiro vai à IA."""
    return _numbered([
        {
            "indexId": "vector_store",
            "row": i,
            "source": str(c.get("filename") or "").rsplit(".", 1)[0],
            "title": "",
            "text": str(c["text"]),
            "contextText": str(c["text"]),
            "via": "vector_store",
            "relevance": c.get("score"),
        }
        for i, c in enumerate(chunks, 1)
    ])


def _cell_padrao(user_prompt: str, *, model: str, effort: str, **llm_kw: Any) -> tuple[str, float, int]:
    t0 = time.perf_counter()
    trace: list[dict[str, Any]] = ms.LocalTrace("bot_grade")
    raw = ms.llm(STANDARD_SYSTEM, user_prompt, model=model, effort=effort, verbosity="medium", rag=False,
                 trace=trace, **llm_kw)
    return str(raw or "").strip(), _cost(model, trace), round((time.perf_counter() - t0) * 1000)


def _cell_grounded(q: str, excerpts: list[dict[str, Any]], *, style: BotStyle, route: str, model: str,
                   effort: str, **kw: Any) -> dict[str, Any]:
    t0 = time.perf_counter()
    trace: list[dict[str, Any]] = ms.LocalTrace("bot_grade")
    written = write_grounded(q, excerpts, by_id={e["id"]: e for e in excerpts}, style=style, route=route,
                             model=model, effort=effort, trace=trace, **kw)
    return {
        "answer": written["content"],
        "excerpts": len(excerpts),
        "citations": len(written["citations"]),
        "evidenceState": written["evidenceState"],
        "evidenceClaims": dict(written["claims"]),
        "costUsd": _cost(model, trace),
        "ms": round((time.perf_counter() - t0) * 1000),
    }


def run_grid(
    question: str,
    *,
    style: BotStyle,
    model: str,
    effort: str,
    sources: list[str] | None = None,
    run_judge: bool = True,
) -> dict[str, Any]:
    """As quatro células da grade para uma pergunta, e o juiz cego sobre elas."""
    q = question.strip()
    if not q:
        raise ValueError("A pergunta não pode estar vazia.")
    t0 = time.perf_counter()
    attempts: list[dict[str, Any]] = []
    cells: dict[str, dict[str, Any]] = {}
    with ms.capture_attempts(attempts):
        # 1. Vector Store + padrão, guardando os pedaços que a busca trouxe
        chunks: list[dict[str, Any]] = []
        answer, cost, ms_vs = _cell_padrao(q, model=model, effort=effort, vector_store=VECTOR_STORE_LABEL,
                                           vector_max_results=VECTOR_MAX_RESULTS, file_search_results=chunks)
        vs_excerpts = vector_store_excerpts(chunks)
        cells["vs_padrao"] = {"answer": answer, "excerpts": len(vs_excerpts), "costUsd": cost, "ms": ms_vs}

        # 2. Mini-Funil
        mf = run_mini_funnel(q, sources or None, has_history=False)
        allowed = set(acepcao.resolve_scope({"sources": sources} if sources else {},
                                            default_sources=list(BOT_DEFAULT_SOURCES))["sources"])
        mf_excerpts = _numbered([item for item in mf["excerpts"] if in_scope(item, allowed)])
        route = mf["route"]

        # 3. As outras três redações
        cells["vs_grounded"] = _cell_grounded(q, vs_excerpts, style=style, route=route, model=model, effort=effort)
        answer, cost, ms_mp = _cell_padrao(
            f"TRECHOS DO ACERVO ENCONTRADOS PARA A PERGUNTA:\n{format_excerpts(mf_excerpts) or '(nenhum)'}\n\n"
            f"PERGUNTA DO USUÁRIO:\n{q}",
            model=model, effort=effort,
        )
        cells["mf_padrao"] = {"answer": answer, "excerpts": len(mf_excerpts), "costUsd": cost, "ms": ms_mp}
        cells["mf_grounded"] = _cell_grounded(
            q, mf_excerpts, style=style, route=route, model=model, effort=effort,
            glossary_notes=list(mf.get("glossary") or []), low_coverage=bool(mf.get("lowCoverage")),
            sources_used=list(mf.get("sourcesUsed") or []),
        )

        # 4. Juiz cego das quatro
        judge = None
        answers = {k: c["answer"] for k, c in cells.items() if str(c["answer"]).strip()}
        if run_judge and len(answers) >= 2:
            judge = judge_blind(q, answers, CELLS, model=model, effort=effort)
            for key, score in (judge.get("scores") or {}).items():
                cells[key]["score"] = score

    paid = [row for row in attempts if row["status"] == "paid" and row.get("model")]
    total = round(sum(usage_cost(row["model"], row, one_call=True) for row in paid), 6)
    return {
        "route": route,
        "concepts": mf.get("concepts") or [],
        "cells": {k: {"label": CELLS[k], **cells[k]} for k in CELLS},
        "judge": judge,
        "costUsd": total,
        "ms": round((time.perf_counter() - t0) * 1000),
    }


def grid_summary(entries: list[dict[str, Any]]) -> dict[str, Any] | None:
    """A média do placar de cada célula e as vitórias, sobre as entradas da grade que têm placar."""
    scored = [e["grid"]["cells"] for e in entries
              if isinstance(e.get("grid"), dict) and all("score" in c for c in e["grid"].get("cells", {}).values())
              and e["grid"].get("cells")]
    if not scored:
        return None
    out: dict[str, Any] = {"questions": len(scored), "cells": {}}
    for key, label in CELLS.items():
        values = [float(cells[key]["score"]) for cells in scored if key in cells]
        wins = sum(1 for cells in scored if key in cells
                   and cells[key]["score"] == max(c["score"] for c in cells.values()))
        out["cells"][key] = {"label": label, "mean": round(sum(values) / len(values), 2) if values else None,
                             "wins": wins}
    # o efeito de cada eixo: a diferença média entre as duas metades da grade
    def axis(a: tuple[str, str], b: tuple[str, str]) -> float:
        diffs = [(cells[b[0]]["score"] + cells[b[1]]["score"] - cells[a[0]]["score"] - cells[a[1]]["score"]) / 2
                 for cells in scored]
        return round(sum(diffs) / len(diffs), 2)
    out["efeitoRecuperacao"] = axis(("vs_padrao", "vs_grounded"), ("mf_padrao", "mf_grounded"))
    out["efeitoRedacao"] = axis(("vs_padrao", "mf_padrao"), ("vs_grounded", "mf_grounded"))
    return out

"""Projeção léxica de pesquisas gravadas para exibição."""

from __future__ import annotations

from typing import Any

from .textutil import query_matches, to_engine_syntax


def lexical_for_display(data: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    """Remove achados antigos que casaram só no título, preservando o relatório gravado."""
    lexical = result.get("lexical") or {}
    if data.get("status") != "done" or (data.get("settings") or {}).get("researchMode") != "corpus" or not lexical.get("sources"):
        return result
    query = to_engine_syntax(lexical.get("query") or data.get("query") or data.get("term") or "")
    if not query:
        return result
    sources, zero = [], list(lexical.get("zeroSources") or [])
    by_source: dict[str, dict[str, Any]] = {}
    excluded = 0
    titles: dict[str, bool] = {}
    for source in lexical["sources"]:
        initial = source.get("items") or []
        saved = [*initial, *(source.get("more") or [])]
        kept = []
        for item in saved:
            title = item.get("title") or ""
            if title not in titles:
                titles[title] = bool(title) and query_matches(title, query)
            # Um recorte pode omitir parte da consulta que constava do parágrafo original.
            if item.get("trimmed") or not titles[title] or query_matches(item.get("text") or "", query):
                kept.append(item)
        removed = len(saved) - len(kept)
        if not removed:
            sources.append(source)
            continue
        excluded += removed
        total = max(len(kept), source["total"] - removed)
        shown = min(len(initial), len(kept))
        updated = {**source, "items": kept[:shown], "more": kept[shown:], "total": total, "shown": shown}
        by_source[source["code"]] = updated
        if total:
            sources.append(updated)
        else:
            zero.append({"indexId": source["indexId"], "label": source["label"]})
    if not excluded:
        return result
    revised = {**lexical, "sources": sources, "zeroSources": sorted(zero, key=lambda s: s["label"]),
               "totalFound": max(0, lexical["totalFound"] - excluded)}
    out = {**result, "lexical": revised}
    if "stats" in result:
        out["stats"] = [
            {**row, "total": changed["total"], "shown": changed["shown"]} if (changed := by_source.get(row["code"])) else row
            for row in result["stats"]
        ]
    return out

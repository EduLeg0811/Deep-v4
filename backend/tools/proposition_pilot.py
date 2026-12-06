"""Piloto offline de proposições (ferramenta de `scripts/evolucao.py`; não faz parte do app). Recebe passagens e vetores já produzidos para a mesma revisão."""
from __future__ import annotations

import math
from typing import Any


def _vector(raw: list[float]) -> list[float]:
    length = math.sqrt(sum(value * value for value in raw))
    if not length or not math.isfinite(length):
        raise ValueError("Vetor inválido.")
    return [value / length for value in raw]


def rank(capture: dict[str, Any]) -> dict[str, Any]:
    revision = capture["corpusRevision"]
    embedding = capture["embedding"]
    if not revision or not embedding.get("model") or not embedding.get("dimensions"):
        raise ValueError("Identifique a revisão do corpus e a configuração do embedding.")
    source = {row["id"]: row["text"] for row in capture["paragraphs"]}
    entries, excluded = [], {}
    for item in capture["propositions"]:
        refs = item["evidence"]
        if item.get("verification") != "integral" or item.get("nature") != "extracao":
            excluded[item["id"]] = "apoio_ou_natureza"
        elif item["corpusRevision"] != revision or not refs or any(
            not ref["text"] or ref["text"] not in source.get(ref["paragraph"], "") for ref in refs
        ):
            excluded[item["id"]] = "excerto_ou_revisao"
        elif not all(str(item.get(key) or "").strip() for key in ("term", "sense", "text", "extractor", "batch")):
            excluded[item["id"]] = "proveniencia_incompleta"
        elif len(item["embedding"]) != embedding["dimensions"]:
            excluded[item["id"]] = "dimensoes_do_vetor"
        else:
            try:
                entries.append((item, _vector(item["embedding"])))
            except ValueError:
                excluded[item["id"]] = "vetor_invalido"
    reports = []
    for query in capture["queries"]:
        q = _vector(query["embedding"])
        if len(q) != embedding["dimensions"]:
            raise ValueError("A consulta e o índice exigem o mesmo modelo e dimensão.")
        allowed = set(query["sources"])
        candidates = [
            (sum(x * y for x, y in zip(q, v)), item)
            for item, v in entries if item["sense"] == query["sense"] and item["term"] == query["term"]
            and all(ref["paragraph"].partition(":")[0] in allowed for ref in item["evidence"])
        ]
        candidates.sort(key=lambda row: (-row[0], row[1]["id"]))
        limit = query["limit"]
        baseline = [pid for pid in query["baseline"] if pid.partition(":")[0] in allowed]
        boosted = list(dict.fromkeys(ref["paragraph"] for _, row in candidates for ref in row["evidence"]))
        rankings: dict[str, float] = {}
        for rows in (baseline, boosted):
            for position, pid in enumerate(dict.fromkeys(rows), 1):
                rankings[pid] = rankings.get(pid, 0) + 1 / (60 + position)
        combined = sorted(rankings, key=lambda pid: -rankings[pid])[:limit]
        expected = {idea: set(refs) for idea, refs in query["ideas"].items()}
        base_ideas = {idea for idea, refs in expected.items() if refs.intersection(baseline[:limit])}
        combined_ideas = {idea for idea, refs in expected.items() if refs.intersection(combined)}
        reports.append({"query": query["id"], "baseline": baseline[:limit], "withPropositions": combined,
                        "baselineIdeas": len(base_ideas), "newIdeas": sorted(combined_ideas - base_ideas),
                        "lostIdeas": sorted(base_ideas - combined_ideas),
                        "matchedPropositions": [item["id"] for _, item in candidates[:limit]]})
    extra = sum(len(row["newIdeas"]) for row in reports)
    cost = capture.get("initialCostUsd")
    return {"corpusRevision": revision, "embedding": embedding, "eligible": len(entries), "excluded": excluded,
            "queries": reports, "initialCostUsd": cost,
            "costPerAdditionalIdeaUsd": cost / extra if cost is not None and extra else None}

"""Expansão da consulta: conceitos achados na consulta -> formas do tesauro por camada, com peso."""
from __future__ import annotations

import re
from typing import Any

from . import config as cfg
from .text import is_stopword, normalize_for_match
from .thesaurus import Thesaurus

_QUOTED = re.compile(r'"([^"]+)"')


def find_concepts(query: str, th: Thesaurus) -> tuple[list[str], list[str]]:
    """(conceitos, palavras soltas). Casamento guloso do mais longo para o mais curto."""
    concepts: list[str] = []
    quoted = [normalize_for_match(q) for q in _QUOTED.findall(query)]
    rest = normalize_for_match(_QUOTED.sub(" ", query))
    whole = normalize_for_match(query)
    if not quoted and whole in th:
        return [whole], []
    words = rest.split()
    free: list[str] = []
    i = 0
    while i < len(words):
        for n in range(min(th.max_words, len(words) - i), 0, -1):
            cand = " ".join(words[i:i + n])
            if cand in th or (n == 1 and th.resolve(cand)):
                concepts.append(th.resolve(cand) or cand)
                i += n
                break
        else:
            if not is_stopword(words[i]) and len(words[i]) > 2:
                free.append(words[i])
            i += 1
    if not concepts and len(free) == 1:
        concepts, free = [free[0]], []
    for q in quoted:
        if q and q not in concepts:
            concepts.append(q)
    seen: list[str] = []
    for c in concepts:
        if c not in seen:
            seen.append(c)
    return seen[:cfg.MAX_CONCEPTS], free


def classify(query: str, n_concepts: int) -> str:
    """phrase | question | relation | term."""
    q = query.strip()
    quoted = _QUOTED.findall(q)
    if quoted and not normalize_for_match(_QUOTED.sub(" ", q)):
        return "phrase"
    words = normalize_for_match(q).split()
    if q.endswith("?") or (words and words[0] in cfg.QUESTION_WORDS) or len(words) > 6:
        return "question"
    return "relation" if n_concepts >= 2 else "term"


def expand_concept(term: str, th: Thesaurus, related: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Camadas do conceito: cada forma com docs, peso e se está ligada por padrão."""
    entry = th.get(term)
    display = entry["term"] if entry else term
    layers: list[dict[str, Any]] = []
    for kind, (weight, default_on) in cfg.LAYERS.items():
        if kind == "exact":
            forms = [{"form": term, "docs": entry["docs"] if entry else 0}]
        elif kind == "related":
            forms = [{"form": r["term"], "docs": r["docs"]} for r in (related or [])]
        else:
            forms = [
                {"form": f["form"], "docs": f["docs"]}
                for f in (entry["forms"] if entry else [])
                if f["kind"] == kind and not any(c.isdigit() for c in f["form"])
            ]
        forms = forms[:cfg.MAX_FORMS_PER_LAYER]
        for f in forms:
            f["on"] = bool(default_on and f["docs"] > 0)
        if forms:
            layers.append({"kind": kind, "weight": weight, "default": default_on, "forms": forms})
    return {"term": display, "head": term, "known": entry is not None, "layers": layers}


def expand_query(query: str, th: Thesaurus) -> dict[str, Any]:
    concepts, free = find_concepts(query, th)
    return {
        "query": query,
        "type": classify(query, len(concepts)),
        "concepts": [expand_concept(c, th) for c in concepts],
        "freeWords": free,
    }


def active_forms(expansion: dict[str, Any]) -> list[tuple[str, float]]:
    """(forma, peso) das formas ligadas, sem repetição (vale o maior peso)."""
    best: dict[str, float] = {}
    for c in expansion["concepts"]:
        for layer in c["layers"]:
            for f in layer["forms"]:
                if f["on"]:
                    best[f["form"]] = max(best.get(f["form"], 0.0), layer["weight"])
    return sorted(best.items(), key=lambda x: -x[1])

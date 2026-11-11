"""Mapa de relações: termos-cabeça que coocorrem com um conceito acima do esperado (lift)."""
from __future__ import annotations

import math
from collections import Counter
from typing import Any, Callable

from . import config as cfg
from .text import normalize_for_match
from .thesaurus import Thesaurus


def paragraph_terms(norm_text: str, th: Thesaurus) -> set[str]:
    """Cabeças presentes no parágrafo (n-gramas de 1 a `max_words` palavras, flexões resolvidas)."""
    words = norm_text.split()
    found: set[str] = set()
    top = min(th.max_words, 4)
    for i in range(len(words)):
        for n in range(1, top + 1):
            if i + n > len(words):
                break
            head = th.resolve(" ".join(words[i:i + n]))
            if head:
                found.add(head)
    return found


def relation_map(
    concept_forms: list[str], texts: list[str], th: Thesaurus, total_docs: int, total_matches: int | None = None,
    scoped_counts: Callable[[list[str]], dict[str, int]] | None = None,
    on_progress: Callable[[float], None] | None = None,
) -> dict[str, Any]:
    """`scoped_counts`: parágrafos por termo dentro do recorte (obras escolhidas); sem ele, usa as contagens
    do corpus inteiro guardadas no tesauro (e `total_docs` deve ser o do corpus inteiro). `on_progress`: fração
    dos parágrafos já varridos (0–1), avisada a cada ~2%."""
    forms = {normalize_for_match(f) for f in concept_forms}
    concept_words = {w for f in forms for w in f.split()}
    own_heads = {th.resolve(f) for f in forms} - {None}
    co: Counter[str] = Counter()
    every = max(1, len(texts) // 50)
    for i, raw in enumerate(texts, 1):
        for head in paragraph_terms(normalize_for_match(raw), th):
            co[head] += 1
        if on_progress and i % every == 0:
            on_progress(i / len(texts))
    n = len(texts)
    candidates = [h for h, t in co.items() if t >= cfg.REL_MIN_CO]
    docs_in = scoped_counts(candidates) if scoped_counts and candidates else {}
    rows = []
    for head, together in co.items():
        entry = th.terms[head]
        words = head.split()
        if (
            head in forms or head in own_heads
            or len(head) < cfg.REL_MIN_CHARS
            or all(w in concept_words for w in words)
            or not th.is_field_term(head)
            or head in cfg.REL_EXCLUDE or any(w in cfg.REL_EXCLUDE for w in words if len(words) == 1)
        ):
            continue
        docs = docs_in.get(head, 0) if scoped_counts else entry["docs"]
        if together < cfg.REL_MIN_CO or docs < cfg.REL_MIN_DOCS or not n:
            continue
        lift = (together / n) / (docs / total_docs)
        if lift < cfg.REL_MIN_LIFT:
            continue
        rows.append({
            "term": head, "display": entry["term"], "together": together, "docs": docs,
            "lift": round(lift, 2), "score": round(together * math.log(lift), 2),
        })
    rows.sort(key=lambda r: -r["score"])
    return {
        "paragraphs": n,
        "capped": bool(total_matches and total_matches > n),
        "related": rows,
    }

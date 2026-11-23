"""Roteamento adaptativo e Mini-Funil ao vivo do Modo BOT Aberto (Fase 2).

Três caminhos automáticos por turno:
- `followup`: acompanhamento na mesma conversa (resumir, tabular, simplificar) → zero busca no corpus.
- `simples`: pergunta direta e curta → glossário/verbete + top 8–12 trechos (rápido e barato).
- `analitica`: pergunta complexa, caso ou cruzamento → Mini-Funil híbrido (Thesaurus + léxica + semântica,
  30–40 trechos deduplicados) — funciona 100% ao vivo para temas inéditos.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Literal

from .. import mainserver as ms
from ..config import DEFAULTS
from ..textutil import norm, plain

log = logging.getLogger("deepresearch.bot.mini_funnel")

BotRoute = Literal["followup", "simples", "analitica"]

_FOLLOWUP_RE = re.compile(
    r"^\s*(?:resum[ae]|simplifi|em\s+tabela|fa[çc]a\s+uma\s+tabela|liste|reformul|continu|aprofunde\s+isso|"
    r"explique\s+melhor|d[eê]\s+um\s+exemplo|compare\s+ess|traduz|reescrev|organize\s+em)",
    re.I,
)
_SIMPLE_Q_RE = re.compile(
    r"^\s*(?:o\s+que\s+[eé]|defina|defini[çc][ãa]o\s+de|qual\s+[eé]\s+o\s+sentido\s+de|qual\s+a\s+diferen[çc]a\s+entre)\b",
    re.I,
)
_STOPWORDS = frozenset({
    "a", "ao", "aos", "as", "com", "como", "da", "das", "de", "do", "dos", "e", "em", "entre", "essa", "esse",
    "esta", "este", "foi", "ha", "isso", "isto", "mais", "mas", "na", "nas", "no", "nos", "o", "os", "ou",
    "para", "pela", "pelo", "por", "qual", "quais", "que", "se", "sem", "ser", "sobre", "sao", "tem", "um", "uma",
    "quais", "quando", "onde", "porque", "diferenca", "relacao", "conceito", "conceitos", "pesquisa", "corpus",
    "conscienciologia", "exemplos", "exemplo", "sentido", "definicao", "defina", "explique", "analise",
})


def classify_turn(question: str, *, has_history: bool) -> BotRoute:
    q = question.strip()
    words = q.split()
    if has_history and len(words) <= 14 and _FOLLOWUP_RE.search(q):
        return "followup"
    if len(words) <= 10 and _SIMPLE_Q_RE.search(q):
        return "simples"
    if len(words) <= 4 and not _FOLLOWUP_RE.search(q) and not any(ch in q for ch in (";", "\n")):
        return "simples"
    return "analitica"


def _extract_concepts(question: str) -> list[str]:
    """Extrai até 4 conceitos/termos-chave sem bloquear: tenta quoted phrases + termos do Thesaurus/tokens."""
    quoted = [m.strip() for m in re.findall(r'[«"“]([^»"”]{2,80})[»"”]', question) if m.strip()]
    cleaned = re.sub(r'[«"“][^»"”]+[»"”]', " ", question)
    tokens = [w for w in re.findall(r"[\wÀ-ÖØ-öø-ÿ-]{3,}", cleaned) if norm(w) not in _STOPWORDS]
    out: list[str] = []
    seen: set[str] = set()
    for cand in [*quoted, *tokens]:
        k = norm(cand)
        if k and k not in seen:
            seen.add(k)
            out.append(cand)
        if len(out) >= 4:
            break
    return out


def _dedupe_key(item: dict[str, Any]) -> tuple[str, Any] | str:
    idx = str(item.get("indexId") or item.get("sourceId") or "").lower()
    row = item.get("row")
    if idx and row is not None:
        return (idx, int(row)) if str(row).isdigit() else (idx, str(row))
    return norm(plain(str(item.get("text") or "")))[:140]


def _normalize_row(raw: dict[str, Any], *, via: str) -> dict[str, Any] | None:
    text = plain(str(raw.get("text") or raw.get("excerpt") or "")).strip()
    if not text:
        return None
    md = raw.get("metadata") if isinstance(raw.get("metadata"), dict) else {}
    idx = str(raw.get("indexId") or raw.get("sourceId") or raw.get("index_id") or "").lower()
    row = raw.get("lexicalRow") if raw.get("lexicalRow") is not None else raw.get("row")
    try:
        row_val: Any = int(row) if row is not None and str(row).isdigit() else row
    except (TypeError, ValueError):
        row_val = row
    return {
        "indexId": idx,
        "source": str(raw.get("source") or raw.get("sourceLabel") or idx.upper()),
        "row": row_val,
        "title": str(raw.get("title") or md.get("title") or ""),
        "page": str(raw.get("page") or md.get("pagina") or md.get("page") or ""),
        "text": text,
        "via": via,
        "score": float(raw.get("score") or raw.get("relevance") or 0.0),
    }


def run_mini_funnel(
    question: str,
    sources: list[str] | None = None,
    *,
    has_history: bool = False,
) -> dict[str, Any]:
    """Executa o roteamento adaptativo e recupera trechos ao vivo do MainServer."""
    route = classify_turn(question, has_history=has_history)
    concepts = _extract_concepts(question)
    if route == "followup":
        return {"route": route, "concepts": concepts, "glossary": [], "excerpts": []}

    works = list(sources) if sources else list(DEFAULTS["sources"])
    lex_limit = 8 if route == "simples" else 18
    sem_limit = 8 if route == "simples" else 24
    max_total = 14 if route == "simples" else 36

    glossary_notes: list[str] = []
    collected: list[dict[str, Any]] = []

    def fetch_glossary(term: str) -> str:
        try:
            ctx = ms.term_context(term)
            if isinstance(ctx, dict):
                txt = plain(str(ctx.get("definition") or ctx.get("text") or ctx.get("context") or "")).strip()
                return f"**{term} (glossário):** {txt[:500]}" if txt else ""
        except Exception:  # noqa: BLE001
            return ""
        return ""

    def fetch_lexical(term: str) -> list[dict[str, Any]]:
        try:
            res = ms.occurrences_multi(term, works, lex_limit, "bm25")
            rows = res.get("results") or []
            out = []
            for r in rows:
                normed = _normalize_row(r, via="lexica")
                if normed:
                    out.append(normed)
            return out
        except Exception:  # noqa: BLE001
            log.debug("Mini-Funil léxica indisponível para %r", term, exc_info=True)
            return []

    def fetch_semantic() -> list[dict[str, Any]]:
        try:
            sem = ms.semantic_overview(
                question.strip()[:400],
                sem_limit,
                float(DEFAULTS["semanticMinScore"]),
                use_rag=False,
                source_ids=works,
                exclude_lexical=False,
            )
            out = []
            for g in sem.get("groups") or []:
                g_idx = str(g.get("indexId") or g.get("sourceId") or "")
                g_src = str(g.get("label") or g.get("source") or g_idx)
                for m in g.get("matches") or g.get("results") or []:
                    row = {**m, "indexId": m.get("indexId") or g_idx, "source": m.get("source") or g_src}
                    normed = _normalize_row(row, via="semantica")
                    if normed:
                        out.append(normed)
            return out
        except Exception:  # noqa: BLE001
            log.debug("Mini-Funil semântica indisponível", exc_info=True)
            return []

    search_terms = concepts[: (2 if route == "simples" else 3)] or [question.strip()[:80]]
    with ms.ContextPool(max_workers=min(8, 2 + len(search_terms) * 2), thread_name_prefix="bot-mf") as pool:
        gl_futs = [pool.submit(fetch_glossary, t) for t in search_terms[:2]]
        lex_futs = [pool.submit(fetch_lexical, t) for t in search_terms]
        sem_fut = pool.submit(fetch_semantic)

        for gf in gl_futs:
            note = gf.result()
            if note:
                glossary_notes.append(note)
        lex_rows = [r for lf in lex_futs for r in lf.result()]
        sem_rows = sem_fut.result()

    # Intercala léxica e semântica deduplicando por (indexId, row) ou prefixo de texto
    seen: set[Any] = set()
    for bucket in (lex_rows, sem_rows):
        for item in bucket:
            key = _dedupe_key(item)
            if key in seen:
                continue
            seen.add(key)
            collected.append(item)
            if len(collected) >= max_total:
                break
        if len(collected) >= max_total:
            break

    return {
        "route": route,
        "concepts": concepts,
        "glossary": glossary_notes,
        "excerpts": collected,
    }

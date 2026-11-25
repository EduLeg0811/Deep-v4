"""Roteamento adaptativo e Mini-Funil v2 (IA-first + Mapa de Continuidade) do Modo BOT Aberto.

Fluxo por turno:
1. Classificação de acompanhamento (`followup`) via Decisions API quando há histórico (fallback determinístico offline).
2. Leitura semântica da consulta via `interpret.read()` + `interpret.plan()` (Responses API + Thesaurus):
   preserva locuções compostas («Técnica das 3 Cadeiras»), termos técnicos («Tenepes») e `termos_foco`.
3. Busca híbrida estritamente dentro das `sources` selecionadas (nunca amplia o escopo automaticamente).
4. Expansão de continuidade de parágrafos via `clusters.enrich_items()` + `clusters.consolidate_entries()`
   usando o Mapa de Continuidade do Corpus (`data/paragraph_links.json`).
5. Filtro semântico de relevância via Decisions API (`bot.relevancia`) para montar uma Mini Base Canônica limpa.
6. Sinalização explícita de baixa cobertura (`lowCoverage`) quando o escopo selecionado traz poucos trechos.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Literal

from .. import clusters, glossary, interpret, mainserver as ms
from ..config import DEFAULTS
from ..encyclopedia import EC, EC_AUTHORS, EC_WV, in_division
from ..rerank import CONTRIB_LEVELS
from ..textutil import norm, plain

log = logging.getLogger("deepresearch.bot.mini_funnel")

BotRoute = Literal["followup", "simples", "analitica"]

MIN_RELEVANCE = 0.35
LOW_COVERAGE_THRESHOLD = 3
MAX_ANCHOR_CHAPTERS = 2
MAX_ANCHOR_EXTRA_PARAS = 10
BOT_CLUSTER_CFG: dict[str, Any] = {
    "maxPrevSteps": 2,
    "maxNextSteps": 2,
    "maxMergedChars": 2200,
    "consolidateOverlaps": True,
}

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
    "quando", "onde", "porque", "diferenca", "relacao", "conceito", "conceitos", "pesquisa", "corpus",
    "conscienciologia", "exemplos", "exemplo", "sentido", "definicao", "defina", "explique", "analise",
    "aponta", "apontam", "segundo", "quais", "criterios", "tecnica", "tecnicas",
})

_ROUTE_INPUT = (
    "Roteamento de turno em um chat sobre Conscienciologia. "
    "Classifique se a mensagem atual é apenas um acompanhamento sobre o que já foi respondido no histórico "
    "(ex.: resumir, formatar em tabela, simplificar, continuar, aprofundar o que acabou de ser dito sem introduzir "
    "tema novo) ou uma nova consulta ao corpus."
)


def _classify_turn_fallback(question: str, *, has_history: bool) -> BotRoute:
    q = question.strip()
    words = q.split()
    if has_history and len(words) <= 14 and _FOLLOWUP_RE.search(q):
        return "followup"
    if len(words) <= 10 and _SIMPLE_Q_RE.search(q):
        return "simples"
    if len(words) <= 4 and not _FOLLOWUP_RE.search(q) and not any(ch in q for ch in (";", "\n")):
        return "simples"
    return "analitica"


@ms.decision_stage("bot.roteamento")
def classify_turn(question: str, *, has_history: bool, use_ai: bool = True) -> BotRoute:
    """Classifica o turno via Decisions API (com fallback determinístico se offline/indisponível)."""
    q = question.strip()
    if not q:
        return "simples"
    if not use_ai:
        return _classify_turn_fallback(q, has_history=has_history)

    choices = (
        [{"value": "followup"}, {"value": "simples"}, {"value": "analitica"}]
        if has_history
        else [{"value": "simples"}, {"value": "analitica"}]
    )
    guide = (
        "Escolha a rota adequada para esta mensagem do usuário:\n"
        + ("- followup: pedido de acompanhamento sobre a resposta anterior (resumir, tabular, simplificar, reformular, continuar) sem precisar buscar novo tema no corpus.\n" if has_history else "")
        + "- simples: definição curta ou consulta direta sobre um único conceito.\n"
        + "- analitica: pergunta aberta, explicação detalhada de técnica/processo, comparação, critérios ou caso prático.\n"
        + f"Mensagem: «{q[:400]}»"
    )
    try:
        ans = ms.decide(_ROUTE_INPUT, [{"type": "choice", "name": "route", "instructions": guide, "choices": choices}], timeout=5.0)
        first = ans[0] if ans and isinstance(ans[0], dict) else {}
        val = first.get("value")
        if not val and isinstance(first.get("probabilities"), list) and first["probabilities"]:
            best = max(first["probabilities"], key=lambda p: float(p.get("probability") or 0.0))
            val = best.get("value")
        if val in ("followup", "simples", "analitica"):
            if val == "followup" and not has_history:
                return "analitica"
            return val  # type: ignore[return-value]
    except Exception:  # noqa: BLE001
        log.debug("Mini-Funil: roteamento via Decisions indisponível; usando fallback", exc_info=True)
    return _classify_turn_fallback(q, has_history=has_history)


def _extract_concepts_fallback(question: str) -> list[str]:
    """Fallback determinístico (usado apenas se `interpret.read()` estiver indisponível)."""
    quoted = [m.strip() for m in re.findall(r'[«"“]([^»"”]{2,80})[»"”]', question) if m.strip()]
    cleaned = re.sub(r'[«"“][^»"”]+[»"”]', " ", question)
    # Tenta primeiro termos reconhecidos pelo Thesaurus local
    known = interpret.heads(cleaned)
    tokens = [w for w in re.findall(r"[\wÀ-ÖØ-öø-ÿ-]{3,}", cleaned) if norm(w) not in _STOPWORDS]
    out: list[str] = []
    seen: set[str] = set()
    for cand in [*quoted, *known, *tokens]:
        k = norm(cand)
        if k and k not in seen:
            seen.add(k)
            out.append(cand)
        if len(out) >= 4:
            break
    return out


def _read_query_ai(question: str) -> tuple[list[str], list[str], str]:
    """Lê a consulta com `interpret.read()` + `interpret.plan()` (LLM + Thesaurus).
    Retorna `(concepts, focus_terms, kind)` preservando locuções compostas e termos técnicos."""
    try:
        raw = interpret.read(question)
    except Exception:  # noqa: BLE001
        raw = None
    if not isinstance(raw, dict):
        return _extract_concepts_fallback(question), [], ""

    kind = str(raw.get("tipo") or "")
    checked = interpret.plan(raw, question)
    if checked and checked.get("conceitos"):
        concepts = [str(c).strip() for c in checked["conceitos"] if str(c).strip()]
        focus = [str(t).strip() for t in (checked.get("termos_foco") or []) if str(t).strip()]
        return concepts[:4], focus[:6], kind

    # `plan()` devolve None quando há um único conceito igual ao digitado — aproveita os alvos direto de `raw`
    raw_targets: list[str] = []
    for item in raw.get("conceitos") or []:
        if isinstance(item, dict) and item.get("papel") == "alvo":
            termo = str(item.get("termo") or "").strip()
            if termo:
                raw_targets.append(termo)
    focus = [str(t).strip() for t in (raw.get("termos_foco") or []) if str(t).strip()]
    if raw_targets:
        return list(dict.fromkeys(raw_targets))[:4], focus[:6], kind
    return _extract_concepts_fallback(question), focus[:6], kind


def _dedupe_key(item: dict[str, Any]) -> tuple[str, Any] | str:
    idx = str(item.get("indexId") or item.get("sourceId") or "").lower()
    row = item.get("row")
    if idx and row is not None:
        return (idx, int(row)) if str(row).isdigit() else (idx, str(row))
    return norm(plain(str(item.get("text") or "")))[:140]


def fuse_candidates(
    rankings: dict[str, list[dict[str, Any]]], limit: int, *, reciprocal: bool = False,
) -> list[dict[str, Any]]:
    """O piloto mantém todas as origens e suas posições, inclusive para trechos repetidos."""
    merged: dict[Any, dict[str, Any]] = {}
    for origin, items in rankings.items():
        for rank, item in enumerate(items, 1):
            key = _dedupe_key(item)
            entry = merged.setdefault(key, {"best": item, "ranks": {}})
            entry["ranks"].setdefault(origin, rank)
            if reciprocal and len(item["text"]) > len(entry["best"]["text"]):
                entry["best"] = item
    entries = list(merged.values())
    if reciprocal:
        entries.sort(key=lambda row: -sum(1 / (60 + rank) for rank in row["ranks"].values()))
    return [{**row["best"], "retrievalRanks": row["ranks"]} for row in entries[:limit]]


def _normalize_row(raw: dict[str, Any], *, via: str, ec_div: str | None = None) -> dict[str, Any] | None:
    text = plain(str(raw.get("text") or raw.get("excerpt") or "")).strip()
    if not text:
        return None
    md = raw.get("metadata") if isinstance(raw.get("metadata"), dict) else {}
    idx = str(raw.get("indexId") or raw.get("sourceId") or raw.get("index_id") or "").lower()
    if idx == EC and ec_div in (EC_WV, EC_AUTHORS):
        if (md.get("author") or raw.get("author")) and not in_division(raw, ec_div):
            return None
        idx = ec_div
    row = raw.get("lexicalRow", raw.get("lexical_row"))
    if row is None:
        row = raw.get("row")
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


def _expand_anchor_chapters(
    candidates: list[dict[str, Any]],
    concepts: list[str],
    seen: set[Any],
) -> tuple[list[dict[str, Any]], int]:
    """Delega para `clusters.expand_anchor_chapters` (compartilhado com o Deep Research),
    trazendo os parágrafos restantes de capítulos/verbetes-âncora estritamente dentro das obras selecionadas."""
    if not candidates:
        return candidates, 0
    by_source: dict[str, list[dict[str, Any]]] = {}
    for it in candidates:
        idx = str(it.get("indexId") or "").lower()
        if idx in clusters.SOURCE_SET:
            by_source.setdefault(idx, []).append(it)

    added: list[dict[str, Any]] = []
    anchors_done = 0
    for idx, group in by_source.items():
        if anchors_done >= MAX_ANCHOR_CHAPTERS:
            break
        extras = clusters.expand_anchor_chapters(
            idx,
            group,
            concepts,
            max_chapters=MAX_ANCHOR_CHAPTERS - anchors_done,
            max_extra=MAX_ANCHOR_EXTRA_PARAS,
            require_title_match=False,
        )
        if not extras:
            continue
        anchors_done += 1
        src_label = str(group[0].get("source") or idx.upper())
        for ex in extras:
            key = (idx, ex["row"])
            if key in seen:
                continue
            seen.add(key)
            added.append({**ex, "indexId": idx, "source": src_label, "score": 0.0})

    if not added:
        return candidates, 0
    return [*candidates, *added], len(added)


def _expand_continuity(items: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Expande continuidade de parágrafos via Mapa de Continuidade (`clusters.py`) e consolida sobreposições."""
    if not items:
        return [], 0
    by_source: dict[str, list[dict[str, Any]]] = {}
    for it in items:
        idx = str(it.get("indexId") or "").lower()
        if idx in clusters.SOURCE_SET:
            by_source.setdefault(idx, []).append(it)

    st_cfg = {"clusters": BOT_CLUSTER_CFG}
    for src_id, group in by_source.items():
        try:
            clusters.enrich_items(src_id, group, st=st_cfg)
        except Exception:  # noqa: BLE001
            log.debug("Mini-Funil: expansão de continuidade indisponível para %s", src_id, exc_info=True)

    entries = [
        {"indexId": str(it.get("indexId") or "").lower(), "source": it.get("source") or "", "item": it}
        for it in items
    ]
    consolidated = clusters.consolidate_entries(entries, st=st_cfg)
    result = [e["item"] for e in consolidated]
    expanded_count = sum(1 for it in result if isinstance(it.get("contextRows"), list) and len(it["contextRows"]) > 1)
    return result, expanded_count


@ms.decision_stage("bot.relevancia")
def _filter_by_relevance(question: str, items: list[dict[str, Any]], *, max_final: int) -> list[dict[str, Any]]:
    """Avalia relevância dos candidatos via Decisions API em lote único e filtra ruído."""
    if not items:
        return []
    inp = (
        "Curadoria de trechos do corpus da Conscienciologia para responder a uma pergunta do usuário.\n"
        f"PERGUNTA: {question.strip()[:500]}"
    )
    q_tpl = (
        "Quanto este trecho do corpus responde, explica ou fundamenta diretamente a pergunta do usuário "
        "(e não apenas menciona uma palavra solta em outro contexto)?"
    )
    questions: list[dict[str, Any]] = []
    for i, it in enumerate(items):
        body = plain(clusters.item_text(it)).strip()[:900]
        questions.append({
            "type": "score",
            "name": f"r{i}",
            "levels": CONTRIB_LEVELS,
            "instructions": f"{q_tpl}\nTrecho: «{body}»",
        })

    try:
        answers = ms.decide(inp, questions, timeout=ms.DECISIONS_FAST)
    except Exception:  # noqa: BLE001
        log.debug("Mini-Funil: filtro de relevância via Decisions indisponível; mantendo ordem híbrida", exc_info=True)
        return items[:max_final]

    by_name = {a.get("name"): a for a in (answers or []) if isinstance(a, dict)}
    top = max(1, len(CONTRIB_LEVELS) - 1)
    rated: list[tuple[float, int, dict[str, Any]]] = []
    any_scored = False
    for i, it in enumerate(items):
        ans = by_name.get(f"r{i}") or {}
        score = ans.get("score")
        if isinstance(score, (int, float)):
            any_scored = True
            rel = round(float(score) / top, 3)
            it["relevance"] = rel
            if rel >= MIN_RELEVANCE:
                rated.append((rel, i, it))
        else:
            # Se um item isolado não recebeu nota, só entra se não houver notas válidas no lote
            rated.append((-1.0, i, it))

    if not any_scored:
        return items[:max_final]

    approved = [x for x in rated if x[0] >= MIN_RELEVANCE]
    approved.sort(key=lambda x: (-x[0], x[1]))
    return [x[2] for x in approved[:max_final]]


def run_mini_funnel(
    question: str,
    sources: list[str] | None = None,
    *,
    has_history: bool = False,
    retrieval: str = "atual",
    acepcao: str | None = None,
    audit: dict[str, Any] | None = None,
    candidate_budget: int | None = None,
    result_limit: int | None = None,
) -> dict[str, Any]:
    """Executa o Mini-Funil v2 ao vivo respeitando estritamente as `sources` selecionadas."""
    works = list(sources) if sources else list(DEFAULTS["sources"])
    works = list(dict.fromkeys(s.strip().lower() for s in works if s.strip() and s != "__none__"))
    allowed = set(works)
    route = classify_turn(question, has_history=has_history)
    if route == "followup":
        return {
            "route": route,
            "concepts": [],
            "focusTerms": [],
            "glossary": [],
            "excerpts": [],
            "lowCoverage": False,
            "sourcesUsed": works,
            "candidatesBeforeFilter": 0,
            "continuityExpanded": 0,
        }

    concepts, focus_terms, kind = _read_query_ai(question)
    if kind == "conceito" and len(concepts) == 1 and len(question.split()) <= 10:
        route = "simples"

    lex_limit = 8 if route == "simples" else 18
    sem_limit = 10 if route == "simples" else 24
    max_candidates = candidate_budget if candidate_budget is not None else (18 if route == "simples" else 36)
    max_final = result_limit if result_limit is not None else (12 if route == "simples" else 24)
    if min(max_candidates, max_final) < 1 or max_final > max_candidates:
        raise ValueError("Orçamento de recuperação inválido.")

    ec_div = (
        EC_WV if EC_WV in allowed and EC not in allowed and EC_AUTHORS not in allowed
        else EC_AUTHORS if EC_AUTHORS in allowed and EC not in allowed and EC_WV not in allowed
        else None
    )
    glossary_notes: list[str] = []

    def fetch_glossary(term: str) -> str:
        try:
            ctx = ms.term_context(term)
            if isinstance(ctx, dict):
                if any(k in ctx for k in ("matched_term", "has_cons_meaning", "definitions")):
                    ctx = glossary.admit(ctx, "canonical")
                    if not glossary.usable(ctx):
                        return ""
                    matched = str(ctx.get("matched_term") or "").strip()
                    if matched and norm(matched) != norm(term) and ctx.get("match_kind") != "alias":
                        return ""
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
                normed = _normalize_row(r, via="lexica", ec_div=ec_div)
                if normed:
                    out.append(normed)
            return out
        except Exception:  # noqa: BLE001
            log.debug("Mini-Funil léxica indisponível para %r", term, exc_info=True)
            return []

    def fetch_semantic(query: str) -> list[dict[str, Any]]:
        try:
            sem_kw: dict[str, Any] = {"use_rag": False, "source_ids": works, "exclude_lexical": False}
            sem = ms.semantic_overview(
                query.strip()[:400],
                sem_limit,
                0.0,
                **sem_kw,
                ignore_base_calibration=False,
            )
            out = []
            for g in sem.get("groups") or []:
                g_idx = str(g.get("indexId") or g.get("sourceId") or "")
                g_src = str(g.get("label") or g.get("source") or g_idx)
                for m in g.get("matches") or g.get("results") or []:
                    row = {**m, "indexId": m.get("indexId") or g_idx, "source": m.get("source") or g_src}
                    normed = _normalize_row(row, via="semantica", ec_div=ec_div)
                    if normed:
                        out.append(normed)
            return out
        except TypeError:
            # Compatibilidade com mocks de teste que não declaram ignore_base_calibration
            try:
                sem = ms.semantic_overview(
                    query.strip()[:400], sem_limit, float(DEFAULTS["semanticMinScore"]),
                    use_rag=False, source_ids=works, exclude_lexical=False,
                )
                out = []
                for g in sem.get("groups") or []:
                    g_idx = str(g.get("indexId") or g.get("sourceId") or "")
                    g_src = str(g.get("label") or g.get("source") or g_idx)
                    for m in g.get("matches") or g.get("results") or []:
                        row = {**m, "indexId": m.get("indexId") or g_idx, "source": m.get("source") or g_src}
                        normed = _normalize_row(row, via="semantica", ec_div=ec_div)
                        if normed:
                            out.append(normed)
                return out
            except Exception:  # noqa: BLE001
                return []
        except Exception:  # noqa: BLE001
            log.debug("Mini-Funil semântica indisponível", exc_info=True)
            return []

    if not works:
        return {"route": route, "concepts": concepts, "focusTerms": focus_terms, "glossary": [],
                "excerpts": [], "lowCoverage": True, "sourcesUsed": [], "candidatesBeforeFilter": 0,
                "continuityExpanded": 0}
    search_terms = concepts[: (2 if route == "simples" else 3)] or [question.strip()[:80]]
    aspect_query = " ".join([*concepts[:2], acepcao or "", *focus_terms[:3]]).strip() if focus_terms else ""
    with ms.ContextPool(max_workers=min(8, 2 + len(search_terms) * 2), thread_name_prefix="bot-mf") as pool:
        gl_futs = [pool.submit(fetch_glossary, t) for t in search_terms[:2]]
        lex_futs = [pool.submit(fetch_lexical, t) for t in search_terms] if retrieval != "semantica" else []
        sem_fut = pool.submit(fetch_semantic, question) if retrieval != "lexica" else None
        aspect_fut = pool.submit(fetch_semantic, aspect_query) if retrieval == "aspecto" and aspect_query else None

        for gf in gl_futs:
            note = gf.result()
            if note:
                glossary_notes.append(note)
        rankings = {f"lexica:{term}": future.result() for term, future in zip(search_terms, lex_futs)}
        if sem_fut:
            rankings["semantica"] = sem_fut.result()
        if aspect_fut:
            rankings[f"aspecto:{aspect_query}"] = aspect_fut.result()
    rankings = {origin: [item for item in items if item["indexId"] in allowed] for origin, items in rankings.items()}
    candidates = fuse_candidates(rankings, max_candidates, reciprocal=retrieval in ("fusao", "aspecto"))
    seen = {_dedupe_key(item) for item in candidates}
    if audit is not None:
        audit.update(retrieval=rankings, fusion=list(candidates), candidateLimit=max_candidates, finalLimit=max_final)

    # Expansão de capítulo/verbete-âncora (mesma obra do escopo selecionado, ex.: DAC · Inacabamentologia inteiro)
    candidates, anchor_added = _expand_anchor_chapters(candidates, concepts, seen)

    # Expansão de continuidade (Mapa de Continuidade do Corpus) + consolidação de sobreposições
    expanded, continuity_count = _expand_continuity(candidates)
    expanded = [item for item in expanded if item["indexId"] in allowed]
    if candidate_budget is not None:
        expanded = expanded[:candidate_budget]

    # Filtro semântico de relevância via Decisions API (Mini Base Canônica)
    final_excerpts = _filter_by_relevance(question, expanded, max_final=max_final)
    if audit is not None:
        audit.update(screened=final_excerpts)
    low_coverage = len(final_excerpts) < LOW_COVERAGE_THRESHOLD

    return {
        "route": route,
        "concepts": concepts,
        "focusTerms": focus_terms,
        "glossary": glossary_notes,
        "excerpts": final_excerpts,
        "lowCoverage": low_coverage,
        "sourcesUsed": works,
        "candidatesBeforeFilter": len(expanded),
        "continuityExpanded": continuity_count + (1 if anchor_added else 0),
        "anchorParagraphsAdded": anchor_added,
    }

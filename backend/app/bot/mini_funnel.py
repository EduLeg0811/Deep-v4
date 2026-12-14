"""Roteamento adaptativo e Mini-Funil v2 (IA-first + Mapa de Continuidade) do Modo BOT Aberto.

Fluxo por turno:
1. Classificação de acompanhamento (`followup`) via Decisions API quando há histórico (fallback determinístico offline).
2. Leitura semântica da consulta via `interpret.read()` + `interpret.plan()` (Responses API + Thesaurus):
   preserva locuções compostas («Técnica das 3 Cadeiras»), termos técnicos («Tenepes») e `termos_foco`. A frase
   curta de várias palavras passa antes pela coesão no corpus (`compound.classify`), como na Porteira: a locução fica
   um conceito só, e a busca léxica lê as formas dela (`compound.unit_forms`), sem as palavras soltas (regra 27).
3. Busca híbrida estritamente dentro das `sources` selecionadas (nunca amplia o escopo automaticamente).
4. Expansão de continuidade de parágrafos via `clusters.enrich_items()` + `clusters.consolidate_entries()`
   usando o Mapa de Continuidade do Corpus (`data/paragraph_links.json`).
5. Filtro semântico de relevância via Decisions API (`bot.relevancia`) para montar a base da conversa (não é a base canônica de uma pesquisa: ADR 0006).
6. Sinalização explícita de baixa cobertura (`lowCoverage`) quando o escopo selecionado traz poucos trechos.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Literal

from .. import clusters, compound, glossary, interpret, corpus_gate, mainserver as ms
from ..encyclopedia import EC, EC_AUTHORS, EC_WV, in_division
from ..rerank import CONTRIB_LEVELS
from ..textutil import norm, plain

log = logging.getLogger("deepresearch.bot.mini_funnel")

BotRoute = Literal["followup", "simples", "analitica"]

MIN_RELEVANCE = 0.30
LOW_COVERAGE_THRESHOLD = 3
MAX_ANCHOR_CHAPTERS = 2
MAX_ANCHOR_EXTRA_PARAS = 10
MAX_EC_ANCHOR_VERBETES = 2
MAX_UNIT_FORMS = 3  # flexões de uma locução buscadas além da forma digitada (regra 27)
BOT_DEFAULT_SOURCES: tuple[str, ...] = (
    "ec_wv", "lo", "dac", "proj", "700exp", "200teat", "hsp", "hsr", "tnp", "proexis", "dupla", "temas", "ccg",
)
BOT_CLUSTER_CFG: dict[str, Any] = {
    "maxPrevSteps": 2,
    "maxNextSteps": 2,
    "maxMergedChars": 2200,
    "consolidateOverlaps": True,
}

_FOLLOWUP_RE = re.compile(
    r"^\s*(?:resum[ae]|simplifi|em\s+tabela|fa[çc]a\s+uma\s+tabela|reformul|traduz|reescrev|organize\s+em)",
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


_ANALYTICAL_CUE_RE = re.compile(r"\b(?:aprofund|exempl|compar|diferen|crit[ée]rio|t[ée]cnica|como\s+aplicar|passo\s+a\s+passo)", re.I)
# «como + verbo no infinitivo» (como recuperar, como fazer, como desenvolver) pede meios e etapas
_HOW_TO_RE = re.compile(r"^\s*como\s+(?:posso\s+|devo\s+|se\s+)?\w+(?:ar|er|ir|or)\b", re.I)


def _classify_turn_fallback(question: str, *, has_history: bool) -> BotRoute:
    q = question.strip()
    words = q.split()
    if has_history and len(words) <= 14 and _FOLLOWUP_RE.search(q):
        return "followup"
    if _ANALYTICAL_CUE_RE.search(q) or _HOW_TO_RE.search(q):
        return "analitica"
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
    if _HOW_TO_RE.search(q) and not (has_history and _FOLLOWUP_RE.search(q)):
        return "analitica"

    choices = (
        [{"value": "followup"}, {"value": "simples"}, {"value": "analitica"}]
        if has_history
        else [{"value": "simples"}, {"value": "analitica"}]
    )
    guide = (
        "Escolha a rota adequada para esta mensagem do usuário:\n"
        + ("- followup: pedido de acompanhamento sobre a resposta anterior (resumir, tabular, simplificar, reformular, continuar) sem precisar buscar novo tema no corpus.\n" if has_history else "")
        + "- simples: definição curta ou consulta direta sobre um único conceito.\n"
        + "- analitica: pergunta aberta, «como» fazer ou alcançar algo, explicação de técnica/processo, comparação, critérios ou caso prático.\n"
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
    except ms.SERVICE_ERRORS:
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


def _locution(question: str, works: list[str]) -> str | None:
    """A frase curta (2 a 5 palavras, sem pergunta) que o corpus usa como unidade, pela mesma coesão da Porteira;
    None quando não é locução ou a contagem falha."""
    phrase = question.strip().rstrip("?!.").strip()
    if "?" in question or not 2 <= len(phrase.split()) <= 5:
        return None
    coh = compound.classify(phrase, works)
    return phrase if coh and coh.get("kind") == "locution" and not coh.get("borderline") else None


def _unit_search(terms: list[str], locutions: list[str]) -> list[str]:
    """Os termos da busca léxica com as flexões de cada locução e sem os pedaços dela (regra 27)."""
    out: list[str] = []
    for term in terms:
        out.append(term)
        if len(term.split()) >= 2:
            out.extend(compound.unit_forms(term)[:MAX_UNIT_FORMS])
    for loc in locutions:
        out = compound.unit_only(loc, out)
    return list({norm(t): t for t in out[::-1]}.values())[::-1]


def _read_query_ai(question: str, locution: str | None = None) -> tuple[list[str], list[str], str]:
    """Lê a consulta com `interpret.read()` + `interpret.plan()` (LLM + Thesaurus).
    Retorna `(concepts, focus_terms, kind)` preservando locuções compostas e termos técnicos. `locution`: a frase que
    o corpus usa como unidade, que fica um conceito só."""
    try:
        raw = interpret.read(question)
    except ms.SERVICE_ERRORS:
        raw = None
    if not isinstance(raw, dict):
        return ([locution] if locution else _extract_concepts_fallback(question)), [], ""

    kind = str(raw.get("tipo") or "")
    focus_raw = [str(t).strip() for t in (raw.get("termos_foco") or []) if str(t).strip()]
    if locution:
        return [locution], focus_raw[:6], kind or "conceito"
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


def _format_verbete_sections(data: dict[str, Any], fallback_text: str = "") -> str:
    """Monta texto estruturado conciso a partir das seções de um verbete completo da Enciclopédia."""
    parts: list[str] = []
    area = plain(str(data.get("area") or "")).strip()
    if area:
        parts.append(f"Especialidade: {area}.")
    fields = (
        ("Definologia", data.get("definologia")),
        ("Frase Enfática", data.get("frase_enfatica")),
        ("Sinonímia", data.get("sinonimia")),
        ("Antonímia", data.get("antonimia")),
        ("Fatologia", data.get("fatologia")),
        ("Parafatologia", data.get("parafatologia")),
        ("Argumentologia", data.get("argumentologia")),
        ("Exemplologia", data.get("exemplologia")),
        ("Questionologia", data.get("questionologia")),
    )
    for label, raw_val in fields:
        txt = plain(str(raw_val or "")).strip()
        if not txt:
            continue
        if txt.lower().startswith(label.lower()):
            parts.append(txt[:550])
        else:
            parts.append(f"{label}. {txt[:550]}")
    if not parts and fallback_text:
        return fallback_text
    merged = "\n\n".join(parts)
    if fallback_text and norm(fallback_text)[:80] not in norm(merged):
        merged = f"{fallback_text}\n\n{merged}"
    return merged[:2200]


def _expand_encyclopedia_verbetes(
    candidates: list[dict[str, Any]],
    concepts: list[str],
    allowed: set[str],
    ec_div: str | None,
) -> tuple[list[dict[str, Any]], int]:
    """Expande verbetes-âncora da Enciclopédia (`ec`/`ec_wv`/`ec_authors`) via `ms.verbete_full`,
    enriquecendo candidatos existentes ou incorporando o verbete exato dentro da divisão permitida."""
    ec_idx = next((idx for idx in (ec_div, EC_WV, EC_AUTHORS, EC) if idx and idx in allowed), None)
    if not ec_idx:
        return candidates, 0

    titles_to_fetch: list[str] = []
    seen_titles: set[str] = set()
    by_ec_title: dict[str, dict[str, Any]] = {}
    for it in candidates:
        idx = str(it.get("indexId") or "").lower()
        title = str(it.get("title") or "").strip()
        if idx in (EC, EC_WV, EC_AUTHORS) and title:
            tn = norm(title)
            by_ec_title.setdefault(tn, it)
            if tn not in seen_titles and clusters.title_matches_concepts(title, concepts):
                seen_titles.add(tn)
                titles_to_fetch.append(title)
    for c in concepts:
        cn = norm(c)
        if cn and cn not in seen_titles:
            seen_titles.add(cn)
            titles_to_fetch.append(c)

    if not titles_to_fetch:
        return candidates, 0

    added: list[dict[str, Any]] = []
    enriched = 0
    for title in titles_to_fetch[:MAX_EC_ANCHOR_VERBETES]:
        try:
            full = corpus_gate.conteudo.verbete_full(title)
        except ms.SERVICE_ERRORS:
            continue
        if not isinstance(full, dict):
            continue
        d = full.get("data") if isinstance(full.get("data"), dict) else full
        if ec_div in (EC_WV, EC_AUTHORS) and d.get("author") and not in_division({"author": d.get("author")}, ec_div):
            continue
        full_title = str(full.get("title") or d.get("title") or title).strip()
        tn = norm(full_title)
        existing = by_ec_title.get(tn)
        rich = _format_verbete_sections(d, fallback_text=str(existing.get("text") or "") if existing else "")
        if not rich:
            continue
        if existing is not None:
            if len(rich) > len(str(existing.get("contextText") or existing.get("text") or "")) + 40:
                existing["contextText"] = rich
                existing["anchorChapter"] = True
                enriched += 1
        else:
            row_val = full.get("row") or d.get("row") or d.get("number")
            added.append({
                "indexId": ec_idx,
                "source": "Enciclopédia da Conscienciologia",
                "row": row_val if row_val is not None else f"verbete:{tn}",
                "title": full_title,
                "page": str(d.get("page") or ""),
                "text": plain(str(d.get("definologia") or rich[:900])).strip(),
                "contextText": rich,
                "via": "verbete_ancora",
                "anchorChapter": True,
                "score": 1.0,
            })
            enriched += 1
    if not added:
        return candidates, enriched
    return [*added, *candidates], enriched


def _balance_sources(approved: list[tuple[float, int, dict[str, Any]]], max_final: int) -> list[dict[str, Any]]:
    """Intercala obras para evitar monopólio de aforismos curtos (ex.: LO) quando há outras fontes relevantes."""
    if len(approved) <= max_final:
        return [x[2] for x in approved]
    by_src: dict[str, list[tuple[float, int, dict[str, Any]]]] = {}
    for entry in approved:
        src = str(entry[2].get("indexId") or entry[2].get("source") or "").lower()
        by_src.setdefault(src, []).append(entry)
    if len(by_src) <= 1:
        return [x[2] for x in approved[:max_final]]

    lo_cap = max(4, max_final // 3)
    has_non_lo = any(s != "lo" for s in by_src)
    picked: list[dict[str, Any]] = []
    picked_ids: set[int] = set()
    src_counts: dict[str, int] = {}

    # 1. Garante ao menos os 2 melhores de cada fonte (respeitando ordem global de relevância)
    for src, group in sorted(by_src.items(), key=lambda kv: -kv[1][0][0]):
        quota = 2 if src != "lo" else min(2, lo_cap)
        for _rel, _idx, item in group[:quota]:
            if len(picked) >= max_final:
                break
            picked.append(item)
            picked_ids.add(id(item))
            src_counts[src] = src_counts.get(src, 0) + 1

    # 2. Completa por relevância global, aplicando teto ao LO enquanto houver outras fontes
    for _rel, _idx, item in approved:
        if len(picked) >= max_final:
            break
        if id(item) in picked_ids:
            continue
        src = str(item.get("indexId") or item.get("source") or "").lower()
        if src == "lo" and has_non_lo and src_counts.get("lo", 0) >= lo_cap:
            continue
        picked.append(item)
        picked_ids.add(id(item))
        src_counts[src] = src_counts.get(src, 0) + 1

    # 3. Se ainda sobrou vaga, preenche com o restante aprovado (incluindo LO)
    if len(picked) < max_final:
        for _rel, _idx, item in approved:
            if len(picked) >= max_final:
                break
            if id(item) not in picked_ids:
                picked.append(item)
                picked_ids.add(id(item))
    return picked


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
        except ms.SERVICE_ERRORS:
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
def _filter_by_relevance(
    question: str,
    items: list[dict[str, Any]],
    *,
    max_final: int,
    glossary_notes: list[str] | None = None,
    min_relevance: float = MIN_RELEVANCE,
) -> list[dict[str, Any]]:
    """Avalia relevância dos candidatos via Decisions API em lote único e filtra ruído."""
    if not items:
        return []
    cut = max(0.05, min(0.95, float(min_relevance)))
    gloss_hint = ""
    if glossary_notes:
        gloss_hint = "\nREFERÊNCIA DO GLOSSÁRIO:\n" + "\n".join(glossary_notes[:2])[:600]
    inp = (
        "Curadoria de trechos do corpus da Conscienciologia para responder a uma pergunta do usuário.\n"
        f"PERGUNTA: {question.strip()[:500]}{gloss_hint}"
    )
    q_tpl = (
        "Quanto este trecho do corpus responde, explica, define, contrasta ou fundamenta diretamente a pergunta do usuário "
        "(e não apenas menciona uma palavra solta em outro contexto)?"
    )
    questions: list[dict[str, Any]] = []
    for i, it in enumerate(items):
        body = plain(clusters.item_text(it)).strip()[:1100]
        questions.append({
            "type": "score",
            "name": f"r{i}",
            "levels": CONTRIB_LEVELS,
            "instructions": f"{q_tpl}\nTrecho: «{body}»",
        })

    try:
        answers = ms.decide(inp, questions, timeout=ms.DECISIONS_FAST)
    except ms.SERVICE_ERRORS:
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
            if rel >= cut:
                rated.append((rel, i, it))
        else:
            # Se um item isolado não recebeu nota, só entra se não houver notas válidas no lote
            rated.append((-1.0, i, it))

    if not any_scored:
        return items[:max_final]

    approved = [x for x in rated if x[0] >= cut]
    approved.sort(key=lambda x: (-x[0], x[1]))
    return _balance_sources(approved, max_final)


def _thesaurus_variants(term: str, works: list[str]) -> list[str]:
    """Obtém até 2 variantes/aliases canônicos do Thesaurus que ocorrem nas obras selecionadas."""
    try:
        from ..run_common import thesaurus_funnel_forms

        forms = thesaurus_funnel_forms(term, works)
        tn = norm(term)
        return [f for f in forms if norm(f) != tn][:2]
    except ms.SERVICE_ERRORS:
        return []


def run_mini_funnel(
    question: str,
    sources: list[str] | None = None,
    *,
    has_history: bool = False,
    retrieval: str = "atual",
    acepcao: str | None = None,
    audit: dict[str, Any] | None = None,
    lex_limit: int | None = None,
    sem_limit: int | None = None,
    candidate_budget: int | None = None,
    result_limit: int | None = None,
    min_relevance: float | None = None,
) -> dict[str, Any]:
    """Executa o Mini-Funil v2 ao vivo respeitando estritamente as `sources` selecionadas."""
    works = list(sources) if sources else list(BOT_DEFAULT_SOURCES)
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

    locution = _locution(question, works) if works else None
    concepts, focus_terms, kind = _read_query_ai(question, locution)
    if kind == "conceito" and len(concepts) == 1 and len(question.split()) <= 10:
        route = "simples"

    eff_lex = int(lex_limit) if lex_limit is not None else (60 if route == "simples" else 80)
    eff_sem = int(sem_limit) if sem_limit is not None else (60 if route == "simples" else 80)
    max_candidates = candidate_budget if candidate_budget is not None else (80 if route == "simples" else 120)
    max_final = result_limit if result_limit is not None else (24 if route == "simples" else 34)
    eff_min_rel = float(min_relevance) if min_relevance is not None else MIN_RELEVANCE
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
            ctx = corpus_gate.conteudo.term_context(term)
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
        except ms.SERVICE_ERRORS:
            return ""
        return ""

    def fetch_lexical(term: str, target_works: list[str] | None = None, limit_override: int | None = None) -> list[dict[str, Any]]:
        try:
            res = corpus_gate.conteudo.occurrences_multi(term, target_works or works, limit_override or eff_lex, "bm25")
            rows = res.get("results") or []
            out = []
            for r in rows:
                normed = _normalize_row(r, via="lexica", ec_div=ec_div)
                if normed:
                    out.append(normed)
            return out
        except ms.SERVICE_ERRORS:
            log.debug("Mini-Funil léxica indisponível para %r", term, exc_info=True)
            return []

    def fetch_semantic(query: str, *, relaxed: bool = False) -> list[dict[str, Any]]:
        try:
            sem = corpus_gate.conteudo.semantic_overview(
                query.strip()[:400], eff_sem, 0.35 if relaxed else 0.0,
                use_rag=False, source_ids=works, exclude_lexical=False, ignore_base_calibration=relaxed,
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
        except ms.SERVICE_ERRORS:
            log.debug("Mini-Funil semântica indisponível", exc_info=True)
            return []

    if not works:
        return {"route": route, "concepts": concepts, "focusTerms": focus_terms, "glossary": [],
                "excerpts": [], "lowCoverage": True, "sourcesUsed": [], "candidatesBeforeFilter": 0,
                "continuityExpanded": 0}
    search_terms = list(concepts[: (2 if route == "simples" else 3)]) or [question.strip()[:80]]
    # Locução curta quebrada em 2+ conceitos (ex.: "infiltração cosmoética"): busca também a frase composta
    q_clean = question.strip().rstrip("?!.")
    if len(concepts) >= 2 and 2 <= len(q_clean.split()) <= 5 and "?" not in question and norm(q_clean) not in {norm(t) for t in search_terms}:
        search_terms = [q_clean, *search_terms][:4]
    # Variantes canônicas do Thesaurus (quando disponíveis no corpus)
    extra_variants: list[str] = []
    seen_st = {norm(t) for t in search_terms}
    for t in search_terms[:2]:
        for v in _thesaurus_variants(t, works):
            if norm(v) not in seen_st:
                seen_st.add(norm(v))
                extra_variants.append(v)
    lex_terms = _unit_search([*search_terms, *extra_variants[:2]], [locution] if locution else [])

    # Enriquecimento da consulta semântica com termos_foco e acepção em uma única chamada
    q_norm = norm(question)
    extra_sem_bits = [b for b in [acepcao or "", *focus_terms[:4]] if b and norm(b) not in q_norm]
    sem_query = f"{question.strip()} ({', '.join(extra_sem_bits)})" if extra_sem_bits else question.strip()
    aspect_query = " ".join([*concepts[:2], acepcao or "", *focus_terms[:3]]).strip() if focus_terms else ""

    ec_in_scope = [s for s in works if s in (EC, EC_WV, EC_AUTHORS)]
    want_ec_dedicated = bool(ec_in_scope) and len(works) > 2 and retrieval != "semantica"

    with ms.ContextPool(max_workers=min(8, 3 + len(lex_terms) * 2), thread_name_prefix="bot-mf") as pool:
        gl_futs = [pool.submit(fetch_glossary, t) for t in search_terms[:2]]
        lex_futs = [pool.submit(fetch_lexical, t) for t in lex_terms] if retrieval != "semantica" else []
        ec_fut = pool.submit(fetch_lexical, search_terms[0], ec_in_scope, 16) if want_ec_dedicated else None
        sem_fut = pool.submit(fetch_semantic, sem_query) if retrieval != "lexica" else None
        aspect_fut = pool.submit(fetch_semantic, aspect_query) if retrieval == "aspecto" and aspect_query else None

        for gf in gl_futs:
            note = gf.result()
            if note:
                glossary_notes.append(note)
        rankings = {f"lexica:{term}": future.result() for term, future in zip(lex_terms, lex_futs)}
        if ec_fut:
            rankings["lexica_ec"] = ec_fut.result()
        if sem_fut:
            rankings["semantica"] = sem_fut.result()
        if aspect_fut:
            rankings[f"aspecto:{aspect_query}"] = aspect_fut.result()
    rankings = {origin: [item for item in items if item["indexId"] in allowed] for origin, items in rankings.items()}

    # Se a busca semântica padrão trouxe poucos itens em consulta simples/neologismo (ex.: "paraconexão"),
    # faz 1 reforço semântico com a definição do glossário ou do verbete Definologia encontrado.
    sem_raw_count = len(rankings.get("semantica") or [])
    sem_boost_count = 0
    if sem_raw_count < 4 and retrieval != "lexica" and route == "simples":
        seed_hint = ""
        if glossary_notes:
            seed_hint = plain(glossary_notes[0]).strip()[:260]
        else:
            first_lex = next(
                (it for k, vs in rankings.items() if k.startswith("lexica") for it in vs
                 if "definologia" in str(it.get("text") or "").lower()),
                None,
            )
            if first_lex:
                seed_hint = plain(str(first_lex["text"])).strip()[:260]
        if seed_hint:
            relaxed_hits = [it for it in fetch_semantic(f"{question.strip()} — {seed_hint}", relaxed=True) if it["indexId"] in allowed]
            if relaxed_hits:
                rankings["semantica_reforco"] = relaxed_hits
                sem_boost_count = len(relaxed_hits)

    lex_raw_count = sum(len(v) for k, v in rankings.items() if k.startswith("lexica:"))
    ec_raw_count = len(rankings.get("lexica_ec") or [])
    raw_total = sum(len(v) for v in rankings.values())

    candidates = fuse_candidates(rankings, max_candidates, reciprocal=retrieval != "linear")
    fused_count = len(candidates)
    seen = {_dedupe_key(item) for item in candidates}
    if audit is not None:
        audit.update(retrieval=rankings, fusion=list(candidates), candidateLimit=max_candidates, finalLimit=max_final)

    # Expansão de verbetes-âncora da Enciclopédia (Especialidade, Definologia, Fatologia, Argumentologia...)
    candidates, ec_anchor_added = _expand_encyclopedia_verbetes(candidates, concepts, allowed, ec_div)

    # Expansão de capítulo/verbete-âncora em obras sequenciais (ex.: DAC · Inacabamentologia inteiro)
    candidates, anchor_added = _expand_anchor_chapters(candidates, concepts, seen)

    # Expansão de continuidade (Mapa de Continuidade do Corpus) + consolidação de sobreposições
    expanded, continuity_count = _expand_continuity(candidates)
    expanded = [item for item in expanded if item["indexId"] in allowed]
    if candidate_budget is not None:
        expanded = expanded[:candidate_budget]

    # Filtro semântico de relevância via Decisions API (a base da conversa, balanceada entre obras)
    final_excerpts = _filter_by_relevance(
        question, expanded, max_final=max_final, glossary_notes=glossary_notes, min_relevance=eff_min_rel,
    )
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
        "continuityExpanded": continuity_count + (1 if (anchor_added or ec_anchor_added) else 0),
        "anchorParagraphsAdded": anchor_added + ec_anchor_added,
        "funnelStats": {
            "channels": {
                "lexical": lex_raw_count,
                "lexicalEc": ec_raw_count,
                "semantic": sem_raw_count,
                "semanticBoost": sem_boost_count,
            },
            "pipeline": {
                "rawTotal": raw_total,
                "fused": fused_count,
                "anchorExpanded": anchor_added + ec_anchor_added,
                "continuityChains": continuity_count,
                "evaluated": len(expanded),
                "approved": len(final_excerpts),
                "rejected": max(0, len(expanded) - len(final_excerpts)),
            },
            "limits": {
                "lexLimit": eff_lex,
                "semLimit": eff_sem,
                "candidateBudget": max_candidates,
                "resultLimit": max_final,
                "minRelevance": round(eff_min_rel * 10, 1),
            },
        },
    }

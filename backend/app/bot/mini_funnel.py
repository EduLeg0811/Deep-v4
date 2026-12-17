"""Roteamento adaptativo e Mini-Funil v2 (IA-first + Mapa de Continuidade) do Modo BOT Aberto.

Fluxo por turno:
1. Classificação de acompanhamento (`followup`) via Decisions API quando há histórico (fallback determinístico offline).
2. A Porteira do BOT separa conceitos e dimensões de busca. A coesão preserva locuções (regra 27).
3. Busca híbrida estritamente dentro das `sources` selecionadas (nunca amplia o escopo automaticamente).
4. Expansão de continuidade de parágrafos via `clusters.enrich_items()` + `clusters.consolidate_entries()`
   pelas marcações do corpus, em qualquer obra; o mapa (`data/paragraph_links.json`) só vale sem elas.
5. Filtro semântico de relevância via Decisions API (`bot.relevancia`) para montar a base da conversa (não é a base canônica de uma pesquisa: ADR 0006).
6. Sinalização explícita de baixa cobertura (`lowCoverage`) quando o escopo selecionado traz poucos trechos.
"""
from __future__ import annotations

import difflib
import logging
import re
from typing import Any, Literal

from .. import clusters, compound, glossary, interpret, corpus_gate, mainserver as ms
from ..encyclopedia import EC, VERBETOTECA
from ..rerank import CONTRIB_LEVELS
from ..steps import unit_fields
from ..textutil import norm, plain
from . import planejamento
from .context import excerpt_text

log = logging.getLogger("deepresearch.bot.mini_funnel")

BotRoute = Literal["followup", "simples", "analitica"]

MIN_RELEVANCE = 0.30
DEFAULT_RESULT_LIMIT = 32
MAX_CONTEXT_CHARS = 32_000
EVAL_EXCERPT_CHARS = 2_800
LOW_COVERAGE_THRESHOLD = 3
MAX_ANCHOR_CHAPTERS = 2
MAX_ANCHOR_EXTRA_PARAS = 10
MAX_EC_ANCHOR_VERBETES = 2
MAX_UNIT_FORMS = 3  # flexões de uma locução buscadas além da forma digitada (regra 27)
BOT_DEFAULT_SOURCES: tuple[str, ...] = (
    "ecwv", "lo-tab", "dac", "projeciologia", "book-700-exp", "tea", "hsp", "hsr", "tnp", "prox", "dupla", "tc", "ccg",
)
DEFAULT_SOURCE_WEIGHT = 3
# Índice de importância por obra (1 a 5): define o teto proporcional de vagas na seleção final do BOT.
DEFAULT_SOURCE_WEIGHTS: dict[str, int] = {
    "lo-tab": 5,
    "lo-intro": 5,
    "dac": 5,
    "book-700-exp": 4,
    "ecwv": 4,
    "projeciologia": 4,
    "dicionario-de-neologismos": 4,
    "tea": 3,
    "hsr": 3,
    "hsp": 3,
    "ccg": 3,
    "tnp": 3,
    "prox": 3,
    "dupla": 3,
    "tc": 3,
    "zf": 3,
    "ne": 3,
    "proj1986": 3,
    "oque": 3,
    "mr": 3,
    "mini-arlindo": 2,
    "mini-edu": 2,
    "quest": 2,
    "quest-tab-ord": 2,
    "blog-tertulias": 2,
    "transcricoes-tertulias": 2,
    "entrevistas-zefiro": 2,
    "anotacoes-verbetes-edu": 2,
    "circulo-mentalsomatico": 2,
    "curso-evoluciologos": 2,
}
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
    if not use_ai or not has_history:
        return _classify_turn_fallback(q, has_history=has_history)
    if len(q.split()) <= 14 and _FOLLOWUP_RE.search(q):
        return "followup"
    if _HOW_TO_RE.search(q):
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
    """Extrai expressões entre aspas e palavras da consulta se a Porteira não propuser alvos válidos."""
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


def _locution(question: str, works: list[str]) -> str | None:
    """A frase curta (2 a 5 palavras, sem pergunta) que o corpus usa como unidade, pela mesma coesão da Porteira;
    None quando não é locução ou a contagem falha."""
    phrase = question.strip().rstrip("?!.").strip()
    if "?" in question or not 2 <= len(phrase.split()) <= 5:
        return None
    coh = compound.classify(phrase, works, use_thesaurus=False)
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


def _anchored_or_typo(target: str, question: str) -> bool:
    """Aceita o conceito planejado se está ancorado na pergunta ou é correção ortográfica próxima dela."""
    tn, qn = norm(target), norm(question)
    if tn == qn or interpret.anchored(target, question, known=[]):
        return True
    if difflib.SequenceMatcher(None, tn, qn).ratio() >= 0.62:
        return True
    q_words = [w for w in re.findall(r"[\wÀ-ÖØ-öø-ÿ-]{3,}", qn)]
    t_words = [w for w in re.findall(r"[\wÀ-ÖØ-öø-ÿ-]{3,}", tn)]
    return bool(t_words) and all(
        any(difflib.SequenceMatcher(None, tw, qw).ratio() >= 0.62 for qw in q_words)
        for tw in t_words
    )


def _read_query_ai(question: str, locution: str | None = None) -> tuple[list[str], dict[str, str], str]:
    """O plano só sugere termos. A coesão e a ancoragem (com tolerância a erro de digitação) protegem o núcleo."""
    raw = planejamento.planejar(question)
    kind = str(raw.get("tipo") or "")
    if locution:
        concepts = [locution]
    else:
        targets = planejamento.termos(raw.get("conceitos"), 3)
        concepts = [t for t in targets if _anchored_or_typo(t, question)]
        concepts = concepts or _extract_concepts_fallback(question)
    return concepts, planejamento.complementos(raw, concepts), kind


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


def _normalize_row(raw: dict[str, Any], *, via: str) -> dict[str, Any] | None:
    text = plain(str(raw.get("text") or raw.get("excerpt") or "")).strip()
    if not text:
        return None
    md = raw.get("metadata") if isinstance(raw.get("metadata"), dict) else {}
    entry = md.get("entry_context") if isinstance(md.get("entry_context"), dict) else {}
    idx = str(raw.get("indexId") or raw.get("sourceId") or raw.get("index_id") or "")
    row = raw.get("lexicalRow", raw.get("lexical_row"))
    if row is None:
        row = raw.get("row")
    try:
        row_val: Any = int(row) if row is not None and str(row).isdigit() else row
    except (TypeError, ValueError):
        row_val = row
    spans = unit_fields(raw).get("unitSpans")  # os parágrafos que o bloco semântico já reúne
    return {
        "indexId": idx,
        "source": str(raw.get("source") or raw.get("sourceLabel") or idx.upper()),
        "row": row_val,
        "title": str(raw.get("title") or md.get("title") or ""),
        "page": str(raw.get("page") or md.get("pagina") or md.get("page") or ""),
        "text": text,
        "via": via,
        "score": float(raw.get("score") or raw.get("relevance") or 0.0),
        **({"unitSpans": spans} if spans else {}),
        **({"recordId": str(md["id"])} if md.get("id") else {}),
        **({"entryId": str(md["entry_id"])} if md.get("entry_id") else {}),
        **({"entryDate": str(entry["date"])} if entry.get("date") else {}),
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
            added.append({**ex, "indexId": idx, "source": src_label, "score": 0.0, "anchorChapter": True})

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
    return merged[:EVAL_EXCERPT_CHARS]


def _data_iso(value: Any) -> str:
    """«28/12/2008» ou «2008-12-28» → «2008-12-28»; vazio se não for data."""
    txt = str(value or "").strip()
    if m := re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", txt):
        return f"{m[3]}-{m[2]}-{m[1]}"
    return txt if re.fullmatch(r"\d{4}-\d{2}-\d{2}", txt) else ""


def _mesmo_verbete(bloco: dict[str, Any], verbete: dict[str, Any]) -> bool:
    """O verbete da Verbetoteca é o da entrada da Seleta a que o bloco pertence: mesmo título, de Waldo Vieira e com a
    mesma data. Sem data dos dois lados não dá para separar os homônimos: não confirma."""
    if norm(str(verbete.get("title") or "")) != norm(str(bloco.get("title") or "")):
        return False
    autor = norm(str(verbete.get("author") or ""))
    if autor and autor != norm("Waldo Vieira"):
        return False
    data_bloco, data_verbete = _data_iso(bloco.get("entryDate")), _data_iso(verbete.get("date"))
    return bool(data_bloco) and data_bloco == data_verbete


def _expand_encyclopedia_verbetes(
    candidates: list[dict[str, Any]],
    concepts: list[str],
    allowed: set[str],
) -> tuple[list[dict[str, Any]], int]:
    """Completa blocos da Seleta (`ecwv`) cujo verbete é âncora da pergunta com as seções do verbete inteiro, lido na
    Verbetoteca (`verbete_full`). O bloco fica com a sua obra, posição e ID nativo; o texto completado leva a
    proveniência (`complemento`). A Verbetoteca não é fonte do catálogo: o verbete que só ela tem não entra na base."""
    if EC not in allowed:
        return candidates, 0
    by_title: dict[str, list[dict[str, Any]]] = {}
    for it in candidates:
        title = str(it.get("title") or "").strip()
        if (str(it.get("indexId") or "").lower() == EC and title and it.get("entryDate")
                and clusters.title_matches_concepts(title, concepts)):
            by_title.setdefault(norm(title), []).append(it)
    enriched = 0
    for blocos in list(by_title.values())[:MAX_EC_ANCHOR_VERBETES]:
        try:
            full = corpus_gate.conteudo.verbete_full(str(blocos[0]["title"]))
        except ms.SERVICE_ERRORS:
            continue
        if not isinstance(full, dict):
            continue
        d = full.get("data") if isinstance(full.get("data"), dict) else full
        verbete = {**d, "title": full.get("title") or d.get("title")}
        alvo = next((b for b in blocos if _mesmo_verbete(b, verbete)), None)
        if alvo is None:
            continue
        rich = _format_verbete_sections(d, fallback_text=str(alvo.get("text") or ""))
        if rich and len(rich) > len(str(alvo.get("contextText") or alvo.get("text") or "")) + 40:
            alvo["contextText"] = rich
            alvo["complemento"] = VERBETOTECA
            alvo["anchorChapter"] = True
            enriched += 1
    return candidates, enriched


def _source_weight(src: str, weights: dict[str, int] | None = None) -> int:
    key = src.strip().lower()
    if weights and key in weights:
        return max(1, min(5, int(weights[key])))
    return DEFAULT_SOURCE_WEIGHTS.get(key, DEFAULT_SOURCE_WEIGHT)


def _balance_sources(
    approved: list[tuple[float, int, dict[str, Any]]],
    max_final: int,
    *,
    source_weights: dict[str, int] | None = None,
) -> list[dict[str, Any]]:
    """Intercala obras aplicando teto proporcional ao índice de importância (1–5) de cada obra."""
    if len(approved) <= max_final:
        return [x[2] for x in approved]
    by_src: dict[str, list[tuple[float, int, dict[str, Any]]]] = {}
    for entry in approved:
        src = str(entry[2].get("indexId") or entry[2].get("source") or "").lower()
        by_src.setdefault(src, []).append(entry)
    if len(by_src) <= 1:
        return [x[2] for x in approved[:max_final]]

    total_w = max(1, sum(_source_weight(s, source_weights) for s in by_src))
    max_share = max(4, round(max_final * 0.45)) if len(by_src) >= 3 else max_final
    caps: dict[str, int] = {}
    for s in by_src:
        w = _source_weight(s, source_weights)
        floor = 2 if w >= 3 else 1
        raw_cap = round(max_final * (w / total_w) * 1.35)
        caps[s] = max(floor, min(max_share, raw_cap))

    picked: list[dict[str, Any]] = []
    picked_ids: set[int] = set()
    src_counts: dict[str, int] = {}

    # 1. Garante os melhores de cada obra (priorizando maior índice de importância e maior relevância)
    ordered_srcs = sorted(by_src.items(), key=lambda kv: (-_source_weight(kv[0], source_weights), -kv[1][0][0]))
    for src, group in ordered_srcs:
        w = _source_weight(src, source_weights)
        quota = min(caps[src], 2 if w >= 3 else 1)
        for _rel, _idx, item in group[:quota]:
            if len(picked) >= max_final:
                break
            picked.append(item)
            picked_ids.add(id(item))
            src_counts[src] = src_counts.get(src, 0) + 1

    # 2. Completa por relevância global, respeitando o teto proporcional de cada obra
    for _rel, _idx, item in approved:
        if len(picked) >= max_final:
            break
        if id(item) in picked_ids:
            continue
        src = str(item.get("indexId") or item.get("source") or "").lower()
        if src_counts.get(src, 0) >= caps.get(src, max_final):
            continue
        picked.append(item)
        picked_ids.add(id(item))
        src_counts[src] = src_counts.get(src, 0) + 1

    # 3. Se ainda sobrou vaga (obras com menos trechos que o teto), completa com o restante aprovado
    if len(picked) < max_final:
        for _rel, _idx, item in approved:
            if len(picked) >= max_final:
                break
            if id(item) not in picked_ids:
                picked.append(item)
                picked_ids.add(id(item))
    return picked


def _expand_continuity(items: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Expande a continuidade de parágrafos de cada obra (`clusters.enrich_items`) e consolida sobreposições."""
    if not items:
        return [], 0
    by_source: dict[str, list[dict[str, Any]]] = {}
    for it in items:
        idx = str(it.get("indexId") or "").lower()
        if idx:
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


def _selecionar(
    approved: list[tuple[float, int, dict[str, Any]]],
    limit: int,
    dimensions: dict[str, str],
    *,
    source_weights: dict[str, int] | None = None,
) -> list[dict[str, Any]]:
    """Reserva lugar ao núcleo e aos melhores complementos antes de preencher por obra e relevância."""
    buckets: dict[str, list[dict[str, Any]]] = {d: [] for d in planejamento.DIMENSOES}
    unique = []
    seen = set()
    terms = [(norm(t), d) for t, d in dimensions.items()]
    for entry in approved:
        item = entry[2]
        body = norm(excerpt_text(item))
        if not body or body in seen:
            continue
        seen.add(body)
        unique.append(entry)
        text = f" {norm(item.get('title') or '')} {body} "
        for term, dim in terms:
            if re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text):
                buckets[dim].append(item)
                break
    if not unique:
        return []
    # Os lugares reservados também contam nos dois limites. Nunca preenche com reprovados.
    priority = [unique[0][2]]
    for i in range(min(3, limit // 4)):
        priority.extend(group[i] for group in buckets.values() if len(group) > i)
    result = []
    remaining = MAX_CONTEXT_CHARS
    used = set()
    balanced = _balance_sources(unique, limit, source_weights=source_weights)
    for item in [*priority, *balanced, *(row[2] for row in unique)]:
        if len(result) >= limit:
            break
        if id(item) in used:
            continue
        used.add(id(item))
        size = len(excerpt_text(item))
        if size <= remaining:
            result.append(item)
            remaining -= size
    return result


@ms.decision_stage("bot.relevancia")
def _filter_by_relevance(
    question: str,
    items: list[dict[str, Any]],
    *,
    max_final: int,
    glossary_notes: list[str] | None = None,
    min_relevance: float = MIN_RELEVANCE,
    dimensions: dict[str, str] | None = None,
    source_weights: dict[str, int] | None = None,
) -> list[dict[str, Any]]:
    """Avalia relevância dos candidatos via Decisions API em lote único e filtra ruído."""
    if not items:
        return []
    cut = max(0.05, min(0.95, float(min_relevance)))
    gloss_hint = ""
    if glossary_notes:
        gloss_hint = "\nREFERÊNCIA DO GLOSSÁRIO:\n" + "\n".join(glossary_notes[:2])[:600]
    dimensions = dimensions or {}
    hints = ", ".join(dimensions)
    inp = (
        "Curadoria de trechos do corpus da Conscienciologia para responder a uma pergunta do usuário.\n"
        f"PERGUNTA: {question.strip()[:500]}{gloss_hint}\n"
        f"Pistas de busca, não premissas: {hints}. A coincidência de palavras não basta."
    )
    q_tpl = (
        "Quanto o texto responde à pergunta ou contribui para explicá-la? Valorize definição, explicação de "
        "componentes, relações pertinentes e aplicações concretas, mesmo sem repetir o nome do tema. "
        "Descarte menção isolada, homônimo e associação que não esclareça a pergunta."
    )
    questions: list[dict[str, Any]] = []
    for i, it in enumerate(items):
        body = plain(clusters.item_text(it)).strip()[:EVAL_EXCERPT_CHARS]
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
        return _selecionar([(0.0, i, it) for i, it in enumerate(items)], max_final, dimensions,
                           source_weights=source_weights)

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
        return _selecionar([(0.0, i, it) for i, it in enumerate(items)], max_final, dimensions,
                           source_weights=source_weights)

    approved = [x for x in rated if x[0] >= cut]
    approved.sort(key=lambda x: (-x[0], x[1]))
    return _selecionar(approved, max_final, dimensions, source_weights=source_weights)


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
    source_weights: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Executa o Mini-Funil v2 ao vivo respeitando estritamente as `sources` selecionadas."""
    works = list(sources) if sources else list(BOT_DEFAULT_SOURCES)
    works = list(dict.fromkeys(s.strip() for s in works if s.strip() and s != "__none__"))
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
    concepts, dimensions, kind = _read_query_ai(question, locution)
    focus_terms = list(dimensions)
    if kind == "conceito" and len(concepts) == 1 and len(question.split()) <= 10 and not _HOW_TO_RE.search(question):
        route = "simples"

    eff_lex = int(lex_limit) if lex_limit is not None else 120
    eff_sem = int(sem_limit) if sem_limit is not None else 120
    max_candidates = candidate_budget if candidate_budget is not None else 200
    max_final = result_limit if result_limit is not None else min(DEFAULT_RESULT_LIMIT, max_candidates)
    eff_min_rel = float(min_relevance) if min_relevance is not None else MIN_RELEVANCE
    if min(max_candidates, max_final) < 1 or max_final > max_candidates:
        raise ValueError("Orçamento de recuperação inválido.")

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
                normed = _normalize_row(r, via="lexica")
                if normed:
                    out.append(normed)
            return out
        except ms.SERVICE_ERRORS:
            log.debug("Mini-Funil léxica indisponível para %r", term, exc_info=True)
            return []

    def fetch_semantic(query: str) -> list[dict[str, Any]]:
        try:
            sem = corpus_gate.conteudo.semantic_overview(
                query.strip()[:400], eff_sem, 0.0,
                use_rag=False, source_ids=works, exclude_lexical=False, ignore_base_calibration=False,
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
        except ms.SERVICE_ERRORS:
            log.debug("Mini-Funil semântica indisponível", exc_info=True)
            return []

    if not works:
        return {"route": route, "concepts": concepts, "focusTerms": focus_terms, "glossary": [],
                "excerpts": [], "lowCoverage": True, "sourcesUsed": [], "candidatesBeforeFilter": 0,
                "continuityExpanded": 0}
    if retrieval == "semantica" and not ms.semantic_available():  # o modo só semântico, sem índice no MainServer
        return {"route": route, "concepts": concepts, "focusTerms": focus_terms, "glossary": [],
                "excerpts": [], "lowCoverage": True, "sourcesUsed": works, "candidatesBeforeFilter": 0,
                "continuityExpanded": 0, "semanticUnavailable": True}
    search_terms = list(concepts[: (2 if route == "simples" else 3)]) or [question.strip()[:80]]
    # Locução curta quebrada em 2+ conceitos (ex.: "infiltração cosmoética"): busca também a frase composta
    q_clean = question.strip().rstrip("?!.")
    if len(concepts) >= 2 and 2 <= len(q_clean.split()) <= 5 and "?" not in question and norm(q_clean) not in {norm(t) for t in search_terms}:
        search_terms = [q_clean, *search_terms][:4]
    lex_terms = _unit_search(search_terms, [locution] if locution else [])

    # A busca original e a complementar partem juntas. Não diluir a pergunta com palpites da IA.
    core_terms = set(lex_terms)
    if retrieval == "atual":
        lex_terms.extend(t for t in focus_terms if t not in core_terms)
    sem_query = question.strip() + (f" ({acepcao})" if acepcao else "")
    aspect_query = " ".join([*concepts[:3], acepcao or "", *focus_terms]).strip() if focus_terms else ""

    ec_in_scope = [s for s in works if s == EC]
    want_ec_dedicated = bool(ec_in_scope) and len(works) > 2 and retrieval != "semantica"

    with ms.ContextPool(max_workers=min(8, 3 + len(lex_terms) * 2), thread_name_prefix="bot-mf") as pool:
        gl_futs = [pool.submit(fetch_glossary, t) for t in search_terms[:2]]
        sem_fut = pool.submit(fetch_semantic, sem_query) if retrieval != "lexica" else None
        aspect_fut = pool.submit(fetch_semantic, aspect_query) if retrieval in ("atual", "aspecto") and aspect_query else None
        ec_fut = pool.submit(fetch_lexical, search_terms[0], ec_in_scope, min(16, eff_lex)) if want_ec_dedicated else None
        lex_futs = [
            pool.submit(fetch_lexical, t, None, eff_lex if t in core_terms else min(24, eff_lex))
            for t in lex_terms if retrieval != "semantica"
        ]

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

    sem_raw_count = len(rankings.get("semantica") or [])
    sem_boost_count = len(rankings.get(f"aspecto:{aspect_query}") or [])

    lex_raw_count = sum(len(v) for k, v in rankings.items() if k.startswith("lexica:"))
    ec_raw_count = len(rankings.get("lexica_ec") or [])
    raw_total = sum(len(v) for v in rankings.values())

    candidates = fuse_candidates(rankings, max_candidates, reciprocal=retrieval != "linear")
    fused_count = len(candidates)
    seen = {_dedupe_key(item) for item in candidates}
    if audit is not None:
        audit.update(retrieval=rankings, fusion=list(candidates), candidateLimit=max_candidates, finalLimit=max_final)

    # Expansão de verbetes-âncora da Enciclopédia (Especialidade, Definologia, Fatologia, Argumentologia...)
    candidates, ec_anchor_added = _expand_encyclopedia_verbetes(candidates, concepts, allowed)

    # Expansão de capítulo/verbete-âncora em obras sequenciais (ex.: DAC · Inacabamentologia inteiro)
    candidates, anchor_added = _expand_anchor_chapters(candidates, concepts, seen)

    # Expansão de continuidade (Mapa de Continuidade do Corpus) + consolidação de sobreposições
    expanded, continuity_count = _expand_continuity(candidates)
    expanded = [item for item in expanded if item["indexId"] in allowed]
    # Preserva parágrafos/verbetes-âncora antes do corte para não descartá-los quando a fusão atinge o teto.
    anchors = [item for item in expanded if item.get("anchorChapter")]
    others = [item for item in expanded if not item.get("anchorChapter")]
    expanded = [*anchors, *others][:max_candidates]

    # Filtro semântico de relevância via Decisions API (a base da conversa, balanceada por importância de obra)
    final_excerpts = _filter_by_relevance(
        question, expanded, max_final=max_final, glossary_notes=glossary_notes, min_relevance=eff_min_rel,
        dimensions=dimensions, source_weights=source_weights,
    )
    if audit is not None:
        audit.update(screened=final_excerpts)
    low_coverage = len(final_excerpts) < LOW_COVERAGE_THRESHOLD
    try:  # a revisão em que os trechos foram lidos: o entorno da citação só abre nela
        revisao = ms.corpus_fingerprint()
    except ms.SERVICE_ERRORS:
        revisao = None
    if revisao:
        for item in final_excerpts:
            item.setdefault("corpusRevision", revisao)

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

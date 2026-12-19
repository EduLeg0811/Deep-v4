"""Vitrines: verbetes da Enciclopédia e pensatas do Léxico de Ortopensatas mais afins ao tema.

Sem busca própria (1.4.179): as vitrines leem os encontrados da pesquisa — os parágrafos que o funil avaliou para
cada conceito (a base ampla, léxica e semântica, com a nota da Decisions API) — e escolhem os da versão selecionada da Enciclopédia e os do Léxico de Ortopensatas (`lo-tab`), na ordem da nota. Fica de fora o que está abaixo de
`RATE_MIN`; sem nota (a API falhou), vale a ordem da busca. Sem a Enciclopédia ou o Léxico entre as obras, a vitrine
correspondente fica vazia. Os blocos se agrupam por verbete (`entry_id`), e a leitura de apoio reúne as seções da mesma obra.
"""
from __future__ import annotations

import logging
import re
from typing import Any

from . import corpus_gate, mainserver as ms
from .encyclopedia import EC, EC_INDEXES, entry_key, is_definologia
from .textutil import norm

log = logging.getLogger("deepresearch.showcase")

LO = "lo-tab"
RATE_MIN = 0.5  # nota mínima (0–1): «afim ao tema» para cima

# Pergunta própria de afinidade temática para Vitrines (Verbetes e Pensatas): diferente de EXPLAIN_Q (feita para
# parágrafos extensos da Base Canônica), reconhece o valor de aforismos curtos do Léxico de Ortopensatas e de
# verbetes correlatos da Enciclopédia sem deixar passar falsos vizinhos (outro assunto / mera semelhança gráfica).
SHOWCASE_Q = (
    "Quanto este verbete ou pensata tem AFINIDADE TEMÁTICA REAL com o conceito «{term}» — tratando diretamente "
    "do conceito, de um derivado/variante dele (ex.: auto-, -logia, -ista), ou de um tema estreitamente ligado ao "
    "seu campo conceitual? Dê nota mínima (1) se for outro assunto ou mera semelhança de palavra/radical."
)
SHOWCASE_LEVELS: list[dict[str, str]] = [
    {"label": "1", "description": "outro assunto, sem relação real com o conceito (ou mero falso cognato)"},
    {"label": "2", "description": "relação remota ou menção apenas tangencial"},
    {"label": "3", "description": "afim ao campo conceitual ou aplica o conceito em tema correlato"},
    {"label": "4", "description": "trata diretamente do conceito, de um derivado dele ou de relação central"},
    {"label": "5", "description": "central ou homônimo ao próprio conceito"},
]


def score_candidates(
    entries: list[dict[str, Any]],
    term: str,
    source: str,
    rate_input: str,
    *,
    max_candidates: int = 48,
) -> list[dict[str, Any]]:
    """Filtra pela obra, deduplica e avalia candidatos de Vitrine com `SHOWCASE_Q` + `SHOWCASE_LEVELS`
    (afinidade temática real), operando sobre cópias rasas para nunca alterar as notas da Base Canônica."""
    from . import funnel

    deduped: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for e in entries:
        if str(e.get("indexId") or "").lower() != source:
            continue
        it = e.get("item") or {}
        k = _key(_row(it), source)
        if k not in seen_keys:
            seen_keys.add(k)
            deduped.append({**e, "item": {**it}})
            if len(deduped) >= max_candidates:
                break
    if deduped and rate_input:
        notes = funnel.rate_and_tag(
            rate_input,
            SHOWCASE_Q.format(term=term),
            [str(e["item"].get("text") or "") for e in deduped],
            aspects=False,
            levels=SHOWCASE_LEVELS,
        )
        if notes:
            funnel.apply([e["item"] for e in deduped], notes)
            for e in deduped:
                if e["item"].get("relevance") is not None:
                    e["rate"] = e["item"]["relevance"]
    return deduped

_DATE_PREFIX = re.compile(r"^\s*\*\*\d{1,2}/\d{1,2}/\d{4}\*\*\s*:\s*")
_DEFIN_PREFIX = re.compile(r"^\s*\*\*Definologia\.?\*\*\s*\.?\s*", re.I)


def _row(item: dict[str, Any]) -> dict[str, Any]:
    """O item dos encontrados no formato de uma linha do MainServer (título, texto e metadados)."""
    md = {m["key"]: m["value"] for m in item.get("meta") or [] if m.get("key")}
    md.update(title=item.get("title") or md.get("title") or "", link=item.get("link") or md.get("link") or "")
    if item.get("entryId"):
        md["entry_id"] = item["entryId"]
    if item.get("kind"):
        md["kind"] = item["kind"]
    return {"title": md["title"], "text": item.get("text") or "", "row": item.get("row"), "metadata": md}


def _key(row: dict[str, Any], source: str) -> str:
    md = row.get("metadata") or {}
    if source in EC_INDEXES:  # os blocos de um verbete são um só item
        return f"{source}:{norm(entry_key(row))}"
    num = md.get("number") if md.get("number") not in (None, "") else row.get("row")
    return f"{source}:{num}" if num not in (None, "") else f"{source}:{norm(md.get('title') or row.get('title') or '')}"


def _rank(rel: float | None) -> float:
    """A nota para comparar: sem nota (None) fica abaixo de qualquer nota, inclusive 0."""
    return -1.0 if rel is None else float(rel)


def _meta_list(md: dict[str, Any]) -> list[dict[str, Any]]:
    """Converte o dicionário `metadata` da busca semântica no formato `meta` esperado por `_row`."""
    pairs = (
        ("number", md.get("number")),
        ("numverb", md.get("numverb")),
        ("page", md.get("page") or md.get("pagina")),
        ("area", md.get("area")),
        ("theme", md.get("theme")),
        ("author", md.get("author")),
        ("date", md.get("date")),
        ("link", md.get("link")),
        ("entry_id", md.get("entry_id")),
        ("kind", md.get("kind")),
    )
    return [{"key": k, "label": k, "value": v} for k, v in pairs if v not in (None, "")]


def semantic_entries(sem: dict[str, Any], default_source: str) -> list[dict[str, Any]]:
    """Converte o retorno bruto de `semantic_overview` em entradas compatíveis com `from_found`."""
    entries: list[dict[str, Any]] = []
    for g in sem.get("groups") or []:
        for m in g.get("matches") or g.get("results") or []:
            md = m.get("metadata") or {}
            idx = str(m.get("index_id") or default_source or "").lower()
            entries.append({
                "indexId": idx,
                "item": {
                    "row": m.get("row") or md.get("number"),
                    "title": str(md.get("title") or m.get("title") or ""),
                    "text": str(m.get("text") or ""),
                    "score": float(m.get("score") or 0),
                    "via": "semantic",
                    "link": str(md.get("link") or ""),
                    "meta": _meta_list(md),
                },
            })
    return entries


def from_found(found: list[dict[str, Any]], source: str, min_rate: float = RATE_MIN) -> list[dict[str, Any]]:
    """Os registros da obra (`source`: EC ou LO) entre os encontrados, um por verbete ou pensata, do mais bem
    avaliado ao menos: [{"row", "score" (0–1), "by", "form"?, "relevance"?}]. Na Enciclopédia, o verbete fica com a
    nota do seu melhor bloco e, para a definição, com o bloco da Definologia quando ele está entre os encontrados."""
    best: dict[str, dict[str, Any]] = {}
    defin: dict[str, dict[str, Any]] = {}
    for e in found:
        it = e.get("item") or {}
        if str(e.get("indexId") or "").lower() != source:
            continue
        row = _row(it)
        if source in EC_INDEXES and is_definologia(row):
            defin.setdefault(_key(row, source), row)
        rel = it.get("relevance")
        slot = {"row": row, "relevance": rel, "bm25": float(it.get("score") or 0),
                "by": ["semantic" if it.get("via") == "semantic" else "lexical"],
                **({"form": it["form"]} if it.get("form") else {})}
        key = _key(row, source)
        old = best.get(key)
        if old is None or _rank(rel) > _rank(old["relevance"]) or (
            _rank(rel) == _rank(old["relevance"]) and slot["bm25"] > old["bm25"]
        ):
            if old is not None:
                slot["by"] = sorted(set(old["by"]) | set(slot["by"]))
            best[key] = slot
        elif slot["by"][0] not in old["by"]:
            old["by"] = sorted(set(old["by"]) | set(slot["by"]))
    for key, row in defin.items():
        if key in best:
            best[key]["definologia"] = row
    rated = any(s["relevance"] is not None for s in best.values())
    slots = [s for s in best.values() if not rated or (s["relevance"] or 0) >= min_rate]
    slots.sort(key=lambda s: (-(s["relevance"] if s["relevance"] is not None else -1), -s["bm25"]))
    top = (slots[0]["relevance"] or 0) if slots and rated else 0
    for i, s in enumerate(slots):
        s["score"] = round((s["relevance"] or 0) / top, 3) if top else round(1 - i / max(1, len(slots)), 3)
        if s["relevance"] is None:
            del s["relevance"]
    return slots


def _clean(text: str) -> str:
    return _DATE_PREFIX.sub("", str(text or "")).strip()


# ---------------------------------------------------------------------------
# Verbetes
# ---------------------------------------------------------------------------
def _argumento(full: dict[str, Any]) -> tuple[str, str]:
    """(exemplologia, argumentologia): o parágrafo "Exemplologia: …" vem dentro da argumentologia."""
    raw = str(full.get("argumentologia") or full.get("argumento") or "").strip()
    m = re.match(r"^Exemplologia\s*:\s*(.*)$", raw, re.S | re.I)
    return (m.group(1).strip(), "") if m else ("", raw)


def _entry(slot: dict[str, Any], source: str) -> dict[str, Any]:
    row = slot.get("definologia") or slot["row"]
    md = row.get("metadata") or {}
    title = str(md.get("title") or row.get("title") or "")
    definition = _DEFIN_PREFIX.sub("", _clean(row.get("text") or md.get("text") or "")) if is_definologia(row) else ""
    item: dict[str, Any] = {
        "id": _key(slot["row"], source),
        "title": title,
        "definition": definition,
        "area": md.get("area") or "",
        "theme": md.get("theme") or "",
        "author": md.get("author") or "",
        "date": md.get("date") or "",
        "number": str(md.get("numverb") or md.get("number") or ""),
        "link": md.get("link") or "",
        "exemplologia": "",
        "emphatic": "",
        "questionologia": "",
        "fatologia": "",
        "parafatologia": "",
        "argumentologia": "",
        "score": slot["score"],
        "by": slot["by"],
        **({"form": slot["form"]} if slot.get("form") else {}),
        **({"relevance": slot["relevance"]} if slot.get("relevance") is not None else {}),
    }
    try:
        full = corpus_gate.apoio.verbete_full(title, source, entry_id=str(md.get("entry_id") or ""))
    except ms.SERVICE_ERRORS:
        log.warning("Verbete completo indisponível: %s", title, exc_info=True)
        full = None
    if full:
        d = full.get("data") or {}
        item["title"] = full.get("title") or title
        item["definition"] = item["definition"] or _DEFIN_PREFIX.sub("", str(d.get("definicao") or full.get("text") or ""))
        item["exemplologia"], item["argumentologia"] = _argumento(d)
        if d.get("exemplologia"):
            item["exemplologia"] = re.sub(r"^\s*(?:\*\*)?Exemplologia\s*[.:]\s*(?:\*\*)?\s*", "",
                                        d["exemplologia"], flags=re.I)
        item.update(
            emphatic=str(d.get("frase_enfatica") or ""),
            questionologia=str(d.get("questionologia") or ""),
            fatologia=str(d.get("fatologia") or ""),
            parafatologia=str(d.get("parafatologia") or ""),
        )
        for key in ("area", "theme", "author", "date", "link"):
            item[key] = item[key] or d.get(key) or ""
    return item


def suggested_entries(found: list[dict[str, Any]], n: int, min_rate: float = RATE_MIN,
                      source: str = EC) -> list[dict[str, Any]]:
    """Os `n` verbetes da Enciclopédia (a Seleta) mais bem avaliados entre os encontrados."""
    slots = from_found(found, source, min_rate=min_rate)[:n]
    with ms.ContextPool(max_workers=6) as ex:
        entries = ex.map(lambda slot: _entry(slot, source), slots)
        return [entry for entry in entries if any(entry[key] for key in (
            "definition", "exemplologia", "emphatic", "questionologia", "fatologia", "parafatologia", "argumentologia",
        ))]


# ---------------------------------------------------------------------------
# Pensatas
# ---------------------------------------------------------------------------
def _with_title(text: str, title: str) -> str:
    """Garante o formato "**Título.** texto": título em negrito, com o ponto também em negrito."""
    text = _clean(text)
    m = re.match(r"^\*\*(.+?)\*\*\s*\.\s*", text)
    if m:
        head = m.group(1).strip().rstrip(".")
        return f"**{head}.** {text[m.end():].strip()}"
    m = re.match(r"^\*\*(.+?\.)\*\*\s*", text)  # já no formato final
    if m:
        return text
    return f"**{title.strip().rstrip('.')}.** {text}" if title else text


def _thought(slot: dict[str, Any]) -> dict[str, Any]:
    row = slot["row"]
    md = row.get("metadata") or {}
    title = str(md.get("title") or row.get("title") or "")
    return {
        "id": _key(row, LO),
        "title": title,
        "text": _with_title(row.get("text") or md.get("text") or "", title),
        "page": str(md.get("page") or row.get("page") or row.get("pagina") or ""),
        "number": str(md.get("number") or row.get("row") or ""),
        "score": slot["score"],
        "by": slot["by"],
        **({"form": slot["form"]} if slot.get("form") else {}),
        **({"relevance": slot["relevance"]} if slot.get("relevance") is not None else {}),
    }


def selected_thoughts(found: list[dict[str, Any]], n: int, min_rate: float = RATE_MIN) -> list[dict[str, Any]]:
    """As `n` pensatas do Léxico de Ortopensatas mais bem avaliadas entre os encontrados (sem as repetidas)."""
    out, seen = [], set()
    for slot in from_found(found, LO, min_rate=min_rate):
        t = _thought(slot)
        key = norm(t["text"])
        if len(key) < 12 or key in seen:
            continue
        seen.add(key)
        out.append(t)
    return out[:n]

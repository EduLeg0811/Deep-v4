"""Os trechos da base da conversa do Modo BOT como a IA os lê: texto, obra legível e verbete ou capítulo."""
from __future__ import annotations

from typing import Any

from .. import clusters
from ..textutil import plain

MAX_EXCERPT_CHARS = 1_100
MAX_EXPANDED_EXCERPT_CHARS = 2_200


def excerpt_text(item: dict[str, Any]) -> str:
    limit = MAX_EXPANDED_EXCERPT_CHARS if item.get("contextText") else MAX_EXCERPT_CHARS
    return plain(clusters.item_text(item)).strip()[:limit]


SOURCE_DISPLAY_NAMES: dict[str, str] = {
    "ec": "Enciclopédia da Conscienciologia",
    "ec_wv": "Enciclopédia da Conscienciologia",
    "ec_authors": "Enciclopédia da Conscienciologia",
    "lo": "Léxico de Ortopensatas",
    "dac": "Dicionário de Argumentos da Conscienciologia",
    "proj": "Projeciologia",
    "proj1986": "Projeciologia (1986)",
    "700exp": "700 Experimentos da Conscienciologia",
    "200teat": "200 Teáticas da Conscienciologia",
    "hsr": "Homo sapiens reurbanisatus",
    "hsp": "Homo sapiens pacificus",
    "tnp": "Manual da Tenepes",
    "proexis": "Manual da Proéxis",
    "dupla": "Manual da Dupla Evolutiva",
    "temas": "Temas da Conscienciologia",
    "ccg": "Conscienciograma",
    "zefiro": "Zéfiro",
    "mini_arlindo": "Minitertúlias",
    "quest": "Questões das Minitertúlias",
}


def pretty_source_name(source: Any = "", index_id: Any = "") -> str:
    """Resolve códigos curtos de obra (ex.: `lo`, `dac`, `ec_wv`) para o título editorial legível."""
    idx = str(index_id or "").strip().lower()
    raw = str(source or "").strip()
    if idx in SOURCE_DISPLAY_NAMES:
        if not raw or raw.lower() in (idx, "ec", "lo", "dac", "proj", "hsr", "hsp", "tnp", "ccg"):
            return SOURCE_DISPLAY_NAMES[idx]
    if raw.lower() in SOURCE_DISPLAY_NAMES:
        return SOURCE_DISPLAY_NAMES[raw.lower()]
    return raw or idx.upper()


def format_excerpts(excerpts: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for item in excerpts:
        cid = item["id"]
        src = pretty_source_name(item.get("source"), item.get("indexId"))
        title = item.get("title") or ""
        crows = item.get("contextRows")
        span = f"§{crows[0]}–{crows[-1]}" if isinstance(crows, list) and len(crows) > 1 else ""
        meta = " · ".join(x for x in (src, title, span) if x)
        lines.append(f"[{cid}]" + (f" ({meta})" if meta else "") + f": {excerpt_text(item)}")
    return "\n\n".join(lines)

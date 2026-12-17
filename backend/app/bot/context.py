"""Os trechos da base da conversa do Modo BOT como a IA os lê: texto, obra legível e verbete ou capítulo."""
from __future__ import annotations

from typing import Any

from .. import acepcao, clusters, fontes
from ..textutil import plain

MAX_EXCERPT_CHARS = 1_400
MAX_EXPANDED_EXCERPT_CHARS = 2_800


def resolve_bot_sources(sources: list[str] | None, default_sources: list[str]) -> set[str]:
    """Resolve o conjunto oficial de `indexId` permitidos para uma conversa ou turno do BOT."""
    scope_st = {"sources": list(sources)} if sources else {}
    return set(acepcao.resolve_scope(scope_st, default_sources=default_sources)["sources"])


def in_scope(item: dict[str, Any], sources: set[str]) -> bool:
    return str(item.get("indexId") or "").strip().lower() in sources


def export_session_citations(
    session: dict[str, Any],
    allowed: set[str],
    *,
    by_id: dict[str, dict[str, Any]] | None = None,
    presented: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Devolve as citações usadas ou recuperadas na sessão, ordenadas por [T#] e dentro do escopo."""
    index = by_id if by_id is not None else {
        str(rec["id"]): rec
        for rec in session.get("liveCitations") or []
        if isinstance(rec, dict) and rec.get("id")
    }
    used = {
        cid
        for m in session.get("messages") or []
        for cid in (*(m.get("citations") or []), *(m.get("retrievedIds") or []))
    }
    pres = presented or {}
    return [
        index[cid]
        for cid in sorted(used, key=lambda x: int(x[1:]) if x[1:].isdigit() else 9999)
        if cid in index and (in_scope(index[cid], allowed) or cid in pres)
    ]


def format_history(messages: list[dict[str, Any]], *, max_messages: int = 16, header: str = "HISTÓRICO RECENTE DA CONVERSA:") -> str:
    """Formata o histórico recente de turnos para o prompt do BOT ou da comparação A/B."""
    tail = [m for m in messages[-max_messages:] if str(m.get("content") or "").strip()]
    if not tail:
        return ""
    lines = [
        f"{'Usuário' if m.get('role') == 'user' else 'Assistente'}: {str(m.get('content') or '').strip()}"
        for m in tail
    ]
    return f"{header}\n" + "\n\n".join(lines) + "\n\n---\n\n"


def excerpt_text(item: dict[str, Any]) -> str:
    limit = MAX_EXPANDED_EXCERPT_CHARS if item.get("contextText") else MAX_EXCERPT_CHARS
    return plain(clusters.item_text(item)).strip()[:limit]


# O título editorial de cada fonte do catálogo oficial, para o texto do BOT. Os IDs antigos das conversas salvas
# chegam aqui pela migração (`fontes.LEGADO`).
SOURCE_DISPLAY_NAMES: dict[str, str] = {
    "ecwv": "Enciclopédia da Conscienciologia",
    "lo-tab": "Léxico de Ortopensatas",
    "lo-intro": "Léxico de Ortopensatas",
    "dac": "Dicionário de Argumentos da Conscienciologia",
    "projeciologia": "Projeciologia",
    "proj1986": "Projeciologia (1986)",
    "book-700-exp": "700 Experimentos da Conscienciologia",
    "tea": "200 Teáticas da Conscienciologia",
    "hsr": "Homo sapiens reurbanisatus",
    "hsp": "Homo sapiens pacificus",
    "tnp": "Manual da Tenepes",
    "prox": "Manual da Proéxis",
    "dupla": "Manual da Dupla Evolutiva",
    "tc": "Temas da Conscienciologia",
    "ccg": "Conscienciograma",
    "zf": "Zéfiro",
    "mini-arlindo": "Minitertúlias",
    "quest": "Questões das Minitertúlias",
}
_SHORT_CODES = frozenset({"ec", "ecwv", "lo", "dac", "proj", "hsr", "hsp", "tnp", "ccg"})


def _official(code: str) -> str:
    code = code.strip()
    return fontes.LEGADO.get(code, fontes.LEGADO.get(code.lower(), code.lower()))


def pretty_source_name(source: Any = "", index_id: Any = "") -> str:
    """Resolve códigos curtos de obra (ex.: `lo-tab`, `dac`, `ecwv`) para o título editorial legível."""
    idx = _official(str(index_id or ""))
    raw = str(source or "").strip()
    if idx in SOURCE_DISPLAY_NAMES:
        if not raw or raw.lower() in _SHORT_CODES or _official(raw) == idx:
            return SOURCE_DISPLAY_NAMES[idx]
    if _official(raw) in SOURCE_DISPLAY_NAMES:
        return SOURCE_DISPLAY_NAMES[_official(raw)]
    return raw or idx.upper()


def format_excerpts(excerpts: list[dict[str, Any]]) -> str:
    """Agrupa os trechos por obra (preservando a ordem de prioridade) para dar leitura mais contínua ao LLM."""
    if not excerpts:
        return ""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in excerpts:
        src = pretty_source_name(item.get("source"), item.get("indexId"))
        grouped.setdefault(src or "Corpus", []).append(item)
    blocks: list[str] = []
    for src, items in grouped.items():
        lines = [f"### {src}"] if len(grouped) > 1 else []
        for item in items:
            cid = item["id"]
            title = item.get("title") or ""
            crows = item.get("contextRows")
            span = f"§{crows[0]}–{crows[-1]}" if isinstance(crows, list) and len(crows) > 1 else ""
            meta = " · ".join(x for x in (src, title, span) if x)
            lines.append(f"[{cid}]" + (f" ({meta})" if meta else "") + f": {excerpt_text(item)}")
        blocks.append("\n\n".join(lines))
    return "\n\n".join(blocks)

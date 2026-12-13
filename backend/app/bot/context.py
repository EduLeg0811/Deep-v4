"""Montagem de contexto do Modo BOT sobre pesquisas salvas (Fase 1 — ADR 0001).

Lê exclusivamente pesquisas concluídas (`pipeline.load_saved`), remapeia citações `[T#]` de forma determinística
quando há mais de uma pesquisa anexada e recupera sob demanda os trechos mais pertinentes da Base Canônica.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any

import numpy as np

from .. import acepcao, clusters, hibrida, mainserver as ms, pipeline, schema
from ..catalogo import POR_ID
from ..citations import CITE_RE
from ..textutil import norm, plain

log = logging.getLogger("deepresearch.bot.context")

MAX_RESEARCHES = 5
MAX_STATIC_CHARS = 28_000
MAX_RETRIEVED_EXCERPTS = 18
MAX_EXCERPT_CHARS = 1_100
MAX_EXPANDED_EXCERPT_CHARS = 2_200
MAX_CORPUS_EXCERPTS = 200  # trechos de uma Busca Corpus anexada que o BOT pode ler (a base da conversa)
_STOPWORDS = frozenset({
    "a", "ao", "aos", "as", "com", "como", "da", "das", "de", "do", "dos", "e", "em", "entre", "essa", "esse",
    "esta", "este", "foi", "ha", "isso", "isto", "mais", "mas", "na", "nas", "no", "nos", "o", "os", "ou",
    "para", "pela", "pelo", "por", "qual", "quais", "que", "se", "sem", "ser", "sobre", "sao", "tem", "um", "uma",
})


@dataclass
class SessionContext:
    research_ids: list[str]
    terms: list[str]
    static_text: str
    citations: list[dict[str, Any]]
    by_id: dict[str, dict[str, Any]]
    canon_pool: list[dict[str, Any]]


def _remap_text(text: str, mapping: dict[str, str]) -> str:
    if not text or not mapping:
        return text

    def repl(match: re.Match[str]) -> str:
        raw_ids = re.findall(r"T?(\d+)", match.group(1))
        mapped = [mapping[f"T{n}"] for n in raw_ids if f"T{n}" in mapping]
        return f"[{', '.join(dict.fromkeys(mapped))}]" if mapped else ""

    return CITE_RE.sub(repl, text)


def _tokens(text: str) -> set[str]:
    return {w for w in norm(text).split() if len(w) >= 3 and w not in _STOPWORDS}


def _block_sections(bmap: dict[str, Any], label: str, id_map: dict[str, str]) -> list[str]:
    """Os blocos de conteúdo de um conceito ou da relação (`{bloco: Bloco}`), com os itens que têm apoio."""
    out: list[str] = []
    for bid, blk in bmap.items():
        if not isinstance(blk, dict) or "markdown" in blk:
            continue
        its = [it for it in blk.get("itens") or [] if isinstance(it, dict) and it.get("sustentacao") != "indisponivel"]
        if not its:
            continue
        bname = POR_ID[bid].nome if bid in POR_ID else str(blk.get("nome") or bid)
        blines = [f"- **{it.get('titulo') or ''}:** {_remap_text(str(it.get('texto') or ''), id_map)}"
                  for it in its[:10]]
        out.append(f"### {bname} ({label})\n" + "\n".join(blines))
    return out


def build_session_context(research_ids: list[str]) -> SessionContext:
    """Carrega 1..N pesquisas concluídas, unifica `[T#]` e monta o prefixo estruturado cacheável."""
    clean_ids = list(dict.fromkeys(r.strip() for r in research_ids if r and r.strip()))[:MAX_RESEARCHES]
    if not clean_ids:
        raise ValueError("Informe ao menos uma pesquisa concluída.")

    loaded: list[tuple[str, dict[str, Any]]] = []
    for rid in clean_ids:
        data = pipeline.load_saved(rid)
        if not data or data.get("status") != "done":
            raise ValueError(f"Pesquisa concluída não encontrada: {rid}")
        loaded.append((rid, data))

    multi = len(loaded) > 1
    next_num = 1
    citations: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}
    canon_pool: list[dict[str, Any]] = []
    terms: list[str] = []
    static_parts: list[str] = []

    for rid, data in loaded:
        term = str(data.get("term") or rid).strip()
        terms.append(term)
        res = data.get("result") or {}
        st = data.get("settings") or {}
        id_map: dict[str, str] = {}

        def register_entry(entry: dict[str, Any]) -> str | None:
            nonlocal next_num
            orig = str(entry.get("id") or "").strip()
            if not orig:
                return None
            if orig in id_map:
                return id_map[orig]
            new_id = orig if not multi else f"T{next_num}"
            while new_id in by_id:
                next_num += 1
                new_id = f"T{next_num}"
            next_num += 1
            id_map[orig] = new_id
            rec = {
                **entry,
                "id": new_id,
                "researchId": rid,
                "originalId": orig,
            }
            citations.append(rec)
            by_id[new_id] = rec
            return new_id

        # Registra a base canônica (incluindo partes e relação em consultas multi-conceito) e depois citações extras
        canon_containers = [res, *(res.get("parts") or []), res.get("relation") or {}]
        pool_start = len(canon_pool)
        for container in canon_containers:
            if not isinstance(container, dict):
                continue
            for item in (container.get("canon") or {}).get("items") or []:
                if not isinstance(item, dict) or not item.get("id"):
                    continue
                new_id = register_entry(item)
                if new_id and by_id[new_id] not in canon_pool:
                    canon_pool.append(by_id[new_id])
        for cit in res.get("citations") or []:
            if isinstance(cit, dict) and cit.get("id"):
                new_id = register_entry(cit)
                if new_id and by_id[new_id] not in canon_pool:
                    canon_pool.append(by_id[new_id])
        corpus = st.get("researchMode") == "corpus" and len(canon_pool) == pool_start
        if corpus:
            # a Busca Corpus não tem base canônica: o BOT lê os trechos da busca, léxica e semântica numa lista só
            # (a fusão da aba «Híbrida»), numerados só para a conversa
            for n, item in enumerate(hibrida.fuse(res)[:MAX_CORPUS_EXCERPTS], 1):
                if str(item.get("text") or "").strip():
                    new_id = register_entry({**item, "id": f"T{n}", "via": item["origin"]})
                    if new_id:
                        canon_pool.append(by_id[new_id])

        # Prefixo estático estruturado da pesquisa (síntese + blocos conferidos + relação/foco)
        lines: list[str] = [f"## Busca Corpus: {term}" if corpus else f"## Pesquisa: {term}"]
        if corpus:
            lines.append("Trechos encontrados pela busca nas obras, sem base canônica nem blocos; cite-os pelo [T#].")
        concept_names = [c_term for c_term, _ in schema.conceitos(res, term)]
        senses_lines = []
        for c_term in concept_names:
            chosen = acepcao.resolved_sense(c_term, st, main_term=term, result=res)
            if chosen:
                senses_lines.append(f"{c_term}: {chosen}" if len(concept_names) > 1 else chosen)
        if senses_lines:
            lines.append("Acepção estudada: " + "; ".join(senses_lines))
        sinteses = res.get("sinteses") or {}
        for concept, smap in sinteses.items():
            if not isinstance(smap, dict):
                continue
            txt = str((smap.get("sintese") or {}).get("texto") or "").strip()
            if txt:
                lines.append(f"### Síntese ({concept})\n{_remap_text(txt, id_map)}")
        blocos = res.get("blocos") or {}
        for concept, bmap in blocos.items():
            if isinstance(bmap, dict):
                lines.extend(_block_sections(bmap, concept, id_map))
        mods = res.get("modules") or {}
        focus_content = str((res.get("focus") or {}).get("content") or (mods.get("foco") or {}).get("content") or "").strip()
        if focus_content:
            lines.append(f"### Foco da pesquisa\n{_remap_text(focus_content[:2400], id_map)}")
        rel_obj = res.get("relation") or {}
        rel_blocos = rel_obj.get("blocos")
        if isinstance(rel_blocos, dict):
            lines.extend(_block_sections(rel_blocos, "relação entre os conceitos", id_map))
        # pesquisas de esquema anterior: a relação em texto corrido ou numa lista de blocos
        rel_content = str(rel_obj.get("content") or (mods.get("relacao") or {}).get("content") or "").strip()
        if not rel_content and isinstance(rel_blocos, list):
            rel_lines = []
            for rb in rel_blocos:
                if isinstance(rb, dict) and rb.get("texto"):
                    rtitle = str(rb.get("titulo") or "").strip()
                    rel_lines.append(f"- **{rtitle}:** {rb['texto']}" if rtitle else f"- {rb['texto']}")
            rel_content = "\n".join(rel_lines)
        if rel_content:
            lines.append(f"### Relação entre conceitos\n{_remap_text(rel_content[:2400], id_map)}")
        static_parts.append("\n\n".join(lines))

    static_text = "\n\n---\n\n".join(static_parts)[:MAX_STATIC_CHARS]
    return SessionContext(
        research_ids=clean_ids,
        terms=terms,
        static_text=static_text,
        citations=citations,
        by_id=by_id,
        canon_pool=canon_pool,
    )


def retrieve_excerpts(ctx: SessionContext, question: str, *, limit: int = MAX_RETRIEVED_EXCERPTS) -> list[dict[str, Any]]:
    """Seleciona os trechos mais pertinentes da Base Canônica anexada para a pergunta atual.
    Combina casamento lexical + similaridade vetorial (via `/api/semantic/vectors`, com fallback lexical puro)."""
    pool = [item for item in ctx.canon_pool if str(item.get("text") or "").strip()]
    if not pool:
        return []
    q_tokens = _tokens(question)

    # 1. Score lexical rápido (sempre disponível, inclusive offline)
    lex_scores: list[float] = []
    for item in pool:
        body = f"{item.get('title') or ''} {item.get('text') or ''}"
        it_tokens = _tokens(body)
        overlap = len(q_tokens & it_tokens) / max(1, len(q_tokens)) if q_tokens else 0.0
        bonus = 0.15 if item.get("pinned") else 0.0
        raw_rel = item.get("relevance")
        if raw_rel is None and isinstance(item.get("score"), (int, float)):
            raw_rel = float(item["score"]) / 10.0
        rel = float(raw_rel or 0.0) * 0.15
        lex_scores.append(overlap + bonus + rel)

    # 2. Enriquecimento vetorial opcional (custo zero nos parágrafos via ms.vectors + 1 embed da pergunta)
    sem_scores: list[float] = [0.0] * len(pool)
    refs = [(i, (str(it.get("indexId") or ""), int(it["row"])))
            for i, it in enumerate(pool) if it.get("indexId") and isinstance(it.get("row"), int)]
    if refs and question.strip():
        try:
            q_vec = ms.embed([question.strip()[:1200]])[0]
            q_norm = float(np.linalg.norm(q_vec))
            if q_norm > 0:
                q_unit = q_vec / q_norm
                p_vecs = ms.vectors([r for _, r in refs], row_base="lexical")
                for i, (src, row) in refs:
                    pv = p_vecs.get((str(src).lower(), int(row))) if isinstance(p_vecs, dict) else None
                    if pv is not None:
                        p_norm = float(np.linalg.norm(pv))
                        if p_norm > 0:
                            sem_scores[i] = max(0.0, float(np.dot(q_unit, pv / p_norm)))
        except Exception:  # noqa: BLE001 — offline ou sem índice: segue com score lexical
            log.debug("Recuperação vetorial do BOT indisponível; usando ranqueamento lexical", exc_info=True)

    has_sem = any(s > 0 for s in sem_scores)
    ranked = sorted(
        range(len(pool)),
        key=lambda i: -(0.6 * sem_scores[i] + 0.4 * lex_scores[i]) if has_sem else -lex_scores[i],
    )
    return [pool[i] for i in ranked[:limit]]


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

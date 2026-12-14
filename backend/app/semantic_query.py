"""Motor unificado de consulta semântica (Deep Research, Busca Corpus, Vitrines independentes e Termos raros).

Resolve estruturalmente o problema de neologismos e termos técnicos fora do vocabulário comum do modelo de embeddings
(ex.: «Paraprocedência» vetorizada isoladamente puxando sub-tokens como «procedimento», «precedente», «preceito»),
SEM depender da existência de verbete homônimo nem de glossário:

1. **Centróide real do corpus (Rocchio / Pseudo-Relevance Feedback)**:
   Usa os vetores pré-computados (`/api/semantic/vectors`, custo zero de OpenAI) dos parágrafos literais mais
   representativos em que o termo realmente ocorre nas obras. Funciona para qualquer termo presente no corpus,
   com ou sem verbete/glossário.
2. **Contexto declarativo (complementar, nunca obrigatório)**:
   Reúne acepção da Porteira, explicação/nuance do pesquisador, intenção do plano e, quando disponíveis,
   glossário/Definologia. Quando presente, gera embedding contextual conjunto (`«Termo: contexto»`) para que o
   sentido real domine sobre ruído morfológico de sub-tokens.
3. **Âncora textual de sentido para a Decisions API**:
   Fornece o `sense_input(term, anchor)` tanto para o Deep Research quanto para a Busca Corpus e Vitrines: se não
   houver definição/acepção declarada, ancora nos 2 parágrafos literais mais claros do próprio corpus com o termo.
"""
from __future__ import annotations

import logging
from typing import Any

import numpy as np

from . import corpus_gate, mainserver as ms
from .rerank import sense_input
from .textutil import plain

log = logging.getLogger("deepresearch.semantic_query")

CENTROID_REFS_MAX = 6   # parágrafos literais usados para formar o centróide real do termo no corpus
ANCHOR_SNIPPETS_MAX = 2 # parágrafos literais usados como âncora textual quando não há definição/acepção
ANCHOR_CHARS = 380


def homonymous_verbete(term: str) -> dict[str, Any] | None:
    """O verbete homônimo da Enciclopédia, lido pela Porteira (leitura da língua, ADR 0001, emenda de 06/12/2026):
    dá candidatos a sinônimo e a definição-âncora do sentido; nunca vira trecho de card, tela ou citação."""
    return corpus_gate.lingua.verbete_full(term)


def sinonimia_page(cursor: str = "") -> dict[str, Any]:
    """Uma página dos parágrafos de **Sinonímia** do corpus, na ordem das obras, lida pela Porteira para candidatos a
    sinônimo (leitura da língua, ADR 0001): devolve formas, nunca trecho de card, tela ou citação."""
    return corpus_gate.lingua.occurrences_ordered("Sinonímia", [], [], page_size=200, cursor=cursor, timeout=12)


def _unit(vec: np.ndarray) -> np.ndarray | None:
    arr = np.asarray(vec, dtype=np.float32)
    norm = float(np.linalg.norm(arr))
    if not np.isfinite(norm) or norm <= 0:
        return None
    return arr / norm


def corpus_centroid(
    term: str,
    sources: list[str],
    *,
    lex_refs: list[tuple[str, int]] | None = None,
    max_refs: int = CENTROID_REFS_MAX,
) -> tuple[np.ndarray | None, list[str]]:
    """Calcula o centróide vetorial normalizado do termo diretamente a partir dos parágrafos literais onde ele ocorre
    no corpus (via `/api/semantic/vectors`, sem custo de embedding), e devolve também até `ANCHOR_SNIPPETS_MAX`
    trechos literais para ancorar a Decisions API quando o termo não tem verbete nem glossário."""
    refs: list[tuple[str, int]] = []
    snippets: list[str] = []
    seen_refs: set[tuple[str, int]] = set()

    for src, row in (lex_refs or []):
        if src and isinstance(row, int) and row > 0:
            key = (str(src).lower(), row)
            if key not in seen_refs:
                seen_refs.add(key)
                refs.append(key)
                if len(refs) >= max_refs:
                    break

    if len(refs) < max_refs:
        try:
            rows = corpus_gate.lingua.occurrences_multi(term, sources, max(12, max_refs * 3), "bm25").get("results") or []
        except Exception:  # noqa: BLE001
            rows = []
        for r in rows:
            txt = plain(str(r.get("text") or "")).strip()
            if len(txt) >= 50 and len(snippets) < ANCHOR_SNIPPETS_MAX:
                snippets.append(txt[:ANCHOR_CHARS])
            src = str(r.get("sourceId") or r.get("indexId") or r.get("source") or "").lower()
            raw_row = r.get("row")
            row_num = int(str(raw_row).split(":")[0]) if raw_row is not None and str(raw_row).split(":")[0].isdigit() else 0
            if src and row_num > 0:
                key = (src, row_num)
                if key not in seen_refs:
                    seen_refs.add(key)
                    refs.append(key)
                    if len(refs) >= max_refs:
                        break

    if not refs:
        return None, snippets

    try:
        got = ms.vectors(refs, row_base="lexical")
    except Exception:  # noqa: BLE001
        log.debug("Vetores pré-computados indisponíveis para centróide de %r", term, exc_info=True)
        return None, snippets

    vecs = [u for ref in refs if (v := got.get(ref)) is not None and (u := _unit(v)) is not None]
    if not vecs:
        return None, snippets
    centroid = _unit(np.mean(np.stack(vecs), axis=0))
    return centroid, snippets


def build_semantic_query(
    query: str,
    term: str,
    sources: list[str],
    *,
    acepcao: str = "",
    user_sense: str = "",
    plan_intent: str = "",
    glossary_text: str = "",
    definologia_text: str = "",
    lex_refs: list[tuple[str, int]] | None = None,
    use_corpus_centroid: bool = True,
) -> dict[str, Any]:
    """Constrói de forma unificada:
    - `vector`: vetor normalizado pronto para `corpus_gate.lingua.semantic_overview(..., vector=...)` (ou `None` se tudo falhar);
    - `contextSources`: fontes efetivamente usadas na composição do vetor (para auditoria/telemetria);
    - `anchorText`: texto de referência para `sense_input(term, anchorText)` na triagem Decisions API."""
    parts: list[tuple[str, str]] = [
        ("acepção", plain(acepcao).strip()),
        ("explicação do pesquisador", plain(user_sense).strip()),
        ("intenção da consulta", plain(plan_intent).strip()),
        ("glossário", plain(glossary_text).strip()[:1600]),
        ("definologia", plain(definologia_text).strip()[:1200]),
    ]
    declared = [(label, val) for label, val in parts if val]
    decl_text = " — ".join(val for _, val in declared)

    centroid: np.ndarray | None = None
    corpus_snips: list[str] = []
    if use_corpus_centroid and term.strip():
        centroid, corpus_snips = corpus_centroid(term, sources, lex_refs=lex_refs)

    ctx_sources: list[str] = []
    vec: np.ndarray | None = None
    # Sem índice semântico no MainServer o vetor não teria onde buscar: nenhum embedding é pedido para ele.
    available = ms.semantic_available()

    if not available:
        centroid, decl_text = None, ""
    if centroid is not None and decl_text:
        try:
            ctx_embed = _unit(ms.embed([f"{query}: {decl_text[:1400]}"])[0])
            if ctx_embed is not None and ctx_embed.shape == centroid.shape:
                vec = _unit(0.55 * centroid + 0.45 * ctx_embed)
                ctx_sources = ["centróide do corpus", *(label for label, _ in declared)]
        except Exception:  # noqa: BLE001
            log.warning("Embedding contextual indisponível para %r; usando centróide do corpus", query, exc_info=True)
    if vec is None and centroid is not None:
        try:
            q_embed = _unit(ms.embed([query])[0])
            if q_embed is not None and q_embed.shape == centroid.shape:
                vec = _unit(0.75 * centroid + 0.25 * q_embed)
            else:
                vec = centroid
        except Exception:  # noqa: BLE001
            vec = centroid
        ctx_sources = ["centróide do corpus"]
    elif vec is None and decl_text:
        try:
            q_raw, c_raw = ms.embed([query, f"{query}: {decl_text[:1600]}"])
            q_u, c_u = _unit(q_raw), _unit(c_raw)
            if q_u is not None and c_u is not None:
                vec = _unit(0.35 * q_u + 0.65 * c_u)
                ctx_sources = [label for label, _ in declared]
        except Exception:  # noqa: BLE001
            log.warning("Vetor composto declarativo indisponível para %r; usando consulta direta", query, exc_info=True)

    # Âncora textual para a triagem leve da Decisions API (nunca depende de verbete ou glossário)
    anchor_parts = [val for _, val in declared[:3]]
    if not anchor_parts and declared:
        anchor_parts = [declared[0][1]]
    if not anchor_parts and corpus_snips:
        anchor_parts = corpus_snips[:ANCHOR_SNIPPETS_MAX]
    anchor_text = " | ".join(anchor_parts)[:1400]

    return {
        "vector": vec,
        **({} if available else {"semanticUnavailable": True}),
        "contextSources": ctx_sources,
        "anchorText": anchor_text,
        "rateInput": sense_input(term, anchor_text) if term.strip() else "",
    }

"""Orquestração de turno do Modo BOT (Fase 1 — pesquisas salvas)."""
from __future__ import annotations

import logging
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any

from .. import citations as cit_mod, mainserver as ms
from ..config import DEFAULTS, effort_for, role_model, usage_cost
from .context import SessionContext, build_session_context, format_excerpts, retrieve_excerpts
from .mini_funnel import run_mini_funnel
from .ontology import query_ontology
from .prompts import BotStyle, build_system
from .store import store as chat_store

log = logging.getLogger("deepresearch.bot.engine")

HISTORY_WINDOW = 8  # últimos N turnos (user+assistant) enviados no prompt


def _resolve_model(session: dict[str, Any], *, route: str = "analitica", explicit_model: str | None = None) -> tuple[str, str]:
    if explicit_model:
        model = explicit_model
    elif route == "simples" and not session.get("model"):
        model, _ = role_model({}, "rapido")
    else:
        default_model, _ = role_model({}, "raciocinio")
        model = str(session.get("model") or default_model or DEFAULTS["reasoningModel"])
    default_effort = "low" if route == "simples" else (role_model({}, "raciocinio")[1] or "low")
    effort = effort_for(model, str(session.get("effort") or default_effort))
    return model, effort


def _merge_live_citations(
    existing: list[dict[str, Any]],
    by_id: dict[str, dict[str, Any]],
    incoming: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Incorpora trechos ao vivo do Mini-Funil na tabela de citações da sessão com IDs [T#] estáveis."""
    by_loc: dict[tuple[str, str], str] = {}
    max_num = 0
    for cid, rec in by_id.items():
        if cid.startswith("T") and cid[1:].isdigit():
            max_num = max(max_num, int(cid[1:]))
        idx = str(rec.get("indexId") or "").lower()
        row = rec.get("row")
        if idx and row is not None:
            by_loc[(idx, str(row))] = cid

    updated_live = list(existing)
    turn_excerpts: list[dict[str, Any]] = []
    for item in incoming:
        idx = str(item.get("indexId") or "").lower()
        row = item.get("row")
        loc = (idx, str(row)) if idx and row is not None else None
        if loc and loc in by_loc:
            existing_rec = by_id[by_loc[loc]]
            if item.get("contextText") and not existing_rec.get("contextText"):
                existing_rec["contextText"] = item["contextText"]
                if item.get("contextRows"):
                    existing_rec["contextRows"] = item["contextRows"]
                if item.get("leadRow") is not None:
                    existing_rec["leadRow"] = item["leadRow"]
            turn_excerpts.append(existing_rec)
            continue
        max_num += 1
        cid = f"T{max_num}"
        rec = {**item, "id": cid}
        by_id[cid] = rec
        if loc:
            by_loc[loc] = cid
        updated_live.append(rec)
        turn_excerpts.append(rec)
    return updated_live, turn_excerpts


def _history_block(messages: list[dict[str, Any]]) -> str:
    tail = messages[-(HISTORY_WINDOW * 2):]
    if not tail:
        return ""
    lines = []
    for m in tail:
        role = "Usuário" if m.get("role") == "user" else "Assistente"
        lines.append(f"{role}: {str(m.get('content') or '').strip()}")
    return "HISTÓRICO RECENTE DA CONVERSA:\n" + "\n\n".join(lines) + "\n\n---\n\n"


def run_turn(
    chat_id: str,
    question: str,
    *,
    style: BotStyle | None = None,
    model: str | None = None,
    effort: str | None = None,
    on_status: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Executa um turno completo sobre a sessão: recupera trechos canônicos, chama LLM com cache,
    verifica `[T#]` contra o `CitationBank` da sessão e persiste atomicamente."""
    st_store = chat_store()
    session = st_store.read(chat_id)
    if session is None:
        raise KeyError(chat_id)

    q = question.strip()
    if not q:
        raise ValueError("A pergunta não pode estar vazia.")

    if style:
        session["style"] = style
    if model:
        session["model"] = model
    if effort:
        session["effort"] = effort

    active_style: BotStyle = session.get("style") or "analitico"
    research_ids = session.get("researchIds") or []
    mode = session.get("mode") or ("research" if research_ids else "open")
    prior_messages = session.get("messages") or []

    t0 = time.perf_counter()
    by_id: dict[str, dict[str, Any]] = {}
    static_text = ""
    terms = list(session.get("terms") or [])
    excerpts: list[dict[str, Any]] = []
    glossary_notes: list[str] = []
    route = "pesquisa"
    concepts: list[str] = []
    low_coverage = False
    candidates_before = 0
    continuity_expanded = 0
    sources_used: list[str] = list(session.get("sources") or [])
    live_citations: list[dict[str, Any]] = list(session.get("liveCitations") or [])

    if research_ids:
        if on_status:
            on_status("Carregando base canônica das pesquisas anexadas…")
        ctx: SessionContext = build_session_context(research_ids)
        by_id.update(ctx.by_id)
        static_text = ctx.static_text
        terms = ctx.terms
        if on_status:
            on_status("Selecionando os trechos mais pertinentes da Base Canônica…")
        excerpts = retrieve_excerpts(ctx, q)

    for rec in live_citations:
        if isinstance(rec, dict) and rec.get("id"):
            by_id.setdefault(str(rec["id"]), rec)

    if mode == "open" or not research_ids:
        if on_status:
            on_status("Lendo consulta, expandindo continuidade e filtrando relevância…")
        mf = run_mini_funnel(q, session.get("sources") or None, has_history=bool(prior_messages))
        route = mf["route"]
        concepts = mf["concepts"]
        glossary_notes = mf["glossary"]
        low_coverage = bool(mf.get("lowCoverage"))
        candidates_before = int(mf.get("candidatesBeforeFilter") or 0)
        continuity_expanded = int(mf.get("continuityExpanded") or 0)
        sources_used = list(mf.get("sourcesUsed") or sources_used)
        onto = query_ontology(concepts) if route != "followup" and concepts else {"summary": "", "excerpts": []}
        if onto["summary"]:
            static_text = (static_text + "\n\n---\nONTOLOGIA VIVA (PESQUISAS ANTERIORES AUDITADAS):\n" + onto["summary"]).strip()
        live_citations, live_turn = _merge_live_citations(live_citations, by_id, [*onto["excerpts"], *mf["excerpts"]])
        if route != "followup":
            excerpts = [*excerpts, *live_turn]
            low_coverage = low_coverage and len(excerpts) < 3
        elif not excerpts and live_citations:
            excerpts = live_citations[-12:]
        if concepts and not terms:
            terms = concepts[:3]

    use_model, use_effort = _resolve_model(session, route=route, explicit_model=model)
    valid_ids = set(by_id.keys())

    system = build_system(active_style, static_text, mode=mode)
    prior = _history_block(prior_messages)
    gloss_block = ("GLOSSÁRIO DO CORPUS:\n" + "\n".join(glossary_notes) + "\n\n") if glossary_notes else ""
    coverage_block = ""
    if low_coverage:
        obras_txt = ", ".join(s.upper() for s in sources_used) if sources_used else "selecionadas"
        coverage_block = (
            f"AVISO DE COBERTURA DO ESCOPO: a busca estrita nas obras selecionadas ({obras_txt}) retornou "
            f"apenas {len(excerpts)} trecho(s) diretamente relevante(s). NÃO invente conteúdo fora dos trechos; "
            "explique claramente o que os trechos disponíveis mostram e sinalize ao usuário que o escopo atual "
            "trouxe poucos elementos.\n\n"
        )
    user_prompt = (
        f"{prior}{gloss_block}{coverage_block}TRECHOS DA BASE CANÔNICA SELECIONADOS PARA ESTA PERGUNTA:\n"
        f"{format_excerpts(excerpts) or '(nenhum trecho adicional)'}\n\n"
        f"PERGUNTA DO USUÁRIO:\n{q}"
    )

    if on_status:
        on_status(f"Redigindo resposta com {len(excerpts)} trechos selecionados…")
    trace: list[dict[str, Any]] = ms.LocalTrace("bot")
    raw = ms.llm(
        system,
        user_prompt,
        model=use_model,
        effort=use_effort,
        verbosity="medium",
        rag=False,
        trace=trace,
        cache="use",
    )

    if on_status:
        on_status("Conferindo citações [T#]…")
    verified_text, cited_ids, removed_count = cit_mod.verify(str(raw or "").strip(), valid_ids)
    final_text = cit_mod.normalize_cite_punctuation(verified_text)

    tok = {k: sum(int(t.get(k) or 0) for t in trace)
           for k in ("inputTokens", "cachedTokens", "cacheWriteTokens", "outputTokens")}
    cost = round(usage_cost(use_model, tok), 6)
    ms_elapsed = round((time.perf_counter() - t0) * 1000)

    now = datetime.now().isoformat(timespec="seconds")
    user_msg = {"role": "user", "content": q, "at": now}
    assistant_msg = {
        "role": "assistant",
        "content": final_text,
        "at": now,
        "style": active_style,
        "route": route,
        "concepts": concepts,
        "model": use_model,
        "effort": use_effort,
        "citations": cited_ids,
        "removedCitations": removed_count,
        "retrievedCount": len(excerpts),
        "retrievedIds": [e["id"] for e in excerpts],
        "lowCoverage": low_coverage,
        "sourcesUsed": sources_used,
        "candidatesBeforeFilter": candidates_before,
        "continuityExpanded": continuity_expanded,
        "ms": ms_elapsed,
        "costUsd": cost,
        "tokens": tok,
    }

    messages = [*prior_messages, user_msg, assistant_msg]
    if session.get("title") in (None, "", "Nova conversa", "Conversa aberta"):
        session["title"] = q[:72] + ("…" if len(q) > 72 else "")
    session["mode"] = mode
    session["messages"] = messages
    session["terms"] = terms
    if live_citations:
        session["liveCitations"] = live_citations[-120:]
    session["totalCost"] = round(float(session.get("totalCost") or 0.0) + cost, 6)
    saved = st_store.save(chat_id, session)

    used_ids = set(cited_ids) | {cid for m in messages for cid in (m.get("citations") or [])}
    exported_cits = [by_id[cid] for cid in sorted(used_ids, key=lambda x: int(x[1:]) if x[1:].isdigit() else 9999)
                     if cid in by_id]

    return {
        "session": saved,
        "message": assistant_msg,
        "citations": exported_cits,
    }

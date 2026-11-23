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
from .prompts import BotStyle, build_system
from .store import store as chat_store

log = logging.getLogger("deepresearch.bot.engine")

HISTORY_WINDOW = 8  # últimos N turnos (user+assistant) enviados no prompt


def _resolve_model(session: dict[str, Any]) -> tuple[str, str]:
    default_model, default_effort = role_model({}, "raciocinio")
    model = str(session.get("model") or default_model or DEFAULTS["reasoningModel"])
    effort = effort_for(model, str(session.get("effort") or default_effort or "low"))
    return model, effort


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
    use_model, use_effort = _resolve_model(session)

    t0 = time.perf_counter()
    if on_status:
        on_status("Carregando base canônica das pesquisas anexadas…")
    ctx: SessionContext = build_session_context(session.get("researchIds") or [])

    if on_status:
        on_status("Selecionando os trechos mais pertinentes da Base Canônica…")
    excerpts = retrieve_excerpts(ctx, q)
    valid_ids = set(ctx.by_id.keys())

    system = build_system(active_style, ctx.static_text)
    prior = _history_block(session.get("messages") or [])
    user_prompt = (
        f"{prior}TRECHOS DA BASE CANÔNICA SELECIONADOS PARA ESTA PERGUNTA:\n"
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
        "model": use_model,
        "effort": use_effort,
        "citations": cited_ids,
        "removedCitations": removed_count,
        "retrievedCount": len(excerpts),
        "retrievedIds": [e["id"] for e in excerpts],
        "ms": ms_elapsed,
        "costUsd": cost,
        "tokens": tok,
    }

    messages = [*(session.get("messages") or []), user_msg, assistant_msg]
    if session.get("title") in (None, "", "Nova conversa"):
        session["title"] = q[:72] + ("…" if len(q) > 72 else "")
    session["messages"] = messages
    session["terms"] = ctx.terms
    session["totalCost"] = round(float(session.get("totalCost") or 0.0) + cost, 6)
    saved = st_store.save(chat_id, session)

    # Devolve só as citações usadas (ou recuperadas) na sessão para o CitationPane
    used_ids = set(cited_ids) | {cid for m in messages for cid in (m.get("citations") or [])}
    exported_cits = [ctx.by_id[cid] for cid in sorted(used_ids, key=lambda x: int(x[1:]) if x[1:].isdigit() else 9999)
                     if cid in ctx.by_id]

    return {
        "session": saved,
        "message": assistant_msg,
        "citations": exported_cits,
    }

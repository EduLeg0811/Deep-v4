"""Orquestração de turno do Modo BOT (Fase 1 — pesquisas salvas)."""
from __future__ import annotations

import logging
import time
from collections import Counter
from collections.abc import Callable
from datetime import datetime
from hashlib import sha256
from typing import Any

from .. import acepcao, citations as cit_mod, evidence, mainserver as ms
from ..config import DEFAULTS, effort_for, role_model, usage_cost
from .context import SessionContext, build_session_context, excerpt_text, format_excerpts, retrieve_excerpts
from .editorial import passage_key
from .mini_funnel import run_mini_funnel
from .ontology import SchemaMismatch, query_ontology
from .prompts import BotStyle, build_system
from .store import chat_lock, store as chat_store

log = logging.getLogger("deepresearch.bot.engine")

HISTORY_WINDOW = 8  # últimos N turnos (user+assistant) enviados no prompt


def in_scope(item: dict[str, Any], sources: set[str]) -> bool:
    return str(item.get("indexId") or "").strip().lower() in sources


def _location(rec: dict[str, Any]) -> tuple[str, str, str, str] | None:
    index = str(rec.get("indexId") or "").lower()
    row = rec.get("row")
    if index and row is not None:
        return index, str(row), str(rec.get("corpusRevision") or ""), excerpt_text(rec)
    return None


def _resolve_model(session: dict[str, Any], *, route: str = "analitica", explicit_model: str | None = None) -> tuple[str, str]:
    if explicit_model:
        model = explicit_model
    elif route == "simples" and not session.get("model"):
        model, _ = role_model({}, "secoes")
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
    by_loc = {}
    max_num = 0
    for cid, rec in by_id.items():
        if cid.startswith("T") and cid[1:].isdigit():
            max_num = max(max_num, int(cid[1:]))
        if loc := _location(rec):
            by_loc[loc] = cid

    updated_live = list(existing)
    turn_excerpts: list[dict[str, Any]] = []
    for item in incoming:
        loc = _location(item)
        if loc and loc in by_loc:
            turn_excerpts.append(by_id[by_loc[loc]])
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
    attempts: list[dict[str, Any]] = []
    with chat_lock(chat_id), ms.capture_attempts(attempts):
        return _run_turn(chat_id, question, style=style, model=model, effort=effort, on_status=on_status,
                         attempts=attempts)


def _run_turn(
    chat_id: str, question: str, *, style: BotStyle | None, model: str | None, effort: str | None,
    on_status: Callable[[str], None] | None,
    attempts: list[dict[str, Any]],
) -> dict[str, Any]:
    """Recupera trechos, redige, verifica sustentação e persiste o turno."""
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
    route = "pesquisa"
    concepts: list[str] = []
    low_coverage = False
    candidates_before = 0
    continuity_expanded = 0
    sources_used: list[str] = list(session.get("sources") or [])
    is_open = mode == "open" or not research_ids
    scope_st = {"sources": sources_used} if sources_used else {}
    allowed = set(acepcao.resolve_scope(scope_st, default_sources=list(DEFAULTS["sources"]))["sources"])
    live_citations: list[dict[str, Any]] = list(session.get("liveCitations") or [])

    if research_ids:
        if on_status:
            on_status("Carregando base canônica das pesquisas anexadas…")
        ctx: SessionContext = build_session_context(research_ids)
        by_id.update(ctx.by_id)
        if is_open:
            ctx.canon_pool = [item for item in ctx.canon_pool if in_scope(item, allowed)]
        else:
            static_text = ctx.static_text
        terms = ctx.terms
        if on_status:
            on_status("Selecionando os trechos mais pertinentes da Base Canônica…")
        excerpts = retrieve_excerpts(ctx, q)

    for rec in live_citations:
        if isinstance(rec, dict) and rec.get("id"):
            by_id.setdefault(str(rec["id"]), rec)

    if is_open:
        if on_status:
            on_status("Lendo consulta, expandindo continuidade e filtrando relevância…")
        mf = run_mini_funnel(q, session.get("sources") or None, has_history=bool(prior_messages))
        route = mf["route"]
        concepts = mf["concepts"]
        low_coverage = bool(mf.get("lowCoverage"))
        candidates_before = int(mf.get("candidatesBeforeFilter") or 0)
        continuity_expanded = int(mf.get("continuityExpanded") or 0)
        sources_used = list(mf.get("sourcesUsed", sources_used))
        onto: dict[str, Any] = {"assertions": [], "excerpts": []}
        if route != "followup" and concepts:
            try:
                onto = query_ontology(concepts, sources=sorted(allowed), acepcao=session.get("acepcao"))
            except SchemaMismatch:
                log.info("Memória em esquema anterior; usando a recuperação ao vivo.")
        incoming = [item for item in [*onto["excerpts"], *mf["excerpts"]] if in_scope(item, allowed)]
        live_citations, live_turn = _merge_live_citations(live_citations, by_id, incoming)
        shown_ids = {_location(rec): rec["id"] for rec in live_turn}
        notes = []
        for item in onto["assertions"]:
            refs = [shown_ids.get(_location(rec)) for rec in item["evidence"]]
            if all(refs):
                notes.append(f"- **{item['term']} ({item['acepcao']})**: {item['text']} [{', '.join(refs)}]")
        if notes:
            static_text = "ONTOLOGIA VIVA (ITENS CONFERIDOS DE PESQUISAS ANTERIORES):\n" + "\n".join(notes)
        if route != "followup":
            excerpts = [*excerpts, *live_turn]
            low_coverage = low_coverage and len(excerpts) < 3
        elif not excerpts and live_citations:
            excerpts = [rec for rec in live_citations if in_scope(rec, allowed)][-12:]
        if concepts and not terms:
            terms = concepts[:3]

    use_model, use_effort = _resolve_model(session, route=route, explicit_model=model)
    excerpts = list({rec["id"]: rec for rec in excerpts if excerpt_text(rec)}.values())
    presented = {rec["id"]: excerpt_text(rec) for rec in excerpts}

    system = build_system(active_style, static_text, mode=mode)
    scoped_ids = {cid for cid, rec in by_id.items() if not is_open or in_scope(rec, allowed)}
    prior = _history_block([m for m in prior_messages if not is_open or m.get("role") == "user"
                            or (m.get("evidenceState") in ("respondida", "parcial")
                                and set(m.get("citations") or []) <= scoped_ids)])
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
        f"{prior}{coverage_block}TRECHOS DA BASE CANÔNICA SELECIONADOS PARA ESTA PERGUNTA:\n"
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
    draft = str(raw or "").strip()
    _, _, removed_count = cit_mod.verify(draft, set(presented))
    units = [fragment for fragment in evidence.split_claims(draft) if fragment.strip()]
    checks = evidence.check_texts([(fragment, list(presented)) for fragment in units], presented,
                                  stage="bot.sustentacao")
    evidence_state = evidence.publication_state(checks)
    published = []
    claims: Counter[str] = Counter()
    for checked in checks:
        claims.update(checked["claims"])
        if checked["text"]:
            claim = cit_mod.normalize_cite_punctuation(checked["text"])
            refs = checked["citations"]
            identity = (cit_mod.CITE_RE.sub("", claim).strip(), sorted(passage_key(by_id[ref]) for ref in refs))
            published.append({"id": sha256(repr(identity).encode()).hexdigest()[:24], "text": claim, "citations": refs})
    cited_ids = list(dict.fromkeys(ref for claim in published for ref in claim["citations"]))
    final_text = " ".join(claim["text"] for claim in published)
    notices = {
        "parcial": "A verificação confirmou apenas parte da resposta.",
        "indisponivel": "A verificação de sustentação está indisponível para esta resposta.",
        "insuficiente": "Os trechos examinados não sustentam uma resposta para esta pergunta.",
    }
    if evidence_state in notices:
        final_text = "\n\n".join(filter(None, (final_text, notices[evidence_state])))

    tok = {k: sum(int(t.get(k) or 0) for t in trace)
           for k in ("inputTokens", "cachedTokens", "cacheWriteTokens", "outputTokens")}
    paid = [row for row in attempts if row["status"] == "paid" and row.get("model")]
    cost = round(sum(usage_cost(row["model"], row, one_call=True) for row in paid), 6) if paid else round(
        usage_cost(use_model, tok), 6)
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
        "evidenceState": evidence_state,
        "evidenceClaims": dict(claims),
        "publishedClaims": published,
        "responseVersion": "bot/2",
        "acepcoes": list(dict.fromkeys(item["acepcao"] for item in onto["assertions"])) if is_open else [],
        "retrievedCount": len(excerpts),
        "retrievedIds": [e["id"] for e in excerpts],
        "lowCoverage": low_coverage,
        "sourcesUsed": sources_used,
        "candidatesBeforeFilter": candidates_before,
        "continuityExpanded": continuity_expanded,
        "ms": ms_elapsed,
        "costUsd": cost,
        "calls": sum(row["status"] == "started" for row in attempts),
        "tokens": tok,
    }

    messages = [*prior_messages, user_msg, assistant_msg]
    if session.get("title") in (None, "", "Nova conversa", "Conversa aberta"):
        session["title"] = q[:72] + ("…" if len(q) > 72 else "")
    session["mode"] = mode
    session["messages"] = messages
    session["terms"] = terms
    used_ids = {cid for m in messages for cid in (m.get("citations") or [])}
    if live_citations:
        older = [rec for rec in live_citations[:-120] if rec.get("id") in used_ids]
        session["liveCitations"] = [*older, *live_citations[-120:]]
    session["totalCost"] = round(float(session.get("totalCost") or 0.0) + cost, 6)
    saved = st_store.save(chat_id, session)

    exported_cits = [by_id[cid] for cid in sorted(used_ids, key=lambda x: int(x[1:]) if x[1:].isdigit() else 9999)
                     if cid in scoped_ids or cid in presented]

    return {
        "session": saved,
        "message": assistant_msg,
        "citations": exported_cits,
    }

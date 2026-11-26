"""Orquestração de turno do Modo BOT (Fase 1 — pesquisas salvas)."""
from __future__ import annotations

import logging
import re
import time
from collections import Counter
from collections.abc import Callable
from datetime import datetime
from hashlib import sha256
from typing import Any

from .. import acepcao, citations as cit_mod, evidence, mainserver as ms
from ..config import DEFAULTS, effort_for, role_model, usage_cost
from .context import SessionContext, build_session_context, excerpt_text, format_excerpts, pretty_source_name, retrieve_excerpts
from .editorial import passage_key
from .mini_funnel import BOT_DEFAULT_SOURCES, run_mini_funnel
from .ontology import SchemaMismatch, query_ontology
from .prompts import BotStyle, build_system
from .store import chat_lock, store as chat_store

log = logging.getLogger("deepresearch.bot.engine")

HISTORY_WINDOW = 8  # últimos N turnos (user+assistant) enviados no prompt


_HEADING_RE = re.compile(r"^\s*#{1,6}\s+\S")
_LIST_PREFIX_RE = re.compile(r"^(\s*(?:[-*•]|\d+[.)])\s+)(.*)$")


def _presented_text(rec: dict[str, Any]) -> str:
    """Inclui obra legível e verbete/título no texto enviado à conferência para que citar a fonte na prosa não seja penalizado."""
    body = excerpt_text(rec)
    if not body:
        return ""
    src = pretty_source_name(rec.get("source"), rec.get("indexId"))
    title = str(rec.get("title") or "").strip()
    header = " · ".join(x for x in (src, title) if x)
    return f"({header}) {body}" if header else body


def _verify_bot_draft(
    draft: str,
    presented: dict[str, str],
    by_id: dict[str, dict[str, Any]],
) -> tuple[str, list[dict[str, Any]], list[str], str, Counter[str], int]:
    """Verifica afirmações citadas preservando parágrafos, subtítulos Markdown, listas e fluidez editorial.

    - Remove citações [T#] inexistentes em todo o texto.
    - Avalia afirmações com [T#] em conjunto (`joint=True`) contra os trechos (incluindo obra e título).
    - Remove afirmações com `contradicao` comprovada ou sem evidência alguma nas citações apontadas.
    - Preserva subtítulos, estrutura Markdown, perguntas de autopesquisa e frases com apoio integral/parcial/incerto,
      evitando amputação que deixa pronomes órfãos.
    """
    _, _, removed_count = cit_mod.verify(draft, set(presented))
    lines = draft.splitlines()
    # Estrutura: cada linha vira ("raw", text) ou ("sentences", prefix, [frases])
    parsed: list[tuple[str, Any]] = []
    factual_jobs: list[tuple[int, int, str, list[str]]] = []
    verdicts_by_pos: dict[tuple[int, int], tuple[str, str, list[str]]] = {}
    claims: Counter[str] = Counter()
    removed_factual = 0
    had_factual = False

    for line_idx, raw_line in enumerate(lines):
        stripped = raw_line.strip()
        if not stripped or _HEADING_RE.match(raw_line) or stripped in ("---", "***"):
            clean_raw, _, _ = cit_mod.verify(raw_line, set(presented))
            parsed.append(("raw", clean_raw))
            continue
        m_list = _LIST_PREFIX_RE.match(raw_line)
        prefix, body = (m_list.group(1), m_list.group(2)) if m_list else ("", raw_line)
        raw_sents = [s for s in evidence.split_claims(body) if s.strip()]
        sents: list[str] = []
        for sent_idx, raw_sent in enumerate(raw_sents):
            had_cites = bool(cit_mod.CITE_RE.search(raw_sent))
            clean_sent, explicit, _ = cit_mod.verify(raw_sent, set(presented))
            clean_sent = clean_sent.strip()
            sents.append(clean_sent)
            if explicit:
                had_factual = True
                factual_jobs.append((line_idx, sent_idx, clean_sent, explicit))
            elif had_cites:
                # Frase ancorada exclusivamente em [T#] inexistente (ex.: [T999]): nunca passa como texto livre!
                if clean_sent:
                    had_factual = True
                    removed_factual += 1
                    claims["sem_evidencia"] += 1
                verdicts_by_pos[(line_idx, sent_idx)] = ("drop", "", [])
        parsed.append(("sentences", (prefix, sents)))

    published: list[dict[str, Any]] = []

    if factual_jobs:
        checks = evidence.check_texts(
            [(sent, refs) for _, _, sent, refs in factual_jobs],
            presented,
            joint=True,
            stage="bot.sustentacao",
        )
        for (line_idx, sent_idx, sent, refs), checked in zip(factual_jobs, checks):
            claims.update(checked["claims"])
            c_keys = set(checked["claims"])
            if "contradicao" in c_keys:
                verdicts_by_pos[(line_idx, sent_idx)] = ("drop", "", [])
                removed_factual += 1
            elif checked["text"]:
                norm_text = cit_mod.normalize_cite_punctuation(checked["text"])
                kept_refs = checked["citations"] or refs
                verdicts_by_pos[(line_idx, sent_idx)] = ("keep", norm_text, kept_refs)
            elif c_keys & {"parcial", "incerto"}:
                # Preserva a frase citada com apoio parcial/incerto para não quebrar a coesão do parágrafo.
                norm_text = cit_mod.normalize_cite_punctuation(sent)
                verdicts_by_pos[(line_idx, sent_idx)] = ("keep_soft", norm_text, refs)
            elif c_keys & {"indisponivel", "recusado"}:
                norm_text = cit_mod.normalize_cite_punctuation(sent)
                verdicts_by_pos[(line_idx, sent_idx)] = ("unavailable", norm_text, refs)
            else:
                # sem_evidencia: remove a frase não sustentada
                verdicts_by_pos[(line_idx, sent_idx)] = ("drop", "", [])
                removed_factual += 1

    out_lines: list[str] = []
    for line_idx, (kind, payload) in enumerate(parsed):
        if kind == "raw":
            out_lines.append(payload)
            continue
        prefix, sents = payload
        kept_sents: list[str] = []
        for sent_idx, sent in enumerate(sents):
            info = verdicts_by_pos.get((line_idx, sent_idx))
            if info is None:
                # Frase não factual / transição / ilustração / pergunta de autopesquisa sem [T#]
                kept_sents.append(sent)
                continue
            status, text, refs = info
            if status == "drop":
                continue
            kept_sents.append(text)
            if refs:
                identity = (cit_mod.CITE_RE.sub("", text).strip(), sorted(passage_key(by_id[r]) for r in refs if r in by_id))
                published.append({"id": sha256(repr(identity).encode()).hexdigest()[:24], "text": text, "citations": refs})
        if kept_sents:
            out_lines.append(prefix + " ".join(kept_sents))

    # Remove subtítulos órfãos no fim ou seguidos imediatamente de outro subtítulo/vazio sem conteúdo
    cleaned_lines: list[str] = []
    for i, ln in enumerate(out_lines):
        if _HEADING_RE.match(ln):
            next_non_empty = next((x for x in out_lines[i + 1:] if x.strip()), "")
            if not next_non_empty or _HEADING_RE.match(next_non_empty):
                continue
        cleaned_lines.append(ln)

    final_text = re.sub(r"\n{3,}", "\n\n", "\n".join(cleaned_lines)).strip()
    cited_ids = list(dict.fromkeys(ref for claim in published for ref in claim["citations"]))

    if factual_jobs or had_factual:
        if not published:
            if claims.get("indisponivel") or claims.get("recusado"):
                evidence_state = "indisponivel"
            else:
                evidence_state = "insuficiente"
                final_text = ""
        elif removed_factual > 0 or claims.get("indisponivel") or claims.get("recusado"):
            evidence_state = "parcial"
        else:
            evidence_state = "respondida"
    else:
        evidence_state = "respondida" if final_text else "insuficiente"

    return final_text, published, cited_ids, evidence_state, claims, removed_count


def in_scope(item: dict[str, Any], sources: set[str]) -> bool:
    return str(item.get("indexId") or "").strip().lower() in sources


def _location(rec: dict[str, Any]) -> tuple[str, str, str, str] | None:
    index = str(rec.get("indexId") or "").lower()
    row = rec.get("row")
    if index and row is not None:
        return index, str(row), str(rec.get("corpusRevision") or ""), excerpt_text(rec)
    return None


def _resolve_model(session: dict[str, Any], *, route: str = "analitica", explicit_model: str | None = None) -> tuple[str, str]:
    default_model, default_effort = role_model({}, "raciocinio")
    if explicit_model:
        model = explicit_model
    else:
        model = str(session.get("model") or default_model or DEFAULTS["reasoningModel"])
    effort = effort_for(model, str(session.get("effort") or default_effort or "medium"))
    return model, effort


_ORPHAN_START_RE = re.compile(
    r"^\s*(?:#{1,6}[^\n]*\n+)*"
    r"(?:Ele|Ela|Eles|Elas|Isso|Isto|Esse|Essa|Est[ea]|O\s+trecho\s+tamb[ée]m|Tamb[ée]m|Al[ée]m\s+disso|"
    r"Por[ée]m|Contudo|Entretanto|No\s+entanto)\b",
    re.I,
)


def _needs_editorial_repair(final_text: str, claims: Counter[str], published_count: int) -> bool:
    """Aciona o reparo editorial apenas quando a remoção de frases deixou indício de início órfão ou perda substancial."""
    dropped = int(claims.get("sem_evidencia") or 0) + int(claims.get("contradicao") or 0)
    if dropped <= 0 or published_count <= 0 or not final_text.strip():
        return False
    if _ORPHAN_START_RE.search(final_text):
        return True
    total = dropped + published_count
    return dropped >= 2 and (dropped / max(1, total)) >= 0.30


_REPAIR_SYSTEM = (
    "Você é um editor técnico rigoroso da Conscienciologia. Algumas frases sem apoio direto foram removidas de um "
    "rascunho, podendo ter deixado pronomes órfãos (ex.: «Ele», «O trecho também...») ou transições quebradas. "
    "Reescreva o texto em português culto, claro e coeso, mantendo ESTRITAMENTE apenas os fatos sustentados pelos "
    "trechos [T#] listados abaixo e preservando os marcadores [T#] correspondentes. Não acrescente fatos novos."
)


def _repair_partial_answer(
    question: str,
    surviving_text: str,
    excerpts: list[dict[str, Any]],
    *,
    model: str,
    trace: list[dict[str, Any]],
) -> str:
    """Reparo editorial rápido para eliminar pronomes órfãos quando a conferência remove frases do rascunho."""
    user = (
        f"PERGUNTA ORIGINAL:\n{question}\n\n"
        f"TRECHOS DISPONÍVEIS:\n{format_excerpts(excerpts)}\n\n"
        f"TEXTO SOBREVIVENTE PARA REORGANIZAR COM COESÃO:\n{surviving_text}"
    )
    try:
        repaired = ms.llm(
            _REPAIR_SYSTEM,
            user,
            model=model,
            effort=effort_for(model, "low"),
            verbosity="medium",
            rag=False,
            trace=trace,
            cache="use",
        )
        return str(repaired or "").strip()
    except Exception:  # noqa: BLE001
        log.debug("BOT: reparo editorial indisponível; mantendo texto sobrevivente", exc_info=True)
        return ""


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
    funnel_cfg: dict[str, Any] | None = None,
    on_status: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    attempts: list[dict[str, Any]] = []
    with chat_lock(chat_id), ms.capture_attempts(attempts):
        return _run_turn(chat_id, question, style=style, model=model, effort=effort, funnel_cfg=funnel_cfg,
                         on_status=on_status, attempts=attempts)


def _run_turn(
    chat_id: str, question: str, *, style: BotStyle | None, model: str | None, effort: str | None,
    funnel_cfg: dict[str, Any] | None,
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
    allowed = set(acepcao.resolve_scope(scope_st, default_sources=list(BOT_DEFAULT_SOURCES))["sources"])
    live_citations: list[dict[str, Any]] = list(session.get("liveCitations") or [])

    if research_ids:
        if on_status:
            on_status("Carregando base canônica das pesquisas anexadas…")
        ctx: SessionContext = build_session_context(research_ids)
        by_id.update(ctx.by_id)
        if is_open:
            ctx.canon_pool = [item for item in ctx.canon_pool if in_scope(item, allowed)]
        static_text = ctx.static_text
        terms = ctx.terms
        if on_status:
            on_status("Selecionando os trechos mais pertinentes da Base Canônica…")
        excerpts = retrieve_excerpts(ctx, q)

    for rec in live_citations:
        if isinstance(rec, dict) and rec.get("id"):
            by_id.setdefault(str(rec["id"]), rec)

    glossary_notes: list[str] = []
    funnel_stats: dict[str, Any] = {}
    onto_excerpts_count = 0
    if is_open:
        if on_status:
            on_status("Lendo consulta, expandindo continuidade e filtrando relevância…")
        fc = funnel_cfg or {}
        cand_budget = fc.get("candidateBudget")
        res_limit = fc.get("resultLimit")
        if cand_budget is not None and res_limit is not None and int(res_limit) > int(cand_budget):
            res_limit = int(cand_budget)
        mf = run_mini_funnel(
            q,
            session.get("sources") or None,
            has_history=bool(prior_messages),
            acepcao=session.get("acepcao"),
            lex_limit=fc.get("lexLimit"),
            sem_limit=fc.get("semLimit"),
            candidate_budget=cand_budget,
            result_limit=res_limit,
            min_relevance=(float(fc["minRelevance"]) / 10.0) if fc.get("minRelevance") is not None else None,
        )
        route = mf["route"]
        concepts = mf["concepts"]
        glossary_notes = list(mf.get("glossary") or [])
        low_coverage = bool(mf.get("lowCoverage"))
        candidates_before = int(mf.get("candidatesBeforeFilter") or 0)
        continuity_expanded = int(mf.get("continuityExpanded") or 0)
        sources_used = list(mf.get("sourcesUsed", sources_used))
        funnel_stats = dict(mf.get("funnelStats") or {})
        onto: dict[str, Any] = {"assertions": [], "excerpts": []}
        if route != "followup" and concepts:
            try:
                onto = query_ontology(concepts, sources=sorted(allowed), acepcao=session.get("acepcao"))
            except SchemaMismatch:
                log.info("Memória em esquema anterior; usando a recuperação ao vivo.")
        onto_excerpts_count = len(onto.get("excerpts") or [])
        incoming = [item for item in [*onto["excerpts"], *mf["excerpts"]] if in_scope(item, allowed)]
        live_citations, live_turn = _merge_live_citations(live_citations, by_id, incoming)
        shown_ids = {_location(rec): rec["id"] for rec in live_turn}
        notes = []
        for item in onto["assertions"]:
            refs = [shown_ids.get(_location(rec)) for rec in item["evidence"]]
            if all(refs):
                notes.append(f"- **{item['term']} ({item['acepcao']})**: {item['text']} [{', '.join(refs)}]")
        if notes:
            onto_block = "ONTOLOGIA VIVA (ITENS CONFERIDOS DE PESQUISAS ANTERIORES):\n" + "\n".join(notes)
            static_text = "\n\n---\n\n".join(x for x in (static_text, onto_block) if x.strip())
        if route != "followup":
            excerpts = [*excerpts, *live_turn]
            low_coverage = low_coverage and len(excerpts) < 3
        elif not excerpts and live_citations:
            excerpts = [rec for rec in live_citations if in_scope(rec, allowed)][-12:]
        if concepts and not terms:
            terms = concepts[:3]

    use_model, use_effort = _resolve_model(session, route=route, explicit_model=model)
    excerpts = list({rec["id"]: rec for rec in excerpts if excerpt_text(rec)}.values())
    presented = {rec["id"]: _presented_text(rec) for rec in excerpts}

    system = build_system(active_style, static_text, mode=mode, has_attached=bool(research_ids))
    scoped_ids = {cid for cid, rec in by_id.items() if not is_open or in_scope(rec, allowed)}
    prior = _history_block([m for m in prior_messages if not is_open or m.get("role") == "user"
                            or (m.get("evidenceState") in ("respondida", "parcial")
                                and set(m.get("citations") or []) <= scoped_ids)])
    gloss_block = (
        "REFERÊNCIA TERMINOLÓGICA DO GLOSSÁRIO (apoio conceitual de fundo; se usar informação exclusiva do glossário "
        "que não consta nos trechos [T#], redija-a em frase própria sem atribuir um [T#] que não a contenha):\n"
        + "\n".join(glossary_notes) + "\n\n"
    ) if glossary_notes else ""
    coverage_block = ""
    if low_coverage:
        obras_txt = ", ".join(pretty_source_name(s, s) for s in sources_used) if sources_used else "selecionadas"
        coverage_block = (
            f"AVISO DE COBERTURA DO ESCOPO: a busca estrita nas obras selecionadas ({obras_txt}) retornou "
            f"apenas {len(excerpts)} trecho(s) diretamente relevante(s). NÃO invente conteúdo fora dos trechos; "
            "explique claramente o que os trechos disponíveis mostram e sinalize brevemente ao usuário que o escopo "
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
        prompt_cache_key=f"bot:{chat_id}"[:64],
    )

    if on_status:
        on_status("Conferindo citações [T#]…")
    draft = str(raw or "").strip()
    final_text, published, cited_ids, evidence_state, claims, removed_count = _verify_bot_draft(
        draft, presented, by_id,
    )
    # Reparo editorial seletivo: só roda se houve início órfão ou perda substancial de frases factuais
    if evidence_state == "parcial" and _needs_editorial_repair(final_text, claims, len(published)):
        if on_status:
            on_status("Ajustando coesão editorial após conferência…")
        repaired_draft = _repair_partial_answer(q, final_text, excerpts, model=use_model, trace=trace)
        if repaired_draft and repaired_draft != draft:
            r_text, r_pub, r_cited, r_state, r_claims, r_rem = _verify_bot_draft(repaired_draft, presented, by_id)
            if r_pub and r_text and r_state in ("respondida", "parcial"):
                final_text, published, cited_ids, evidence_state, claims = r_text, r_pub, r_cited, r_state, r_claims
                removed_count += r_rem
    notices = {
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

    cited_set = set(cited_ids)
    by_src_map: dict[str, dict[str, Any]] = {}
    report_items: list[dict[str, Any]] = []
    for rec in excerpts:
        cid = str(rec.get("id") or "")
        idx = str(rec.get("indexId") or "").lower()
        label = pretty_source_name(rec.get("source"), idx)
        is_cited = cid in cited_set
        slot = by_src_map.setdefault(idx or label.lower(), {"indexId": idx, "label": label, "retrieved": 0, "cited": 0})
        slot["retrieved"] += 1
        if is_cited:
            slot["cited"] += 1
        rel = rec.get("relevance")
        report_items.append({
            "id": cid,
            "indexId": idx,
            "source": label,
            "title": str(rec.get("title") or ""),
            "via": str(rec.get("via") or "canonica"),
            "relevance": round(float(rel), 3) if isinstance(rel, (int, float)) else None,
            "cited": is_cited,
            "expanded": bool(rec.get("contextText") or rec.get("anchorChapter") or (isinstance(rec.get("contextRows"), list) and len(rec["contextRows"]) > 1)),
            "snippet": excerpt_text(rec)[:200],
        })
    by_src_list = sorted(by_src_map.values(), key=lambda x: (-x["cited"], -x["retrieved"], x["label"]))
    fs_channels = dict(funnel_stats.get("channels") or {})
    fs_pipeline = dict(funnel_stats.get("pipeline") or {})
    retrieval_report = {
        "channels": {
            "lexical": int(fs_channels.get("lexical") or 0),
            "lexicalEc": int(fs_channels.get("lexicalEc") or 0),
            "semantic": int(fs_channels.get("semantic") or 0),
            "semanticBoost": int(fs_channels.get("semanticBoost") or 0),
            "ontology": onto_excerpts_count,
        },
        "pipeline": {
            "rawTotal": int(fs_pipeline.get("rawTotal") or len(excerpts)),
            "fused": int(fs_pipeline.get("fused") or len(excerpts)),
            "anchorExpanded": int(fs_pipeline.get("anchorExpanded") or 0),
            "continuityChains": int(fs_pipeline.get("continuityChains") or 0),
            "evaluated": int(fs_pipeline.get("evaluated") or candidates_before or len(excerpts)),
            "approved": len(excerpts),
            "rejected": int(fs_pipeline.get("rejected") or max(0, (candidates_before or len(excerpts)) - len(excerpts))),
            "cited": len(cited_ids),
        },
        "limits": dict(funnel_stats.get("limits") or {}),
        "bySource": by_src_list,
        "items": report_items,
    }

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
        "retrievalReport": retrieval_report,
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
    used_ids = {cid for m in messages for cid in (*(m.get("citations") or []), *(m.get("retrievedIds") or []))}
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

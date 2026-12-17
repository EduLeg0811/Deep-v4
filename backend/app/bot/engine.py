"""O turno do Modo BOT: busca no corpus, redação citada e conferência das citações."""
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
from .context import excerpt_text, format_excerpts, pretty_source_name
from .editorial import passage_key
from .mini_funnel import BOT_DEFAULT_SOURCES, run_mini_funnel
from .prompts import COMPLEMENTARY_HEADING, DEFINITION_LIMIT, VOICE, BotStyle, build_system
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


_NOT_CHECKED_RE = re.compile(r"^\W*(?:exemplo hipot[ée]tico|para come[çc]ar)\b", re.I)
_COMPLEMENTARY_HEADING_RE = re.compile(r"^\s*#{1,6}\s+contexto\s+complementar\b", re.I)
_SUPPORT_NOTICES = {
    "sem_evidencia": "Sem apoio direto nos trechos citados",
    "parcial": "Apoio parcial",
    "incerto": "Apoio incerto",
    "unavailable": "Sem conferência",
}


def _inherits_check(sent: str) -> bool:
    """Frase sem [T#] que afirma algo: nem pergunta, nem abertura de lista, nem sugestão ou exemplo marcados."""
    text = sent.strip(" \t*_")
    if not text or text.endswith(("?", ":")) or _NOT_CHECKED_RE.match(text):
        return False
    if re.fullmatch(r"\|?[ :|-]+\|?", text) or text.casefold() in {"por exemplo.", "em resumo.", "vejamos."}:
        return False
    return len(text.split()) >= 4 or text.endswith((".", "!", ";")) or bool(re.search(r"\b(?:é|são|significa)\b", text, re.I))


class _ClaimCounts(Counter[str]):
    """O reparo depende de cortes reais. Notas de apoio vão à interface sem poluir a prosa."""

    dropped: int = 0

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.notices: list[dict[str, Any]] = []


def _verify_bot_draft(
    draft: str,
    presented: dict[str, str],
    by_id: dict[str, dict[str, Any]],
    *,
    allow_complementary: bool = True,
) -> tuple[str, list[dict[str, Any]], list[str], str, _ClaimCounts, int]:
    """Verifica afirmações citadas preservando parágrafos, subtítulos Markdown, listas e fluidez editorial.

    - Remove citações [T#] inexistentes em todo o texto.
    - Avalia afirmações com [T#] em conjunto (`joint=True`) contra os trechos (incluindo obra e título).
    - Remove afirmações com `contradicao` comprovada ou sem evidência alguma nas citações apontadas.
    - A frase sem [T#] dentro de um parágrafo citado herda a citação mais próxima do mesmo parágrafo
      (seguinte ou anterior, permitindo pontes e fechamentos didáticos) e só sai se contradisser os trechos.
    - Nuances de apoio (`parcial`, `incerto`, `sem_evidencia` em frase herdada, `unavailable`) ficam em
      `claims.notices` para exibição discreta na interface, mantendo a prosa limpa e fluida.
    - A seção demarcada «### Contexto complementar» (quando permitida) dispensa [T#], mas só sobrevive se
      houver base citada na resposta e tem cada frase checada contra contradição ao corpus.
    """
    _, _, removed_count = cit_mod.verify(draft, set(presented))
    lines = draft.splitlines()
    # Estrutura: cada linha vira ("raw", text) ou ("sentences", prefix, [frases])
    parsed: list[tuple[str, Any]] = []
    factual_jobs: list[tuple[int, int, str, list[str]]] = []
    verdicts_by_pos: dict[tuple[int, int], tuple[str, str, list[str]]] = {}
    claims = _ClaimCounts()
    inherited_jobs: list[tuple[int, int, str, list[str]]] = []
    complementary_jobs: list[tuple[int, int, str]] = []
    in_complementary = False

    for line_idx, raw_line in enumerate(lines):
        stripped = raw_line.strip()
        if stripped.strip("*_") == DEFINITION_LIMIT:
            in_complementary = False
            parsed.append(("raw", DEFINITION_LIMIT))
            continue
        if _COMPLEMENTARY_HEADING_RE.match(raw_line):
            in_complementary = allow_complementary
            parsed.append(("raw", COMPLEMENTARY_HEADING if allow_complementary else ""))
            continue
        if not stripped or _HEADING_RE.match(raw_line) or stripped in ("---", "***"):
            if _HEADING_RE.match(raw_line):
                in_complementary = False
            clean_raw, _, _ = cit_mod.verify(raw_line, set(presented))
            parsed.append(("raw", clean_raw))
            continue
        m_list = _LIST_PREFIX_RE.match(raw_line)
        prefix, body = (m_list.group(1), m_list.group(2)) if m_list else ("", raw_line)
        raw_sents = [s for s in evidence.split_claims(body) if s.strip()]
        sents: list[str] = []
        if in_complementary:
            for sent_idx, raw_sent in enumerate(raw_sents):
                clean_sent, _, _ = cit_mod.verify(raw_sent, set(presented))
                clean_sent = clean_sent.strip()
                sents.append(clean_sent)
                if clean_sent and _inherits_check(clean_sent):
                    complementary_jobs.append((line_idx, sent_idx, clean_sent))
            parsed.append(("sentences", (prefix, sents)))
            continue
        for sent_idx, raw_sent in enumerate(raw_sents):
            had_cites = bool(cit_mod.CITE_RE.search(raw_sent))
            clean_sent, explicit, _ = cit_mod.verify(raw_sent, set(presented))
            clean_sent = clean_sent.strip()
            sents.append(clean_sent)
            if explicit:
                factual_jobs.append((line_idx, sent_idx, clean_sent, explicit))
            elif had_cites:
                # Frase ancorada exclusivamente em [T#] inexistente (ex.: [T999]): nunca passa como texto livre!
                if clean_sent:
                    claims.dropped += 1
                    claims["sem_evidencia"] += 1
                verdicts_by_pos[(line_idx, sent_idx)] = ("drop", "", [])
        cited_at = sorted(j for (li, j, _, _) in factual_jobs if li == line_idx)
        for sent_idx, sent in enumerate(sents):
            if sent_idx in cited_at or (line_idx, sent_idx) in verdicts_by_pos or not _inherits_check(sent):
                continue
            anchor = next((j for j in cited_at if j > sent_idx), None)
            if anchor is None:
                anchor = next((j for j in reversed(cited_at) if j < sent_idx), None)
            if anchor is not None:
                refs = next(r for (li, j, _, r) in factual_jobs if li == line_idx and j == anchor)
                inherited_jobs.append((line_idx, sent_idx, sent, refs))
            else:
                # Uma citação em outro parágrafo não fundamenta esta afirmação.
                verdicts_by_pos[(line_idx, sent_idx)] = ("drop", "", [])
                claims["sem_evidencia"] += 1
                claims.dropped += 1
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
                claims.dropped += 1
            elif checked["text"]:
                norm_text = cit_mod.normalize_cite_punctuation(checked["text"])
                kept_refs = checked["citations"] or refs
                verdicts_by_pos[(line_idx, sent_idx)] = ("keep", norm_text, kept_refs)
            elif c_keys & {"parcial", "incerto"}:
                # Preserva a frase citada com apoio parcial/incerto sem poluir a prosa; registra na UI.
                norm_text = cit_mod.normalize_cite_punctuation(sent)
                status = "parcial" if "parcial" in c_keys else "incerto"
                verdicts_by_pos[(line_idx, sent_idx)] = (status, norm_text, refs)
            elif c_keys & evidence.UNCONFIRMED:
                norm_text = cit_mod.normalize_cite_punctuation(sent)
                verdicts_by_pos[(line_idx, sent_idx)] = ("unavailable", norm_text, refs)
            else:
                # sem_evidencia: remove a frase não sustentada
                verdicts_by_pos[(line_idx, sent_idx)] = ("drop", "", [])
                claims.dropped += 1

    if inherited_jobs:
        inherited_checks = evidence.check_texts(
            [(f"{sent} {''.join(f'[{r}]' for r in refs)}", refs) for _, _, sent, refs in inherited_jobs],
            presented,
            joint=True,
            stage="bot.sustentacao",
        )
        for (line_idx, sent_idx, sent, refs), checked in zip(inherited_jobs, inherited_checks):
            counts = checked["claims"]
            claims.update(counts)
            if "contradicao" in counts:
                verdicts_by_pos[(line_idx, sent_idx)] = ("drop", "", [])
                claims.dropped += 1
            elif evidence.UNCONFIRMED.intersection(counts):
                verdicts_by_pos[(line_idx, sent_idx)] = ("unavailable", sent, refs)
            else:
                status = next((key for key in _SUPPORT_NOTICES if key in counts), "keep")
                verdicts_by_pos[(line_idx, sent_idx)] = (status, sent, refs if status != "keep" else [])

    # Checa contradição da seção «Contexto complementar» contra os trechos já citados na resposta.
    anchor_refs = list(dict.fromkeys(
        r for status, _, refs in verdicts_by_pos.values() if status != "drop" for r in refs
    ))[:6]
    if complementary_jobs and anchor_refs:
        comp_checks = evidence.check_texts(
            [(f"{sent} {''.join(f'[{r}]' for r in anchor_refs)}", anchor_refs)
             for _, _, sent in complementary_jobs],
            presented,
            joint=True,
            stage="bot.sustentacao",
        )
        for (line_idx, sent_idx, sent), checked in zip(complementary_jobs, comp_checks):
            if "contradicao" in checked["claims"]:
                verdicts_by_pos[(line_idx, sent_idx)] = ("drop", "", [])
                claims["contradicao"] += 1
                claims.dropped += 1
            else:
                verdicts_by_pos[(line_idx, sent_idx)] = ("keep", sent, [])

    out_lines: list[str] = []
    for line_idx, (kind, payload) in enumerate(parsed):
        if kind == "raw":
            if payload != "" or lines[line_idx].strip() == "":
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
                # a oração removida depois de «;» não deixa a anterior pendurada
                if kept_sents and kept_sents[-1].rstrip().endswith(";"):
                    kept_sents[-1] = kept_sents[-1].rstrip()[:-1] + "."
                continue
            notice = _SUPPORT_NOTICES.get(status)
            if notice:
                claims.notices.append({
                    "text": text,
                    "status": status,
                    "label": notice,
                    "citations": list(refs),
                })
            kept_sents.append(text)
            if refs and cit_mod.CITE_RE.search(text):
                identity = (cit_mod.CITE_RE.sub("", text).strip(), sorted(passage_key(by_id[r]) for r in refs if r in by_id))
                published.append({
                    "id": sha256(repr(identity).encode()).hexdigest()[:24],
                    "text": text,
                    "citations": refs,
                    **({"status": status} if status != "keep" else {}),
                })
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

    # Transições, sugestões e contexto complementar podem acompanhar uma resposta citada, mas não bastam sozinhos.
    if not published:
        evidence_state = "insuficiente"
        final_text = ""
        claims.notices.clear()
    elif not any(refs and status != "unavailable" for status, text, refs in verdicts_by_pos.values()
                 if cit_mod.CITE_RE.search(text)):
        evidence_state = "indisponivel"
    elif (claims.dropped or DEFINITION_LIMIT in final_text or claims.notices):
        evidence_state = "parcial"
    else:
        evidence_state = "respondida"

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


def _needs_editorial_repair(final_text: str, dropped: int, published_count: int) -> bool:
    """Aciona o reparo editorial apenas quando a remoção de frases deixou indício de início órfão ou perda substancial."""
    if dropped <= 0 or published_count <= 0 or not final_text.strip():
        return False
    if _ORPHAN_START_RE.search(final_text):
        return True
    total = dropped + published_count
    return dropped >= 2 and (dropped / max(1, total)) >= 0.30


_REPAIR_SYSTEM = (
    "Revise a fluidez da resposta em português após o corte de frases. Refaça as ligações entre as ideias, "
    "resolva pronomes sem referente e elimine repetições. Trabalhe apenas com as ideias que restaram. "
    "Preserve as condições, o grau de certeza, as marcas de interpretação, os exemplos identificados e os "
    "respectivos [T#]. Não recupere afirmações cortadas nem acrescente fatos. Entregue só o texto revisado.\n"
    + VOICE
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
            # O ID é estável. O relatório de cada turno guarda a sua própria nota e via.
            rec = by_id[by_loc[loc]]
            rec.update(via=item.get("via"), relevance=item.get("relevance"))
            turn_excerpts.append(rec)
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


def write_grounded(
    q: str,
    excerpts: list[dict[str, Any]],
    *,
    by_id: dict[str, dict[str, Any]],
    style: BotStyle,
    route: str,
    model: str,
    effort: str,
    prior: str = "",
    glossary_notes: list[str] | None = None,
    low_coverage: bool = False,
    cache_key: str | None = None,
    on_status: Callable[[str], None] | None = None,
    trace: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """A redação do BOT Grounded sobre os trechos dados: prompt, chamada, conferência e reparo editorial.

    Não busca nem grava nada: o turno e a grade 2×2 do benchmark a chamam com trechos de origens diferentes.
    """
    use_model, use_effort, active_style = model, effort, style
    trace = trace if trace is not None else ms.LocalTrace("bot")
    presented = {rec["id"]: _presented_text(rec) for rec in excerpts}
    if not presented:
        notice = ("A resposta anterior não tem trechos disponíveis para este acompanhamento."
                  if route == "followup" else "Não há trechos disponíveis para responder a esta pergunta.")
        return {"content": notice, "draft": "", "published": [], "citations": [],
                "evidenceState": "insuficiente", "claims": Counter(), "verificationNotices": [],
                "removedCitations": 0, "presented": {}}

    system = build_system(active_style, route)
    glossary_notes = list(glossary_notes or [])
    gloss_block = (
        "GLOSSÁRIO (apenas para esclarecer termos, sem acrescentar afirmações exclusivas do glossário):\n"
        + "\n".join(glossary_notes) + "\n\n"
    ) if glossary_notes else ""
    coverage_block = ""
    if low_coverage:
        coverage_block = (
            "Cobertura limitada. Concentre-se no que é possível explicar. Se faltar uma informação decisiva, "
            "diga exatamente o que permanece em aberto, sem comentar a quantidade de trechos.\n\n"
        )
    user_prompt = (
        f"{prior}{gloss_block}{coverage_block}TRECHOS DO CORPUS SELECIONADOS PARA ESTA PERGUNTA:\n"
        f"{format_excerpts(excerpts) or '(nenhum trecho adicional)'}\n\n"
        f"PERGUNTA DO USUÁRIO:\n{q}"
    )

    if on_status:
        on_status(f"Redigindo resposta com {len(excerpts)} trechos selecionados…")
    raw = ms.llm(
        system,
        user_prompt,
        model=use_model,
        effort=use_effort,
        verbosity="medium" if route == "followup" else "high",
        rag=False,
        trace=trace,
        cache="use",
        prompt_cache_key=cache_key[:64] if cache_key else None,
    )

    if on_status:
        on_status("Conferindo citações [T#]…")
    draft = str(raw or "").strip()
    allow_comp = active_style != "enciclopedico"
    final_text, published, cited_ids, evidence_state, claims, removed_count = _verify_bot_draft(
        draft, presented, by_id, allow_complementary=allow_comp,
    )
    # Reparo editorial seletivo: só roda se houve início órfão ou perda substancial de frases factuais
    if (evidence_state == "parcial" and DEFINITION_LIMIT not in final_text and not evidence.UNCONFIRMED.intersection(claims)
            and _needs_editorial_repair(final_text, claims.dropped, len(published))):
        if on_status:
            on_status("Ajustando coesão editorial após conferência…")
        repaired_draft = _repair_partial_answer(q, final_text, excerpts, model=use_model, trace=trace)
        if repaired_draft and repaired_draft != draft:
            r_text, r_pub, r_cited, r_state, r_claims, r_rem = _verify_bot_draft(
                repaired_draft, presented, by_id, allow_complementary=allow_comp,
            )
            if r_pub and r_text and r_state in ("respondida", "parcial") and not evidence.UNCONFIRMED.intersection(r_claims):
                final_text, published, cited_ids, evidence_state, claims = r_text, r_pub, r_cited, r_state, r_claims
                removed_count += r_rem
    notices = {
        "indisponivel": "A verificação de sustentação está indisponível para esta resposta.",
        "insuficiente": "Os trechos examinados não sustentam uma resposta para esta pergunta.",
    }
    if evidence_state in notices:
        final_text = "\n\n".join(filter(None, (final_text, notices[evidence_state])))
    return {
        "content": final_text,
        "draft": draft,
        "published": published,
        "citations": cited_ids,
        "evidenceState": evidence_state,
        "claims": claims,
        "verificationNotices": list(claims.notices),
        "removedCitations": removed_count,
        "presented": presented,
    }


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
    prior_messages = session.get("messages") or []

    t0 = time.perf_counter()
    sources_used: list[str] = list(session.get("sources") or [])
    scope_st = {"sources": sources_used} if sources_used else {}
    allowed = set(acepcao.resolve_scope(scope_st, default_sources=list(BOT_DEFAULT_SOURCES))["sources"])
    live_citations: list[dict[str, Any]] = list(session.get("liveCitations") or [])
    by_id: dict[str, dict[str, Any]] = {}
    for rec in live_citations:
        if isinstance(rec, dict) and rec.get("id"):
            by_id.setdefault(str(rec["id"]), rec)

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
    concepts: list[str] = mf["concepts"]
    glossary_notes = list(mf.get("glossary") or [])
    low_coverage = bool(mf.get("lowCoverage"))
    candidates_before = int(mf.get("candidatesBeforeFilter") or 0)
    continuity_expanded = int(mf.get("continuityExpanded") or 0)
    sources_used = list(mf.get("sourcesUsed", sources_used))
    funnel_stats = dict(mf.get("funnelStats") or {})
    incoming = [item for item in mf["excerpts"] if in_scope(item, allowed)]
    live_citations, live_turn = _merge_live_citations(live_citations, by_id, incoming)
    if route == "followup":
        # o acompanhamento não busca: refaz a resposta anterior com os trechos dela
        last = next((m for m in reversed(prior_messages) if m.get("role") == "assistant"), {})
        excerpts = [by_id[cid] for cid in last.get("retrievedIds") or [] if cid in by_id and in_scope(by_id[cid], allowed)]
    else:
        excerpts = live_turn
        low_coverage = low_coverage and len(excerpts) < 3
    terms = list(session.get("terms") or []) or concepts[:3]

    use_model, use_effort = _resolve_model(session, route=route, explicit_model=model)
    excerpts = list({rec["id"]: rec for rec in excerpts if excerpt_text(rec)}.values())
    scoped_ids = {cid for cid, rec in by_id.items() if in_scope(rec, allowed)}
    history = prior_messages[-2:] if route == "followup" else prior_messages
    prior = _history_block([m for m in history if m.get("role") == "user"
                            or (m.get("evidenceState") in ("respondida", "parcial")
                                and set(m.get("citations") or []) <= scoped_ids)])
    trace: list[dict[str, Any]] = ms.LocalTrace("bot")
    written = write_grounded(
        q, excerpts, by_id=by_id, style=active_style, route=route, model=use_model, effort=use_effort,
        prior=prior, glossary_notes=glossary_notes, low_coverage=low_coverage,
        cache_key=f"bot:{chat_id}", on_status=on_status, trace=trace,
    )
    final_text, presented = written["content"], written["presented"]
    published, cited_ids, evidence_state = written["published"], written["citations"], written["evidenceState"]
    claims, removed_count = written["claims"], written["removedCitations"]
    verification_notices = list(written.get("verificationNotices") or [])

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
            **({"complemento": str(rec["complemento"])} if rec.get("complemento") else {}),
        })
    by_src_list = sorted(by_src_map.values(), key=lambda x: (-x["cited"], -x["retrieved"], x["label"]))
    fs_channels = dict(funnel_stats.get("channels") or {})
    fs_pipeline = dict(funnel_stats.get("pipeline") or {})
    reused = len(excerpts) if route == "followup" else 0
    approved = len(excerpts) - reused
    retrieval_report = {
        "channels": {
            "lexical": int(fs_channels.get("lexical") or 0),
            "lexicalEc": int(fs_channels.get("lexicalEc") or 0),
            "semantic": int(fs_channels.get("semantic") or 0),
            "semanticBoost": int(fs_channels.get("semanticBoost") or 0),
        },
        "pipeline": {
            "rawTotal": int(fs_pipeline.get("rawTotal", approved)),
            "fused": int(fs_pipeline.get("fused", approved)),
            "anchorExpanded": int(fs_pipeline.get("anchorExpanded") or 0),
            "continuityChains": int(fs_pipeline.get("continuityChains") or 0),
            "evaluated": int(fs_pipeline.get("evaluated", candidates_before or approved)),
            "approved": approved,
            "reused": reused,
            "rejected": int(fs_pipeline.get("rejected", max(0, candidates_before - approved))),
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
        **({"verificationNotices": verification_notices} if verification_notices else {}),
        "responseVersion": "bot/2",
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
    session["mode"] = "open"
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

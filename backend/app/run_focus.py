"""O card «Foco da pesquisa» (área, contexto, pergunta): desde a 1.6.003, uma síntese sobre os blocos do conceito.

Lê os itens dos blocos e uma seleção curta da base canônica que coincide com o recorte, para recuperar distinções
que a síntese dos blocos possa ter omitido. Roda no fim, depois da conferência dos blocos.
"""
from __future__ import annotations

import json
from typing import Any

from . import bloco, cards as cards_mod, evidence
from . import mainserver as ms
from .catalogo import POR_ID
from .citations import CITE_RE, ids_in, normalize_cite_punctuation
from .prompts import FOCO_SCHEMA, FOCO_SYSTEM, foco_user, plan_focus, with_citations
from .run_common import FOCUS_KINDS, log
from .steps import _cache_mode, Cancelled, card_model
from .textutil import norm, term_regexes

FOCO_ITENS_POR_BLOCO = 8  # itens de cada bloco que o Foco lê (os primeiros, na ordem do bloco)
REVIEW_SYSTEM = """Revise somente as perguntas listadas. Responda a cada uma com a passagem mais direta, preservando
os sujeitos, relações, alternativas e condições do texto. Para uma formulação técnica difícil de parafrasear, cite as
palavras da fonte com atribuição explícita. Reproduza a informação indispensável mesmo se ela já responde a outra
pergunta. Preserve as partes pertinentes já confirmadas e elimine material lateral. Use somente os trechos fornecidos
com seus IDs T#. Cada afirmação deve ser compreensível por si. Se faltar base, use lista vazia. Deixe sintese vazia."""


def _focus_items(blocos: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    return {
        bid: [it for it in blk.get("itens") or [] if str(it.get("texto") or "").strip()
              and it.get("sustentacao") != "indisponivel"][:FOCO_ITENS_POR_BLOCO]
        for bid, blk in (blocos or {}).items()
    }


def itens_dos_blocos(blocos: dict[str, Any]) -> tuple[str, set[str]]:
    """Os itens dos blocos do conceito em texto (um título por bloco) e os [T#] que o Foco pode citar."""
    parts: list[str] = []
    valid: set[str] = set()
    for bid, its in _focus_items(blocos).items():
        if not its:
            continue
        nome = POR_ID[bid].nome if bid in POR_ID else (bloco.EXTRA.get(bid) or (bid,))[0]
        parts.append(f"## {nome}\n" + "\n".join(f"- {it.get('titulo') or ''}: {it['texto']}" for it in its))
        for it in its:
            valid.update(ids_in(it["texto"]))
    return "\n\n".join(parts), valid


def _focus_sources(items: list[dict[str, Any]], forms: list[str], texts: dict[str, str],
                   questions: dict[str, str]) -> dict[str, str]:
    """Inclui os trechos fixos da base e distribui o restante entre as perguntas."""
    patterns = term_regexes(" ".join(f'"{form}"' for form in forms))
    words = [{word for word in norm(question).split() if len(word) >= 5} for question in questions.values()]
    ranked: list[list[tuple[int, str, str]]] = [[] for _ in (words or [set()])]
    selected: dict[str, str] = {}
    for item in items:
        cid = item.get("id")
        excerpt = texts.get(cid, "")[:1800]
        if not cid or not excerpt:
            continue
        if item.get("pinned"):
            selected[cid] = excerpt
            continue
        normalized = norm(excerpt)
        score = sum(bool(pattern.search(normalized)) for pattern in patterns)
        source_words = set(normalized.split())
        for group, query_words in zip(ranked, words or [set()]):
            relevance = score + 2 * len(source_words & query_words)
            if relevance:
                group.append((relevance, cid, excerpt))
    for group in ranked:
        group.sort(key=lambda candidate: -candidate[0])
    for i in range(8):
        for group in ranked:
            if i < len(group) and len(selected) < 8:
                _, cid, excerpt = group[i]
                selected.setdefault(cid, excerpt)
    return selected


def _coverage(perguntas: dict[str, str], grounded: dict[str, list[dict[str, Any]]], blocks: dict[str, Any],
              texts: dict[str, str], reviewed: dict[str, list[dict[str, Any]]]) -> tuple[
                  dict[str, list[dict[str, Any]]], dict[str, dict[str, Any]]]:
    """Compara respostas já conferidas com as afirmações disponíveis nos blocos do recorte."""
    unique: dict[str, tuple[str, str, list[str]]] = {}
    for bid, items in _focus_items(blocks).items():
        for item in items:
            if item.get("sustentacao") not in ("conferida", "parcial"):
                continue
            text = str(item["texto"]).strip()
            claim = CITE_RE.sub("", text).strip()
            refs = sorted(ids_in(text) & texts.keys())
            if claim and refs:
                unique.setdefault(norm(claim), (bid, text, refs))
    for rows in [*grounded.values(), *reviewed.values()]:
        for row in rows:
            text = row["text"]
            refs = sorted(ids_in(text) & texts.keys())
            if refs:
                unique[norm(CITE_RE.sub("", text))] = ("respostas", text, refs)
    candidates = list(unique.values())
    questions = []
    slots: dict[str, tuple[str, str, list[str]]] = {}
    audit = {cid: {"avaliadas": 0, "incluidas": 0, "estado": "sem_candidatos"} for cid in perguntas}
    core = {"definologia", "caracterologia", "relacoes", "desambiguacao"}
    for cid, question in perguntas.items():
        prior = grounded[cid]
        existing = {norm(CITE_RE.sub("", row["text"])) for row in prior}
        query_words = {word for word in norm(question).split() if len(word) >= 5}
        ordered = sorted((i for i, (_, text, _) in enumerate(candidates) if norm(CITE_RE.sub("", text)) not in existing),
                         key=lambda i: -len(query_words & set(norm(candidates[i][1]).split())))
        core_ids = [i for i in ordered if candidates[i][0] in core][:12]
        reusable = [i for i in ordered if candidates[i][0] == "respostas"
                    and query_words & set(norm(candidates[i][1]).split())][:6]
        diverse = {}
        for i in ordered:
            diverse.setdefault(candidates[i][0], i)
        selected = list(dict.fromkeys([*reusable, *core_ids, *ordered[:8], *diverse.values(), *ordered]))[:24]
        for i in selected:
            _, text, refs = candidates[i]
            name = f"c{len(questions)}"
            slots[name] = cid, text, refs
            previous = sorted(prior, key=lambda row: not bool(ids_in(row["text"]) & set(refs)))
            answered = "\n".join(f"- {CITE_RE.sub('', row['text']).strip()}" for row in previous)
            questions.append({"type": "predicate", "name": name,
                              "instructions": f"Pergunta: «{question}»\nAfirmações já confirmadas:\n{answered or '(vazia)'}"
                                              f"\nAfirmação candidata: «{CITE_RE.sub('', text).strip()}»"})
    if not questions:
        return {}, audit
    try:
        with ms.decision_stage("foco.cobertura"):
            answers = ms.decide("Primeiro compare a candidata com CADA afirmação já publicada. Responda não se "
                                "qualquer uma já comunicar o mesmo fato, mesmo com outra ordem, sinônimos ou redação. "
                                "Responda sim apenas para uma candidata autossuficiente que acrescente um fato central "
                                "novo e responda diretamente à pergunta. Exclua exemplos periféricos, inferências e ambiguidades.",
                                questions)
    except Exception:
        ms.check_cancelled()
        answers = []
    for cid, *_ in slots.values():
        audit[cid]["estado"] = "indisponivel"
    eligible: dict[str, list[tuple[float, str, list[str]]]] = {}
    for answer in answers:
        if answer.get("name") not in slots or answer.get("type") != "predicate":
            continue
        probability = answer.get("probability")
        if not isinstance(probability, (float, int)):
            continue
        cid, text, refs = slots[answer["name"]]
        audit[cid]["avaliadas"] += 1
        audit[cid]["estado"] = "avaliada"
        if probability >= 0.85:
            eligible.setdefault(cid, []).append((probability, text, refs))
    selected = [(cid, text, refs) for cid, rows in eligible.items()
                for _, text, refs in sorted(rows, key=lambda row: -row[0])[:3]]
    checks = evidence.check_texts([(text, refs) for _, text, refs in selected], texts,
                                  prompts=[perguntas[cid] for cid, *_ in selected], whole=True, joint=True,
                                  stage="foco.cobertura.sustentacao")
    additions: dict[str, list[dict[str, Any]]] = {}
    for (cid, _, _), checked in zip(selected, checks):
        if checked["text"]:
            additions.setdefault(cid, []).append(checked)
            audit[cid]["incluidas"] += 1
    return additions, audit


def _review(term: str, sense: str, questions: dict[str, str], confirmed: dict[str, list[dict[str, Any]]],
            st: dict[str, Any], trace: Any, sources: dict[str, str], fixed: set[str],
            texts: dict[str, str]) -> tuple[dict[str, list[dict[str, Any]]], dict[str, list[dict[str, Any]]]]:
    """Uma revisão em lote, com base direta e conferência independente de cada afirmação."""
    prior = "\n\n".join(f"{cid}: {question}\nAfirmações confirmadas:\n"
                        + ("\n".join(row["text"] for row in confirmed[cid]) or "(nenhuma)")
                        for cid, question in questions.items())
    model, effort = card_model("foco", st)
    try:
        raw = ms.llm(REVIEW_SYSTEM, foco_user(term, sense, prior, "", sources, fixed=fixed),
                     model=model, effort=effort, verbosity="low", rag=False, trace=trace, hedge_after=None,
                     response_schema=FOCO_SCHEMA, cache=_cache_mode(st))
        data = json.loads(raw)
        entries = {}
        duplicates = set()
        for row in data.get("respostas") or []:
            cid = row.get("id")
            if cid in questions:
                if cid in entries:
                    duplicates.add(cid)
                entries[cid] = row.get("afirmacoes") or []
        rows = []
        invalid = set()
        for cid, items in entries.items():
            if cid in duplicates:
                continue
            for item in items[:6]:
                claim = CITE_RE.sub("", str(item.get("texto") or "")).strip()
                refs = list(dict.fromkeys(item.get("fontes") or []))
                if claim and refs and all(ref in sources for ref in refs):
                    rows.append((cid, f"{claim} [{', '.join(refs)}]", refs))
                else:
                    invalid.add(cid)
        rows = [row for row in rows if row[0] not in invalid]
        checked = evidence.check_texts([(text, refs) for _, text, refs in rows], texts,
                                       prompts=[questions[cid] for cid, *_ in rows], joint=True, whole=True,
                                       stage="foco.revisao.sustentacao")
    except Cancelled:
        raise
    except Exception:
        ms.check_cancelled()
        log.warning("Revisão do foco de %r indisponível", term, exc_info=True)
        return {}, {}
    reviewed: dict[str, list[dict[str, Any]]] = {}
    for (cid, _, _), check in zip(rows, checked):
        reviewed.setdefault(cid, []).append(check)
    supported = {cid: [row for row in rows if row["text"]] for cid, rows in reviewed.items()}
    supported = {cid: rows for cid, rows in supported.items() if rows}
    if not supported:
        return {}, {}
    combined = {}
    for cid, rows in supported.items():
        merged = {norm(CITE_RE.sub("", row["text"])): row for row in [*rows, *confirmed[cid]]}
        combined[cid] = list(merged.values())
    checks = [
        {"type": "predicate", "name": cid,
         "instructions": f"Pergunta: {questions[cid]}\nResposta revisada: "
                         + " ".join(row["text"] for row in rows)
                         + "\nPontos antes confirmados: " + " ".join(row["text"] for row in confirmed[cid])}
        for cid, rows in combined.items()
    ]
    try:
        with ms.decision_stage("foco.revisao.completude"):
            answers = ms.decide("Responda sim se a resposta revisada cobre todas as partes expressas da pergunta "
                                "e conserva os pontos anteriormente confirmados que contribuem diretamente. "
                                "Desconsidere detalhes laterais. A sustentação foi conferida separadamente.", checks)
    except Cancelled:
        raise
    except Exception:
        ms.check_cancelled()
        return {}, supported
    return ({a["name"]: combined[a["name"]] for a in answers if a.get("name") in combined
             and a.get("type") == "predicate" and isinstance(a.get("probability"), (int, float))
             and a["probability"] >= 0.85}, supported)


class FocusSteps:
    """Etapas da `ResearchRun` (research.py); o estado é o dela."""

    @property
    def focus_on(self) -> bool:
        """O card «Foco da pesquisa»: num conceito só, com a leitura confirmada de área, contexto ou pergunta."""
        p = self.plan
        return bool(p and p.get("tipo") in FOCUS_KINDS and p.get("intencao") and self.multi_mode == "single")

    def focus_job(self) -> None:
        """O card «Foco da pesquisa» pelo executor dos cards (cards.py: tempo, estado e conferências)."""
        if not self.focus_on:
            return
        cards_mod.execute(self, "foco", self._focus_job, view=lambda _: self.r.get("focus"))

    def _focus_job(self) -> None:
        """r["focus"]: a resposta ao foco, numa chamada em JSON, a partir dos itens dos blocos. Sem blocos com itens
        (sem evidência, falha), o card diz isso."""
        job, st, r, bank, plan, term = self.job, self.st, self.r, self.bank, self.plan, self.term
        assert plan is not None
        r["focus"] = render_focus(term, self.sense_text(), plan, st, (r.get("blocos") or {}).get(term) or {},
                                  self.tagged("foco"), {item["id"]: item["text"] for item in bank.export() if item.get("text")},
                                  canon=(r.get("canon") or {}).get("items") or [])
        job.touch_result()


def render_focus(term: str, sense: str, plan: dict[str, Any], st: dict[str, Any], blocks: dict[str, Any],
                 trace: Any, texts: dict[str, str], *, canon: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    perguntas = {f"q{i}": q for i, q in enumerate(plan.get("perguntas") or [], 1)}
    out: dict[str, Any] = {"intencao": plan["intencao"], "recorte": plan.get("recorte") or "",
                           "perguntas": list(perguntas.values()), "content": "", "note": "", "done": True}
    data: dict[str, Any] = {}
    valid: set[str] = set()
    sources: dict[str, str] = {}
    texto = ""
    canon = canon or []
    fixed = {item["id"] for item in canon if item.get("id") and item.get("pinned")}
    try:
        texto, valid = itens_dos_blocos(blocks)
        out["reading"] = {"blocos": texto.count("## "), "citacoes": len(valid)}
        sources = _focus_sources(canon, plan.get("termos_foco") or [], texts, perguntas)
        valid.update(sources)
        if not texto and not sources:
            out["note"] = "Sem blocos da Compreensão para este conceito: falta evidência para redigir o foco."
        elif not valid:
            out["note"] = "Os blocos selecionados não oferecem referências para responder ao foco."
        else:
            model, effort = card_model("foco", st)
            focus = plan_focus({**plan, "perguntas": [f"{cid}: {q}" for cid, q in perguntas.items()]},
                               st.get("porteiraTyped") or "")
            raw = ms.llm(with_citations(FOCO_SYSTEM, True), foco_user(term, sense, focus, texto, sources, fixed=fixed),
                         model=model, effort=effort, verbosity="medium", rag=False, trace=trace,
                         hedge_after=60, response_schema=FOCO_SCHEMA, cache=_cache_mode(st))
            decoded = json.loads(raw)
            if not isinstance(decoded, dict):
                raise ValueError("Formato inesperado na resposta ao foco.")
            data = decoded
    except Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001
        log.warning("Foco de %r falhou", term, exc_info=True)
        out["error"] = str(exc)[:300]
    supplied: dict[str, list[dict[str, Any]]] = {}
    duplicate: set[str] = set()
    for item in data.get("respostas") or []:
        cid = item.get("id")
        if cid in perguntas:
            if cid in supplied:
                duplicate.add(cid)
            supplied[cid] = item.get("afirmacoes") or []
    inputs: list[tuple[str, list[str]]] = []
    prompts = []
    groups: dict[str, slice] = {}
    removed = 0
    for cid, entries in [("", data.get("sintese") or []),
                         *((cid, supplied.get(cid, []) if cid not in duplicate else []) for cid in perguntas)]:
        start = len(inputs)
        for item in entries:
            text = CITE_RE.sub("", str(item.get("texto") or "")).strip()
            if not text:
                continue
            refs = list(dict.fromkeys(item.get("fontes") or []))
            allowed = [ref for ref in refs if ref in valid]
            removed += len(refs) - len(allowed)
            inputs.append((f"{text} [{', '.join(allowed)}]" if allowed else text, allowed))
            prompts.append(perguntas.get(cid, ""))
        groups[cid] = slice(start, len(inputs))
    if removed:
        out["citacoesRemovidas"] = removed
    grounded = evidence.check_texts(inputs, texts, prompts=prompts, whole=True, joint=True, stage="foco.sustentacao")
    additions = {}
    reviewed = {}
    recovered = {}
    retry = {cid: q for cid, q in perguntas.items()
             if grounded[groups[cid]] and evidence.publication_state(grounded[groups[cid]]) != "respondida"}
    if retry and sources and not out.get("error"):
        confirmed = {cid: [row for row in grounded[groups[cid]] if row["text"]] for cid in retry}
        reviewed, recovered = _review(term, sense, retry, confirmed, st, trace, sources, fixed, texts)
        out["revisao"] = {"perguntas": list(retry), "confirmadas": list(reviewed)}
    if perguntas and valid and not out.get("error"):
        drafts = {cid: [row for row in reviewed.get(cid, grounded[groups[cid]]) if row["text"]] for cid in perguntas}
        additions, out["cobertura"] = _coverage(perguntas, drafts, blocks, texts, recovered)
    summary = normalize_cite_punctuation(" ".join(row["text"] for row in grounded[groups[""]] if row["text"]))
    sections = [f"### Síntese\n{summary}"] if summary else []
    out["respostas"] = []
    for cid, pergunta in perguntas.items():
        checked = [*reviewed.get(cid, grounded[groups[cid]]), *additions.get(cid, [])]
        body = normalize_cite_punctuation(" ".join(row["text"][:1].upper() + row["text"][1:] for row in checked if row["text"]))
        estado = evidence.publication_state(checked, failed=bool(out.get("error")))
        display = body or ("A resposta a esta pergunta não pôde ser confirmada."
                           if estado == "indisponivel" else "Os trechos não respondem a esta pergunta.")
        if estado == "parcial":
            display += "\n\n*Parte da resposta ficou sem confirmação nos trechos citados.*"
        out["respostas"].append({"id": cid, "pergunta": pergunta, "estado": estado, "texto": display})
        sections.append(f"### {pergunta}\n{display}")
    if not summary and not any(row["estado"] in ("respondida", "parcial") for row in out["respostas"]):
        if evidence.publication_state(grounded, failed=bool(out.get("error"))) == "indisponivel":
            out["note"] = "A resposta ao foco não pôde ser verificada."
        elif valid:
            out["note"] = "Os trechos selecionados não sustentam uma resposta ao foco."
    out["content"] = "\n\n".join(sections)
    return out

"""Helpers puros extraídos da orquestração multi-conceito (`run_multi.py`):
preparação de consultas por subpergunta, seleção/conferência de evidências e montagem de respostas verificadas.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Callable

from . import evidence, mainserver as ms
from .citations import CITE_RE, ids_in, normalize_cite_punctuation, verify
from .prompts_multi import relacao_blocos, relacao_definition
from .prompts_multi import RELACAO_BLOCOS, first_sentence
from .thesaurus.text import is_stopword
from .textutil import norm, plain

AnswerReview = Callable[[dict[str, str], dict[str, str]], list[dict[str, Any]]]
log = logging.getLogger("deepresearch.relacao")


def question_queries(anchors: tuple[str, ...], question: str, forms: dict[str, str]) -> list[str]:
    own = set(norm(" ".join(anchors)).split())
    words = re.findall(r"[^\W\d_]+", norm(question))
    stems = list(dict.fromkeys(word[:6] + "*" for word in words
                              if len(word) >= 6 and word not in own and not is_stopword(word)))[:5]
    if not anchors or not stems:
        return []
    prefix = " & ".join(forms[part] for part in anchors) + " & "
    pairs = [prefix + a + " & " + b for a, b in zip(stems, stems[1:])]
    return [*pairs, prefix + "(" + " | ".join(stems) + ")"]


def checked_answers(raw: list[dict[str, Any]], questions: dict[str, str], scope: set[str], texts: dict[str, str],
                     scoped: dict[str, set[str]]) -> dict[str, list[dict[str, Any]]]:
    answers: dict[str, list[list[dict[str, Any]]]] = {}
    for item in raw:
        if item.get("id") in questions:
            answers.setdefault(item["id"], []).append(item.get("afirmacoes") or [])
    inputs: list[tuple[str, list[str]]] = []
    prompts = []
    groups = {}
    for cid, question in questions.items():
        start = len(inputs)
        supplied = answers.get(cid, [])
        for item in supplied[0] if len(supplied) == 1 else []:
            text = CITE_RE.sub("", str(item.get("texto") or "")).strip()
            if text:
                allowed = scoped.get(cid, scope)
                refs = list(dict.fromkeys(ref for ref in (item.get("fontes") or []) if ref in allowed))
                inputs.append((f"{text} [{', '.join(refs)}]" if refs else text, refs))
                prompts.append(question)
        groups[cid] = slice(start, len(inputs))
    checked = evidence.check_texts(inputs, texts, prompts=prompts, joint=True, whole=True,
                                   stage="relacao.perguntas.sustentacao")
    return {cid: checked[span] for cid, span in groups.items()}


def answer_coverage(questions: dict[str, str], bodies: dict[str, str], assessed: set[str]) -> dict[str, bool]:
    checks = [{"type": "predicate", "name": cid, "instructions": f"Pergunta: {questions[cid]}\nResposta: {bodies[cid]}"}
              for cid in questions if cid in assessed and bodies.get(cid)]
    if not checks:
        return {}
    try:
        with ms.decision_stage("relacao.perguntas.cobertura"):
            verdicts = ms.decide("Responda sim se a resposta cobre todas as partes expressas da pergunta. "
                                 "Dê atenção à conclusão pedida, aos lados da comparação e às condições. "
                                 "Ignore detalhes que não foram solicitados. A sustentação foi verificada.", checks)
    except ms.SERVICE_ERRORS:  # sem a Decisions, nenhuma resposta conta como completa
        ms.check_cancelled()
        return {}
    except Exception:
        ms.check_cancelled()
        log.exception("Cobertura das respostas da Relação falhou")
        return {}
    return {v["name"]: v["probability"] >= 0.8 for v in verdicts if v.get("type") == "predicate"
            and v.get("name") in assessed and isinstance(v.get("probability"), (int, float))
            and (v["probability"] >= 0.8 or v["probability"] <= 0.2)}


def relation_answers(raw: list[dict[str, Any]], questions: dict[str, str], scope: set[str],
                      texts: dict[str, str], *, scoped: dict[str, set[str]] | None = None,
                      omitted: dict[str, list[str]] | None = None, review: AnswerReview | None = None) -> dict[str, Any]:
    scoped = scoped or {}
    units_by_q = checked_answers(raw, questions, scope, texts, scoped)
    bodies = {cid: " ".join(row["text"] for row in units if row["text"]) for cid, units in units_by_q.items()}
    assessed = {cid for cid in questions if review is not None or cid in scoped}
    coverage = answer_coverage(questions, bodies, assessed)
    retry = {cid: question for cid, question in questions.items()
             if review is not None and scoped.get(cid, scope) and coverage.get(cid) is not True}
    if retry and review is not None:
        with_candidates = checked_answers(review(retry, bodies), retry, scope, texts, scoped)
        combined = {}
        for cid, rows in with_candidates.items():
            existing = {norm(CITE_RE.sub("", row["text"])) for row in units_by_q[cid] if row["text"]}
            added = []
            for row in rows:
                key = norm(CITE_RE.sub("", row["text"]))
                if key and key not in existing:
                    existing.add(key)
                    added.append(row)
            if added:
                units_by_q[cid] = [*added, *units_by_q[cid]]
                combined[cid] = " ".join(row["text"] for row in units_by_q[cid] if row["text"])
        bodies.update(combined)
        coverage.update(answer_coverage(questions, combined, set(combined)))
    items = []
    for cid, question in questions.items():
        units = units_by_q[cid]
        body = bodies[cid]
        refs = sorted(ids_in(body))
        status = evidence.publication_state(units)
        missing = (omitted or {}).get(cid, [])
        if not body:
            body = "A resposta não pôde ser confirmada nos trechos selecionados."
        elif coverage.get(cid) is True and not missing:
            status = "respondida"
        elif status == "parcial" or coverage.get(cid) is False or missing:
            status = "parcial"
            body += " *Os trechos sustentam apenas parte da resposta.*"
        elif cid in assessed and coverage.get(cid) is None:
            status = "parcial"
            body += " *A cobertura integral desta pergunta não pôde ser confirmada.*"
        if missing:
            body += " Alvos fora do limite desta pergunta: " + ", ".join(missing) + "."
        items.append({"titulo": question, "texto": normalize_cite_punctuation(body), "tipo": "descricao",
                      "origem": "relacao", "citacoes": refs, "estado": status})
    return {"bloco": "perguntas", "nome": "Respostas às perguntas da pesquisa", "itens": items,
            "base": sorted(scope), "fraca": False, "origens": ["relacao"], "meta": {}}


def relacao_verificada(data: dict[str, Any], rel_ids: list[str], individuais: set[str],
                        texts: dict[str, str], questions: dict[str, str] | None = None, *,
                        scoped: dict[str, set[str]] | None = None,
                        omitted: dict[str, list[str]] | None = None,
                        review: AnswerReview | None = None,
                        nucleos: dict[str, str] | None = None) -> tuple[str, dict[str, Any], dict[str, Any]]:
    """`nucleos`: a definição nuclear de cada conceito, já conferida nos blocos dele; supre a distinção que faltar."""
    estado = data.get("estado")
    if estado not in ("documentada", "inferida") or (estado == "documentada" and not rel_ids):
        estado = "insuficiente"
    diretos = set(rel_ids)
    relacionais = diretos if estado == "documentada" else individuais if estado == "inferida" else set()
    definition = data.get("definologia") or {}
    vetted: dict[str, Any] = {"definologia": {"relacao": "", "nomes": "", "conceitos": []}}
    pending: list[tuple[dict[str, Any], str, str, set[str]]] = []
    inferred: list[tuple[dict[str, Any], str, str, set[str]]] = []
    checked_relation = []
    cortadas: list[dict[str, Any]] = []

    def enqueue(target: dict[str, Any], key: str, text: Any, scope: set[str], infer: bool = False) -> None:
        if isinstance(text, str) and text.strip() and scope:
            (inferred if infer else pending).append((target, key, text, scope))

    if estado == "documentada":
        for key in ("relacao", "nomes"):
            enqueue(vetted["definologia"], key, definition.get(key), diretos)
    for item in definition.get("conceitos") or []:
        part = {"conceito": item.get("conceito"), "texto": ""}
        enqueue(part, "texto", item.get("texto"), individuais)
        vetted["definologia"]["conceitos"].append(part)
    scopes = {}
    for bid, _, label, _ in RELACAO_BLOCOS:
        scope = individuais if bid == "distincoes" else relacionais
        scopes[bid] = sorted(scope)
        raw = data.get(bid) or []
        vetted[bid] = []
        for item in ([raw] if isinstance(raw, dict) else raw)[:{"natureza": 1, "contatos": 6, "estudo": 4}.get(bid)]:
            row = {label: item.get(label), "texto": ""}
            enqueue(row, "texto", item.get("texto"), scope, estado == "inferida" and bid != "distincoes")
            vetted[bid].append(row)
    for queue, is_inference in ((pending, False), (inferred, True)):
        if queue:
            inputs = [verify(text, scope)[:2] for _, _, text, scope in queue]
            subjects = [str(target.get("conceito") or "") for target, _, _, _ in queue]
            for (target, key, text, _), (_, refs), result in zip(queue, inputs, evidence.check_texts(
                    inputs, texts, inference=is_inference, subjects=subjects, stage="relacao.sustentacao")):
                target[key] = normalize_cite_punctuation(result["text"])
                if not result["text"] and any(target is row for row in vetted["distincoes"]):
                    cortadas.append({"conceito": target.get("conceito"), "texto": text, "citacoes": ids_in(text),
                                     "noEscopo": refs, "veredito": result["claims"]})
                if (target is vetted["definologia"] and key == "relacao") or any(
                        target is row for bid in ("natureza", "contatos") for row in vetted[bid]):
                    checked_relation.append(result)
    escritas = len(vetted["distincoes"])
    supridas = _supre_distincoes(vetted["distincoes"], nucleos or {}, individuais)
    blocks = relacao_blocos(vetted, bases=scopes)
    if "distincoes" in blocks:  # o que o modelo escreveu e o que a conferência cortou, para o diagnóstico
        blocks["distincoes"]["meta"].update(escritas=escritas, cortadas=cortadas, daDefinicaoNuclear=supridas)
    if not (vetted["definologia"]["relacao"] or blocks.get("natureza") or blocks.get("contatos")):
        estado = "indisponivel" if evidence.publication_state(checked_relation) == "indisponivel" else "insuficiente"
        blocks.pop("estudo", None)
        vetted["definologia"]["nomes"] = ""
    editorial = relacao_definition(vetted) or {"text": "", "parts": []}
    if estado == "documentada" and not editorial["text"] and blocks.get("natureza"):
        editorial["resumo"] = first_sentence(blocks["natureza"]["itens"][0]["texto"])
    if questions:
        scope = individuais | diretos | set().union(*(scoped or {}).values())
        answers = relation_answers(data.get("respostas") or [], questions, scope, texts, scoped=scoped, omitted=omitted,
                                    review=review)
        blocks = {"perguntas": answers, **blocks}
    return estado, blocks, editorial


def _supre_distincoes(rows: list[dict[str, Any]], nucleos: dict[str, str], individuais: set[str]) -> list[str]:
    """Cada conceito com a sua distinção: a que o modelo não escreveu, ou que a conferência cortou, vem da definição
    nuclear do conceito, se ela só cita trechos dos conceitos."""
    present = {norm(str(row.get("conceito") or "")) for row in rows if row.get("texto")}
    rows[:] = [row for row in rows if row.get("texto")]
    supplied = []
    for concept, definition in nucleos.items():
        text = str(definition or "").strip().rstrip(";,: ")
        refs = ids_in(text)
        if norm(concept) in present or not text or not refs or not set(refs) <= individuais:
            continue
        rows.append({"conceito": concept, "texto": normalize_cite_punctuation(text if text.endswith((".", "!", "?"))
                                                                              else f"{text}.")})
        supplied.append(concept)
    return supplied


def shared_canon(slots: list[dict[str, Any]]) -> None:
    """A base canônica da consulta (lote 4): a união das canônicas dos conceitos, cada uma com a cota do termo sozinho
    (o teto dos Ajustes). Um trecho que serve a mais de um conceito tem um número só [T#] (o banco o reconhece) e
    leva a marca de todos eles (`concepts`); `stats.shared` conta esses trechos em cada conceito."""
    of: dict[str, list[str]] = {}
    for slot in slots:
        for it in (slot.get("canon") or {}).get("items") or []:
            if it.get("id") and slot["term"] not in of.setdefault(it["id"], []):
                of[it["id"]].append(slot["term"])
    for slot in slots:
        canon = slot.get("canon") or {}
        n = 0
        for it in canon.get("items") or []:
            names = of.get(it.get("id") or "", [])
            if len(names) > 1:
                it["concepts"] = names
                n += 1
        if n:
            canon.setdefault("stats", {})["shared"] = n


def derived_definologia(it: dict[str, Any], part: str) -> bool:
    """A Definologia de outro verbete cujo título contém o conceito («Recin Grupal» para «Recin»): define o derivado,
    não o conceito; a nota da IA, mesmo com a pergunta estrita, ainda a punha entre as melhores definições."""
    title = norm(plain(str(it.get("title") or "")))
    words, own = title.split(), norm(part).split()
    if not own or title == norm(part) or not all(w in words for w in own):
        return False
    return plain(str(it.get("text") or "")).lstrip(" *_").lower().startswith("definologia")

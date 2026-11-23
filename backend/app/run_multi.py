"""Consulta com vários conceitos: cada conceito («cada um»), a Terminologia de cada um e a relação entre eles."""
from __future__ import annotations

import json
import re
import time
from concurrent.futures import Future
from typing import Any, Callable

from . import bases, bloco, blocos_run, tematica, bridge, cards as cards_mod, clusters, durations, evidence, funnel, orchestrator, rare as rare_mod
from . import interpret, mainserver as ms
from .citations import CITE_RE, ids_in, normalize_cite_punctuation, prompt_ids, verify
from .config import DEFAULTS
from .prompts import (FOCO_SCHEMA, RELACAO_SCHEMA, RELACAO_SYSTEM, blocos_markdown, canon_system, plan_focus,
                      relacao_blocos, relacao_definition, relacao_user, with_citations)
from .prompts_multi import RELACAO_BLOCOS, _first_sentence
from .encyclopedia import ec_index
from .rerank import _concept_blocks, sense_input
from .run_concept import public_base
from .run_common import (CARD_PART, _form_pats, by_source as concept_sources, _matched_form, _unlabeled, EC_INDEXES, FAMILY_MAX, LAYER_FORMS, LAYER_KINDS, MULTI_TYPICAL_MS,
                         REL_DEF_ASPECTS, REL_DEF_PREF_MIN, REL_DEF_Q, REL_Q, REL_Q_PLAN, REL_SEM_WAIT, SECTIONS_MULTI_TYPICAL_MS, TABLES_SHARE, bank_entries, definologia_entry,
                         log, reading_of, thesaurus_funnel_forms)
from .steps import (_cache_mode, _comparison_tables, _entries_text, _find_definologia, _lexical_item,
                    _module_payload, _pretty_label, _semantic_as_sources, Cancelled, card_model,
                    lexical_query, pair_verbetes)
from .thesaurus.text import is_stopword
from .textutil import contains_term, is_boolean, norm, plain, term_regexes


def _question_queries(anchors: tuple[str, ...], question: str, forms: dict[str, str]) -> list[str]:
    own = set(norm(" ".join(anchors)).split())
    words = re.findall(r"[^\W\d_]+", norm(question))
    stems = list(dict.fromkeys(word[:6] + "*" for word in words
                              if len(word) >= 6 and word not in own and not is_stopword(word)))[:5]
    if not anchors or not stems:
        return []
    prefix = " & ".join(forms[part] for part in anchors) + " & "
    pairs = [prefix + a + " & " + b for a, b in zip(stems, stems[1:])]
    return [*pairs, prefix + "(" + " | ".join(stems) + ")"]


def _checked_answers(raw: list[dict[str, Any]], questions: dict[str, str], scope: set[str], texts: dict[str, str],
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


AnswerReview = Callable[[dict[str, str], dict[str, str]], list[dict[str, Any]]]


def _relation_answers(raw: list[dict[str, Any]], questions: dict[str, str], scope: set[str],
                      texts: dict[str, str], *, scoped: dict[str, set[str]] | None = None,
                      omitted: dict[str, list[str]] | None = None, review: AnswerReview | None = None) -> dict[str, Any]:
    scoped = scoped or {}
    units_by_q = _checked_answers(raw, questions, scope, texts, scoped)
    bodies = {cid: " ".join(row["text"] for row in units if row["text"]) for cid, units in units_by_q.items()}
    assessed = {cid for cid in questions if review is not None or cid in scoped}
    coverage = _answer_coverage(questions, bodies, assessed)
    retry = {cid: question for cid, question in questions.items()
             if review is not None and scoped.get(cid, scope) and coverage.get(cid) is not True}
    if retry and review is not None:
        with_candidates = _checked_answers(review(retry, bodies), retry, scope, texts, scoped)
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
        coverage.update(_answer_coverage(questions, combined, set(combined)))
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
        items.append({"titulo": question, "texto": normalize_cite_punctuation(body), "tipo": "descricao", "origem": "relacao", "citacoes": refs,
                      "estado": status})
    return {"bloco": "perguntas", "nome": "Respostas às perguntas da pesquisa", "itens": items,
            "base": sorted(scope), "fraca": False, "origens": ["relacao"], "meta": {}}


def _answer_coverage(questions: dict[str, str], bodies: dict[str, str], assessed: set[str]) -> dict[str, bool]:
    checks = [{"type": "predicate", "name": cid, "instructions": f"Pergunta: {questions[cid]}\nResposta: {bodies[cid]}"}
              for cid in questions if cid in assessed and bodies.get(cid)]
    if not checks:
        return {}
    try:
        with ms.decision_stage("relacao.perguntas.cobertura"):
            verdicts = ms.decide("Responda sim se a resposta cobre todas as partes expressas da pergunta. "
                                 "Dê atenção à conclusão pedida, aos lados da comparação e às condições. "
                                 "Ignore detalhes que não foram solicitados. A sustentação foi verificada.", checks)
    except Exception:
        ms.check_cancelled()
        return {}
    return {v["name"]: v["probability"] >= 0.8 for v in verdicts if v.get("type") == "predicate"
            and v.get("name") in assessed and isinstance(v.get("probability"), (int, float))
            and (v["probability"] >= 0.8 or v["probability"] <= 0.2)}


def _relacao_verificada(data: dict[str, Any], rel_ids: list[str], individuais: set[str],
                       texts: dict[str, str], questions: dict[str, str] | None = None, *,
                       scoped: dict[str, set[str]] | None = None,
                       omitted: dict[str, list[str]] | None = None,
                       review: AnswerReview | None = None) -> tuple[str, dict[str, Any], dict[str, Any]]:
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
            for (target, key, _, _), result in zip(queue, evidence.check_texts(
                    inputs, texts, inference=is_inference, stage="relacao.sustentacao")):
                target[key] = normalize_cite_punctuation(result["text"])
                if (target is vetted["definologia"] and key == "relacao") or any(
                        target is row for bid in ("natureza", "contatos") for row in vetted[bid]):
                    checked_relation.append(result)
    blocks = relacao_blocos(vetted, bases=scopes)
    if not (vetted["definologia"]["relacao"] or blocks.get("natureza") or blocks.get("contatos")):
        estado = "indisponivel" if evidence.publication_state(checked_relation) == "indisponivel" else "insuficiente"
        blocks.pop("estudo", None)
        vetted["definologia"]["nomes"] = ""
    editorial = relacao_definition(vetted) or {"text": "", "parts": []}
    if estado == "documentada" and not editorial["text"] and blocks.get("natureza"):
        editorial["resumo"] = _first_sentence(blocks["natureza"]["itens"][0]["texto"])
    if questions:
        scope = individuais | diretos | set().union(*(scoped or {}).values())
        answers = _relation_answers(data.get("respostas") or [], questions, scope, texts, scoped=scoped, omitted=omitted,
                                    review=review)
        blocks = {"perguntas": answers, **blocks}
    return estado, blocks, editorial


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


class MultiSteps:
    """Etapas da `ResearchRun` (research.py); o estado é o dela."""

    # -- vários conceitos ------------------------------------------------------------
    def start_multi(self) -> None:
        """Cada conceito ganha dossiê, seções e termos associados próprios, e a relação entre eles vem dos
        parágrafos em que aparecem juntos. Tudo corre em paralelo à busca principal."""
        self.search_ids = [x for x in self.sources if x["indexId"] in self.selected]
        self.job.step("canonica", "running", "Lendo os trechos de cada conceito e da relação entre eles…")
        # vários conceitos em paralelo, sem andamento por dentro: estimado pela duração aprendida
        self.multi_key = "dossie-multi:" + ":".join(card_model("relacao", self.st))
        self.multi_t0 = time.perf_counter()
        self.job.estimate("canonica", 0.0, durations.typical(self.multi_key, MULTI_TYPICAL_MS))
        self.job.step("modulos", "running", "Gerando as seções de cada conceito…")
        tables = bool(self.st.get("comparisonTables", DEFAULTS["comparisonTables"]))
        self.sections_key = "modulos-multi:" + ":".join(card_model("sinonimia", self.st))
        self.sections_t0 = time.perf_counter()
        self.job.estimate("modulos", 0.0, durations.typical(self.sections_key, SECTIONS_MULTI_TYPICAL_MS),
                          TABLES_SHARE if tables else 0.95)
        self.start_concept_synonyms()
        job_of = self.part_job if self.multi_mode == "each" else self.terms_job
        self.part_futs = [self.pool.submit(job_of, i, p) for i, p in enumerate(self.parts)]
        self.rel_fut = self.pool.submit(self.relation_job)


    def start_concept_synonyms(self) -> None:
        """Estudando a ideia: os sinônimos de mesmo sentido de cada conceito, pedidos à IA uma vez só, logo no início
        e com a intenção da pesquisa; o dossiê do conceito, a relação, as vitrines e a aba Thesaurus leem os mesmos."""
        self.part_syn: dict[str, Any] = {}
        # 1.5.037 (ADR 0003, etapa 4): o campo de cada conceito pela triagem da porteira ({synonyms, off, info})
        self.part_field: dict[str, dict[str, Any]] = {}
        if not rare_mod.field_on(self.st):
            return
        ids = [s["indexId"] for s in self.search_ids]
        ctx = (self.plan or {}).get("intencao") or ""
        given = {norm(c.get("termo") or ""): c for c in self.st.get("concepts") or [] if isinstance(c, dict)}

        def one(p: str) -> list[dict[str, Any]]:
            from . import triagem

            CARD_PART.set(p)  # a chamada vai para o verso dos cards do conceito
            mine = given.get(norm(p))
            syn = [] if mine is not None else rare_mod.field_synonyms(
                p, ctx, ids, [p, *thesaurus_funnel_forms(p, ids)], {**self.st, "fieldForms": None},
                trace=self.tagged("sinonimos"), cache=_cache_mode(self.st))
            try:
                got = triagem.concept_field(p, syn, ids, sense=(mine or {}).get("acepcao") or ctx, given=mine)
            except Exception:  # noqa: BLE001 — sem a triagem, o conceito segue com os sinônimos da IA, como antes
                log.warning("Triagem do conceito %r indisponível", p, exc_info=True)
                got = {"synonyms": syn, "off": set(), "info": {"from": "sem triagem", "fora": [], "asked": 0}}
            self.part_field[p] = got
            return got["synonyms"]

        self.part_syn = {p: self.pool.submit(one, p) for p in self.parts if not is_boolean(p)}


    def concept_off(self, part: str) -> set[str]:
        """As formas fora da busca deste conceito (a triagem dele ou a porteira), além das desmarcadas na porteira."""
        self.concept_synonyms(part)  # o campo do conceito chega com os sinônimos
        return set(rare_mod.off_forms(self.st)) | set((getattr(self, "part_field", {}).get(part) or {}).get("off") or ())

    def concept_synonyms(self, part: str, wait: float | None = None) -> list[dict[str, Any]]:
        """Os sinônimos do conceito (vazio sem o campo semântico ou se a IA falhou); `wait`: o máximo de espera, em s."""
        fut = self.part_syn.get(part)
        if fut is None:
            return []
        try:
            return fut.result(timeout=wait)
        except TimeoutError:
            raise
        except Exception:  # noqa: BLE001 — sem os sinônimos, segue com o conceito e as formas do Thesaurus
            log.warning("Sinônimos de %r indisponíveis", part, exc_info=True)
            return []


    def once(self, cache: dict[str, Future], key: str, make) -> Any:
        """O resultado de `make()`, feito uma vez por chave na pesquisa (quem chega depois espera o primeiro)."""
        with self.feed_lock:
            fut = cache.get(key)
            mine = fut is None
            if mine:
                fut = cache[key] = Future()
        if mine:
            try:
                fut.set_result(make())
            except Exception as exc:  # noqa: BLE001 — quem espera recebe o mesmo erro
                fut.set_exception(exc)
        return fut.result()


    def concept_verbete(self, part: str) -> dict[str, Any] | None:
        """O verbete homônimo do conceito, procurado uma vez na pesquisa (o conceito, a relação e a Neologia o leem)."""
        return self.once(self.verbete_cache, norm(part), lambda: _find_definologia(part, part, ec_index(self.selected)))


    def concept_entrada(self, part: str) -> dict[str, Any]:
        """A base de entrada do conceito, formada uma vez (o conceito e a relação a leem): {entries, more, forms, syn}."""
        return self.once(self.entrada_cache, norm(part), lambda: self.form_entrada(part))


    def form_entrada(self, part: str) -> dict[str, Any]:
        """A base de entrada de um conceito de «cada um», como a do termo sozinho (lote 4, A02): os parágrafos da busca
        léxica dele (já com nota e aspecto), as formas do Thesaurus (núcleo; estudando a ideia, também a Família e a
        Vizinhança), os sinônimos de mesmo sentido, a busca semântica do conceito e a parte dele na busca semântica da
        pesquisa. Os que ainda não têm nota a recebem aqui, com a pergunta do conceito: cada parágrafo é avaliado uma
        vez, numa escala só."""
        st = self.st
        part_q = lexical_query(part, part, st)[0]
        boolean = is_boolean(part_q)
        field = rare_mod.field_on(st) and not boolean
        self.handoffs.get("notas", "")
        lexical = sorted(self.part_rated.get(part) or [], key=self.stable_key)  # a ordem das obras, não a das threads

        def one(src: dict[str, Any]) -> list[funnel.Entry]:
            try:
                _, _, _, items = self.run_query(src, part_q, part, self.n)
            except Exception:  # noqa: BLE001 — o dossiê segue com as demais obras
                log.warning("Trechos de %r em %s indisponíveis", part, src["indexId"], exc_info=True)
                return []
            label = _pretty_label(src["label"])
            return [{"source": label, "indexId": src["indexId"], "item": it} for it in items]

        if lexical or self.lex_srcs:
            entries = [{**e, "item": dict(e["item"])} for e in lexical]
        else:  # pesquisa só semântica: o conceito busca os seus parágrafos aqui
            with ms.ContextPool(max_workers=6) as ex:
                entries = [e for rows in ex.map(one, self.search_ids) for e in rows]
        ids = [s["indexId"] for s in self.search_ids]
        off = self.concept_off(part)  # desmarcadas na porteira e as «fora» da triagem do conceito (1.5.037)
        have = {norm(part)}

        def fresh(forms: list[str]) -> list[str]:
            out = [f for f in forms if norm(f) not in have and norm(f) not in off]
            have.update(norm(f) for f in out)
            return out

        forms = fresh(thesaurus_funnel_forms(part, ids)) if not boolean else []
        # estudando a ideia, como no termo sozinho: a Família e a Vizinhança do Thesaurus (respeitando `familyMax`)
        fam_limit = max(1, int(st.get("familyMax") or FAMILY_MAX))
        layers = {
            x: fresh(thesaurus_funnel_forms(part, ids, LAYER_KINDS[x], fam_limit if x == "familia" else LAYER_FORMS))
            for x in LAYER_KINDS
        } if field else {}
        syn = [x for x in self.concept_synonyms(part) if norm(x["form"]) not in have and norm(x["form"]) not in off] if not boolean else []
        groups = self.form_groups(forms, layers, [x["form"] for x in syn])
        more: list[funnel.Entry] = []
        if any(fs for _, fs, _ in groups):
            def extra(src: dict[str, Any]) -> list[funnel.Entry]:
                seen = {e["item"]["row"] for e in entries if e["indexId"] == src["indexId"]}
                label = _pretty_label(src["label"])
                rows = self.collect_source_extras(src, part, groups, seen)
                return [{"source": label, "indexId": src["indexId"], "item": it} for it in rows]

            with ms.ContextPool(max_workers=6) as ex:
                more = [e for rows in ex.map(extra, self.search_ids) for e in rows]
        # a busca semântica do conceito (estudando a ideia) e a parte dele na semântica da pesquisa: os trechos que a
        # léxica não trouxe
        sem = self.semantic_entries(rare_mod.semantic(part, (self.plan or {}).get("intencao") or "", ids), part, part) if field else []
        sem += self.relation_semantic({p: self.relation_forms(p) for p in self.parts})[1].get(part, [])
        candidates = self.merge_concept_candidates(entries, more, sem)
        self.rate_concept_items(part, [e["item"] for e in candidates
                                       if e["item"].get("relevance") is None and "aspects" not in e["item"]
                                       and not e["item"].get("ratingStatus")])
        return {"entries": candidates, "more": len(candidates) - len(entries), "forms": forms + [f for fs in layers.values() for f in fs],
                "syn": syn}


    def part_job(self, i: int, part: str) -> None:
        CARD_PART.set(part)  # as chamadas deste conceito vão para o verso dos cards dele
        job, bank = self.job, self.bank
        slot = self.r["parts"][i]
        try:
            ctx = self.part_ctx[part].result()  # pedido uma vez, no início (start_context)
            slot["definologia"] = self.concept_verbete(part)
            job.step("definologia", "done", "Um verbete por conceito")
            # lote 4 (A02): a base de entrada do conceito é formada como a do termo sozinho, uma vez (a relação lê a mesma)
            got = self.concept_entrada(part)
            entries = got["entries"]
            if got["syn"]:
                slot["fieldSynonyms"] = got["syn"]
            if got["forms"]:
                slot["funnelForms"] = got["forms"]
            # a numeração na ordem dos conceitos: o anterior numera a sua base primeiro (verbete, glossário, canônica)
            if i:
                self.handoffs.get(bases.CANONICA, self.parts[i - 1])
            pinned = [definologia_entry(slot["definologia"])] if slot["definologia"] else []
            if pinned:  # o verbete antes do glossário na numeração
                bank.add(pinned[0]["source"], pinned[0]["item"], pinned[0]["indexId"])
            slot["glossary"] = self.glossary_slot(ctx, part)
            other = slot["glossary"].pop("_other")
            gl_text = slot["glossary"]["context"]
            if not other:  # a entrada mais próxima, outra, informa o sentido mas não entra fixa na base
                pinned += bank_entries(gl_text, bank)
            defin_text = plain(slot["definologia"]["text"]) if slot["definologia"] else ""
            base = self.canon(part, entries, pinned)
            slot["canon"] = base["public"]
            reading = slot["reading"] = reading_of(base, got["more"])
            # o sentido (o card da Canônica): o mesmo núcleo da pesquisa única (run_concept.concept_sense)
            sense, slot["sense"] = self.concept_sense(
                part, defin_text or gl_text, ["verbete"] if defin_text else ["glossario"] if gl_text else [], base)
            prefix = canon_system(part, sense, base["text"], base["read"], True)  # a temática geral
            has_sense = bool(pinned or gl_text)
            # o mesmo caminho do termo simples: a Compreensão sai dos blocos (ADR 0005), em segundo plano
            job.touch_result()
            job.check()

            def put(key: str, payload: dict[str, Any]) -> None:
                bloco.capture(self, part, key, payload)  # ADR 0004, fase 4a (result.blocos)
                slot["modules"][key] = payload
                job.touch_result()

            no_ev = not (base["found"] or has_sense)
            reading["sections"] = self.cards(
                part, prefix, sense, base, put, no_evidence=no_ev,
                rel_block=self.relations_block(part),
                assoc=lambda: self.run_associated(part), label=f"{part}: ",
                specialty=(slot["definologia"] or {}).get("especialidade") or "")
        except Cancelled:
            raise
        except Exception as exc:  # noqa: BLE001
            log.warning("Conceito %r falhou", part, exc_info=True)
            slot["error"] = str(exc)[:300]
            job.touch_result()
        finally:  # sem canônica (erro, cancelamento): o conceito seguinte e a relação não esperam por ela
            self.handoffs.put(bases.CANONICA, part, None)


    def terms_job(self, i: int, part: str) -> None:
        """Pesquisa só da relação: a Terminologia de cada conceito (as seções que leem só a palavra, sem o corpus)."""
        CARD_PART.set(part)
        slot = self.r["parts"][i]
        wanted = {norm(t) for t in self.tab("terminologia").get("termos") or self.parts}
        if norm(part) not in wanted:  # o orquestrador deixou este conceito fora da Terminologia
            slot["skipped"] = True
            return
        keys = [k for k in tematica.card_units(self.order)
                if not tematica.group_members(k, self.order) and tematica.CARDS.get(k, {}).get("reads") == "word"]
        try:
            b: dict[str, str] | None = None
            if self.st.get("termBridge", True):
                verb = self.concept_verbete(part) or {}
                ctx = self.part_ctx[part].result() if part in self.part_ctx else {}
                verb_sense = str(verb.get("text") or verb.get("definologia") or (ctx or {}).get("context") or "").strip()
                if not verb_sense:
                    full_ctx = self.full_glossary_context(part)
                    verb_sense = str(full_ctx.get("context") or "").strip()
                if verb_sense:
                    b = bridge.find(part, verb_sense, self.st, self.tagged("secao:ponte"), _cache_mode(self.st))
                full = self.term_expansion(part)
                parens = [p.strip() for p in re.findall(r"\(([^()]{3,80})\)", verb_sense)] if verb_sense else []
                b = bridge.with_expansion(b, part, ([full] if full else []) + parens)
            with ms.ContextPool(max_workers=len(keys) or 1, thread_name_prefix=f"dr-terms-{i}") as ex:
                futs = {
                    k: ex.submit(
                        _module_payload, k, part, self.st, self.tagged(f"secao:{k}"),
                        extra=bridge.line(k, b, part),
                    )
                    for k in keys
                }
                for k in keys:
                    payload = futs[k].result()
                    if (sh := bridge.shown(k, b)) and not payload.get("error"):
                        payload["bridge"] = sh
                    if payload.get("error"):
                        self.warnings.add(f"Terminologia ({part} · {payload.get('label') or k}): falha na geração ({str(payload['error'])[:120]}).")
                    slot["modules"][k] = payload
                    self.job.detail("modulos", f"{part}: {payload['label']}")
                    self.job._touch()
        except Cancelled:
            raise
        except Exception as exc:  # noqa: BLE001
            log.warning("Terminologia de %r falhou", part, exc_info=True)
            slot["error"] = str(exc)[:300]
            self.warnings.add(f"Terminologia ({part}): falha na geração ({str(exc)[:120]}).")
            self.job._touch()


    def relation_base(self, name: str, chosen: list[funnel.Entry], ids: list[str], entries: list[funnel.Entry],
                      n_pinned: int, floor: float, stats: dict[str, int], k: int, cut: int,
                      card: list[funnel.Entry] | None = None,
                      twins: dict[int, funnel.Entry] | None = None) -> dict[str, Any]:
        """A canônica da relação na aba Canônica: o verbete de cada conceito (fixo), a definição e as características
        de cada um e os parágrafos sobre a relação; dos demais avaliados, os abaixo do corte ficam «abaixo», os iguais a
        um que ficou, «repetido», o resto «fora». `card` («cada um»): a base temática do card da Relação, marcada nos
        trechos (blocks: relacao) — a canônica traz também os parágrafos conjuntos que não couberam nela."""
        in_base = {id(e) for e in chosen}
        fate: dict[int, tuple[str, funnel.Entry | None]] = {}
        for e in entries:
            s = funnel.score10(e)
            twin = (twins or {}).get(id(e))
            fate[id(e)] = (("base", None) if id(e) in in_base else ("abaixo", None) if s is not None and s < floor
                           else ("repetido", twin) if twin is not None else ("fora", None))
        fixed = {id(e) for e in chosen[:n_pinned]}
        out = public_base(name, chosen, ids, entries, fate, fixed, set(), stats, k, True, cut, kind="relation")
        if card is not None:
            of_card = {id(x) for x in card}
            mine = {c for e, c in zip(chosen, ids) if id(e) in of_card}
            out["items"] = [{**x, "blocks": ["relacao"]} if x["id"] in mine else x for x in out["items"]]
            out["card"] = {"key": "relacao", "read": sum(1 for x in out["items"] if x["id"] in mine),
                           "max": cards_mod.card("relacao").maximo,
                           "defs": cards_mod.RELACAO_DEFS}
        return out


    def relation_forms(self, part: str) -> list[str]:
        """O conceito e as variantes, siglas e formas por extenso dele no Thesaurus (as de mais ocorrências nas obras
        lidas): a busca da relação lê o conceito dito de qualquer desses modos (não só a forma exata)."""
        if is_boolean(part):
            return [part]
        own = norm(part)
        extra = [f for f in thesaurus_funnel_forms(part, [s["indexId"] for s in self.search_ids]) if norm(f) != own]
        return [part] + extra


    def relation_semantic(self, forms: dict[str, list[str]]) -> tuple[list[funnel.Entry], dict[str, list[funnel.Entry]]]:
        """Os trechos da busca semântica (já aprovados pela IA) que citam todos os conceitos, em qualquer forma ou
        derivada («megarrecéxis», «megarrecins»): concorrem à base da relação; os que citam um só vão à definição
        dele. Espera a semântica até REL_SEM_WAIT."""
        one: dict[str, list[funnel.Entry]] = {}
        if not self.do_sem or self.sem_raw_future is None:
            return [], one
        deadline = time.monotonic() + REL_SEM_WAIT
        try:  # a etapa final da semântica pode ainda não ter começado: espera a entrega dela
            fut = self.handoffs.get("semantica", "", timeout=REL_SEM_WAIT)
        except TimeoutError:
            return [], one
        if fut is None:
            return [], one
        try:
            items = fut.result(timeout=max(1.0, deadline - time.monotonic()))[1]
        except Exception:  # noqa: BLE001 — sem a semântica, a base fica com a léxica
            return [], one
        keys = {p: [norm(f) for f in fs] + [norm(p)[:5]] for p, fs in forms.items()}
        out: list[funnel.Entry] = []
        for s in _semantic_as_sources({"items": items.get("pool") or items.get("items") or []}):
            for it in s["items"]:
                t = norm(plain(it.get("text") or ""))
                cited = [p for p, ks in keys.items() if any(k and k in t for k in ks)]
                e = {"source": s["label"], "indexId": s["indexId"], "item": {**it, "via": "semantic", "relevance": None}}
                if len(cited) == len(keys):
                    out.append(e)
                elif cited:
                    e["item"]["form"] = cited[0]
                    one.setdefault(cited[0], []).append(e)
        return out, one


    def stable_key(self, e: funnel.Entry) -> tuple[int, int, str]:
        """A ordem estável de um trecho: a da obra entre as escolhidas e a posição dele na busca."""
        order = {s["indexId"]: k for k, s in enumerate(self.search_ids)}
        it = e["item"]
        return (order.get(e["indexId"], len(order)), int(it.get("rank") or 0), str(it.get("row") or ""))


    @staticmethod
    def row_key(e: funnel.Entry) -> tuple[str, Any]:
        it = e["item"]
        return (e["indexId"], it.get("row") or norm(plain(it.get("text") or ""))[:200])


    def rare_concepts(self, forms: dict[str, list[str]], src_ids: list[str]) -> tuple[dict[str, list[dict[str, Any]]], dict[str, int]]:
        """Os conceitos raros nas obras lidas ({conceito: parágrafos}) e, estudando a ideia (o campo semântico), os
        sinônimos de mesmo sentido de cada conceito (contados nas obras): a busca dele os lê também."""
        with ms.ContextPool(max_workers=len(forms) or 1) as ex:
            flags = dict(zip(forms, ex.map(lambda p: rare_mod.is_rare(forms[p], src_ids), forms)))
            rare = {p: n for p, (r, n) in flags.items() if r}
        field = list(forms) if rare_mod.field_on(self.st) else []
        out = {}
        for p in field:  # os mesmos do dossiê do conceito (uma chamada só, feita no início)
            have = {norm(f) for f in forms[p]}
            out[p] = [x for x in self.concept_synonyms(p) if norm(x["form"]) not in have]
        return out, rare


    def semantic_entries(self, rows: list[dict[str, Any]], part: str, group: str) -> list[funnel.Entry]:
        """As linhas da busca semântica do conceito raro, no formato dos parágrafos da busca (sem nota ainda)."""
        out: list[funnel.Entry] = []
        pats = term_regexes(group)
        for k, row in enumerate(rows, start=1):
            idx = str(row.get("sourceId") or row.get("index_id") or row.get("indexId") or "").lower()
            if not idx:
                continue
            it = _lexical_item(row, k, pats)
            it.update(via="semantic", form=part, relevance=None)
            out.append({"source": _pretty_label(self.label_by_index.get(idx, idx.upper())), "indexId": idx, "item": it})
        return out


    def question_sources(self, queries: list[str]) -> dict[str, list[funnel.Entry]]:
        """Busca curta por subpergunta, com cota distribuída entre as obras."""
        queries = list(dict.fromkeys(filter(None, queries)))
        if not queries:
            return {}

        def read(task) -> list[funnel.Entry]:
            query, src = task
            try:
                rows = ms.boolean_search(query, src["indexId"], 4).get("results") or []
            except Exception:
                ms.check_cancelled()
                self.warnings.add(f"Busca por subpergunta indisponível em {_pretty_label(src['label'])}.")
                return []
            pats = term_regexes(query)
            return [{"source": _pretty_label(src["label"]), "indexId": src["indexId"],
                     "item": _lexical_item(row, i, pats)} for i, row in enumerate(rows, 1)]

        tasks = [(query, src) for query in queries for src in self.search_ids]
        with ms.ContextPool(max_workers=6) as pool:
            hits = iter(pool.map(read, tasks))
            out = {}
            for query in queries:
                by_source = [next(hits) for _ in self.search_ids]
                out[query] = [rows[i] for i in range(4) for rows in by_source if i < len(rows)][:10]
        return out

    def relation_job(self) -> None:
        job, st, parts, bank, r = self.job, self.st, self.parts, self.bank, self.r
        per_src = int(st["lexicalPerSource"])
        rel: dict[str, Any] = {"query": "", "totalFound": 0, "sources": [], "blocos": {}, "aviso": "", "done": False}
        r["relation"] = rel
        entries: list[funnel.Entry] = []  # os parágrafos que reúnem os conceitos (a relação)
        singles: dict[str, list[funnel.Entry]] = {p: [] for p in parts}  # os que têm um conceito só (a definição dele)
        try:
            plan = self.plan or {}
            question_groups = interpret.question_groups(plan)
            scoped_only = interpret.scoped_only(plan)
            # a busca ampla: cada conceito com as suas formas do Thesaurus; os parágrafos com todos eles (E) mostram a
            # relação, os com um só dão a definição e as características daquele conceito
            forms = {p: self.relation_forms(p) for p in parts}
            src_ids = [s["indexId"] for s in self.search_ids]
            ctx = (self.plan or {}).get("intencao") or ""
            syns, rare = self.rare_concepts(forms, src_ids)
            syn_forms = {p: {norm(x["form"]) for x in v} for p, v in syns.items()}
            for p, v in syns.items():
                forms[p] = forms[p] + [x["form"] for x in v]
            if rare:
                rel["rare"] = {p: {"paragraphs": n, "synonyms": syns.get(p, [])} for p, n in rare.items()}
            if rare_mod.field_on(st):  # o campo semântico de cada conceito (aba Thesaurus, Equivalentes)
                rel["field"] = {p: {"synonyms": syns.get(p, [])} for p in parts}
            groups = {p: "(" + " | ".join(f'"{f}"' if " " in f else f for f in fs) + ")" for p, fs in forms.items()}
            rel_q = " & ".join(groups.values())
            rel_pats = term_regexes(" | ".join(groups.values()))
            exact = {p: term_regexes(p) for p in parts}
            rel["query"] = self.lex_query if scoped_only else rel_q
            if any(len(fs) > 1 for fs in forms.values()):
                rel["forms"] = {p: fs[1:] for p, fs in forms.items()}

            def tag(it: dict[str, Any]) -> dict[str, Any]:
                # sem a forma exata de algum conceito, o parágrafo veio pelas formas do Thesaurus
                if not all(contains_term(plain(f"{it.get('title') or ''} {it.get('text') or ''}"), exact[p]) for p in parts):
                    it["via"] = "thesaurus"
                return it

            def alone(src: dict[str, Any], label: str, both: set[int]) -> None:
                for p in parts:
                    try:
                        rows = ms.boolean_search(groups[p], src["indexId"], self.ai_pool_n).get("results") or []
                    except Exception:  # noqa: BLE001 — a definição do conceito segue com as demais obras
                        log.warning("Parágrafos de %r em %s indisponíveis", p, src["indexId"], exc_info=True)
                        continue
                    pats = _form_pats(forms[p])
                    raw_items: list[dict[str, Any]] = []
                    for k, row in enumerate(rows, start=1):
                        it = _lexical_item(row, k, term_regexes(groups[p]))
                        if it["row"] in both:
                            continue
                        it["form"] = _matched_form(it, pats)
                        if norm(it["form"]) != norm(p):
                            it["via"] = "sinonimo" if norm(it["form"]) in syn_forms.get(p, ()) else "thesaurus"
                        raw_items.append(it)
                    clusters.enrich_items(src["indexId"], raw_items, st=st)
                    items = [{"source": label, "indexId": src["indexId"], "item": it} for it in raw_items]
                    with self.feed_lock:
                        singles[p].extend(items)

            def one(src: dict[str, Any]) -> dict[str, Any] | None:
                label = _pretty_label(src["label"])
                if scoped_only:
                    if self.multi_mode != "each":
                        alone(src, label, set())
                    return None
                try:
                    data = ms.boolean_search(rel_q, src["indexId"], max(per_src * 3, self.ai_pool_n))
                except Exception:  # noqa: BLE001 — a relação segue com as demais obras
                    log.warning("Parágrafos conjuntos em %s indisponíveis", src["indexId"], exc_info=True)
                    self.warnings.add(f"Relação: {label} indisponível agora — seguiu sem essa obra.")
                    return None
                rated = [tag(_lexical_item(row, k, rel_pats)) for k, row in enumerate(data.get("results") or [], start=1)]
                clusters.enrich_items(src["indexId"], rated, st=st)
                if self.multi_mode != "each":  # «cada um»: a definição de cada conceito sai da base de entrada dele
                    alone(src, label, {it["row"] for it in rated})
                total = int(data.get("totalFound") or 0)
                if total <= 0:
                    return None
                with self.feed_lock:
                    entries.extend({"source": label, "indexId": src["indexId"], "item": dict(it)} for it in rated)
                items = rated[:per_src * 3]
                if st.get("displayOrder", "source") == "source":
                    items = sorted(items, key=lambda it: it["row"])
                return {"indexId": src["indexId"], "code": src["id"], "label": label,
                        "total": total, "shown": len(items[:per_src]), "items": items[:per_src],
                        "more": items[per_src:per_src * 3]}

            # verbetes da Enciclopédia cujo título reúne os conceitos («Ciclo Recéxis-Recin»), se ela está entre as obras
            with_ec = any(src["indexId"] in EC_INDEXES for src in self.search_ids)
            ec = ec_index(self.selected)  # a divisão escolhida (só Waldo Vieira, só os demais autores ou a inteira)
            with ms.ContextPool(max_workers=6) as ex:
                pair_fut = ex.submit(pair_verbetes, parts, ec) if with_ec and not scoped_only else None
                verb_futs = [ex.submit(self.concept_verbete, p) for p in parts]  # o verbete de cada conceito
                # o conceito raro: também os trechos da busca semântica dele (a nota da IA decide)
                # a busca semântica de cada conceito: estudando a ideia, de todos; só o termo, de nenhum (em «cada um»,
                # ela está na base de entrada do conceito: concept_entrada)
                sem_futs = {p: ex.submit(rare_mod.semantic, p, ctx, src_ids)
                            for p in (parts if rare_mod.field_on(st) and self.multi_mode != "each" else [])}
                found = [x for x in ex.map(one, self.search_ids) if x]
                sem_rows = {p: f.result() for p, f in sem_futs.items()}
                pair_rows = pair_fut.result() if pair_fut else []
                verbs = [f.result() for f in verb_futs]
            found.sort(key=lambda x: (-x["total"], x["label"]))
            # as obras respondem em qualquer ordem: a das obras e a da busca, para a mesma pesquisa dar a mesma base
            entries.sort(key=self.stable_key)
            for p in parts:
                singles[p].sort(key=self.stable_key)
            rel["sources"], rel["totalFound"] = found, sum(x["total"] for x in found)
            job._touch()
            self.ctx_future.result()
            # os verbetes do par («Ciclo Recéxis-Recin») concorrem com nota, como os demais parágrafos da relação
            ec_label = _pretty_label(next((x["label"] for x in self.search_ids if x["indexId"] == ec),
                                          "Enciclopédia da Conscienciologia"))
            pair = [{"source": ec_label, "indexId": ec, "item": {**_lexical_item(row, k, rel_pats), "pair": True}}
                    for k, row in enumerate(pair_rows, start=1)]
            pair_ids = {e["item"]["id"] for e in pair}
            pair_rowset = {(e["indexId"], e["item"]["row"]) for e in pair}
            entries = pair + [e for e in entries if e["item"].get("id") not in pair_ids
                              and (e["indexId"], e["item"]["row"]) not in pair_rowset]
            sem_rel, sem_one = ([], {}) if scoped_only else self.relation_semantic(forms)
            entries += sem_rel
            if self.multi_mode == "each":
                # os parágrafos de um conceito só são os da base de entrada dele (lote 4: a mesma do conceito, com as
                # camadas e a semântica, já com nota e aspecto), sem nova busca nem nova nota; os que reúnem os
                # conceitos ficam na relação
                with ms.ContextPool(max_workers=len(parts)) as ex:
                    got = dict(zip(parts, ex.map(self.concept_entrada, parts)))
                joint = {self.row_key(e) for e in entries}
                for p in parts:
                    singles[p] = [{**e, "item": dict(e["item"])} for e in got[p]["entries"]
                                  if self.row_key(e) not in joint]
            seen = {self.row_key(e) for e in entries} | {self.row_key(e) for p in parts for e in singles[p]}
            for p in (parts if self.multi_mode != "each" else []):
                for e in sem_one.get(p, []) + self.semantic_entries(sem_rows.get(p) or [], p, groups[p]):
                    if (k := self.row_key(e)) not in seen:
                        seen.add(k)
                        singles[p].append(e)
            # o sentido de cada conceito: o verbete homônimo ou, sem ele, o bloco dele no glossário
            gl_ctx = r["glossary"]["context"]
            gl_blocks = dict(_concept_blocks(gl_ctx, parts))
            sense_of = {p: plain(v["text"]) if v else gl_blocks.get(p, "") for p, v in zip(parts, verbs)}
            # notas: a relação com a pergunta da relação (pela leitura da consulta, quando há); cada conceito, com a
            # pergunta de um conceito só (nota e aspecto), para a definição e as características dele
            names = " e ".join(f"«{p}»" for p in parts)
            objective = orchestrator.objective_line(self.tab("compreensao").get("objetivo") or "")
            definition = self.tab("compreensao").get("definicao") or ""
            rel_in = sense_input(" e ".join(parts), gl_ctx, parts) + (f"\n{objective}" if objective else "")
            rel_question = (REL_Q_PLAN.format(parts=names, intent=self.plan["intencao"]) if objective and self.plan
                            else REL_Q.format(parts=names))
            with ms.ContextPool(max_workers=1 + len(parts)) as ex:
                rel_fut = ex.submit(funnel.rate_and_tag, rel_in, rel_question,
                                    [clusters.item_text(e["item"]) for e in entries], aspects=False) if entries else None
                # só os que ainda não têm nota (na relação, todos; em «cada um», os da semântica)
                unrated = {p: [e for e in singles[p] if e["item"].get("relevance") is None] for p in parts}
                def_futs = {p: ex.submit(funnel.rate_and_tag, sense_input(p, sense_of[p]),
                                         REL_DEF_Q.format(term=p),
                                         [clusters.item_text(e["item"]) for e in unrated[p]]) for p in parts if unrated[p]}
                ratings = rel_fut.result() if rel_fut else []
                def_ratings = {p: f.result() for p, f in def_futs.items()}
            if ratings is None or any(x is None for x in def_ratings.values()):
                self.warnings.add("Relação: notas da IA indisponíveis — a relação lê os primeiros parágrafos da busca.")
            funnel.apply([e["item"] for e in entries], ratings)
            for p, rt in def_ratings.items():
                funnel.apply([e["item"] for e in unrated[p]], rt)
            # a camada de cada candidato (aba Canônica): a relação ou a definição de um conceito
            for e in entries:
                e["item"]["layer"] = "relacao"
            for p in parts:
                for e in singles[p]:
                    e["item"]["layer"], e["item"]["concept"] = "definicao", p
            # a aba Busca léxica mostra também os parágrafos de cada conceito (de onde sai a definição dele)
            rel["conceptSources"] = {p: concept_sources(singles[p], per_src) for p in parts if singles[p]}
            # a base da relação, em camadas: o verbete de cada conceito (fixo), a definição e as características de
            # cada um e os parágrafos sobre a relação; com corte de nota (quem só menciona fica fora)
            cut, floor = bases.cut(st), bases.floor(st)
            lam = funnel.MMR_LAMBDA
            # o máximo do card no registro (ADR 0002, decisão 6; antes, os Ajustes aiRelation e aiRelationDef)
            k_rel, k_def = cards_mod.card("relacao").maximo, cards_mod.RELACAO_DEFS

            def passing(es: list[funnel.Entry]) -> list[funnel.Entry]:
                return [e for e in funnel.available_candidates(es) if (s := funnel.score10(e)) is None or s >= floor]

            # «cada um» (lote 3): a definição de cada conceito sai da canônica dele (os mesmos [T#] da aba do conceito);
            # sem ela (erro), da base de entrada, como antes
            in_canon: dict[str, set[tuple[str, Any]] | None] = {}
            if self.multi_mode == "each":
                for p in parts:
                    got_c = self.handoffs.get(bases.CANONICA, p)
                    in_canon[p] = {self.row_key(e) for e in got_c["entries"]} if got_c else None
                    if got_c:
                        asp_map = {self.row_key(e): e["item"].get("aspects")
                                   for e in got_c["entries"] if e["item"].get("aspects")}
                        for e in singles[p]:
                            if not e["item"].get("aspects") and (a := asp_map.get(self.row_key(e))):
                                e["item"]["aspects"] = dict(a)

            pinned: list[funnel.Entry] = []
            for p, v in zip(parts, verbs):
                if v:
                    e = definologia_entry(v)
                    e["item"]["concept"] = p
                    pinned.append(e)
            # 1.6.003: «cada um» com o núcleo dos blocos de todos os conceitos: a definição e as características de
            # cada um vêm dele (com os [T#] da canônica do conceito), sem uma leitura de definição própria da Relação
            nuc = self._nucleo_blocos()
            usa_nucleo = bool(parts) and all(p in nuc for p in parts)
            if usa_nucleo:
                rel["nucleo"] = True
            defs: list[funnel.Entry] = []
            for p in ([] if usa_nucleo else parts):
                # sem o verbete do próprio conceito, repetido entre os parágrafos (a Definologia dele na Enciclopédia)
                # e sem a Definologia de um verbete derivado («Recin Grupal», «Recin Intermissiva»): ela define outro conceito
                keys = in_canon.get(p)
                pool = [e for e in singles[p] if self.row_key(e) in keys] if keys is not None else passing(singles[p])
                own = [e for e in pool if not derived_definologia(e["item"], p)]
                cands = [e for e in funnel.dedupe(pinned + funnel._order(own)) if not any(e is x for x in pinned)]
                # a definição e as características vêm primeiro, se a nota delas é boa; senão, a nota decide
                pref = [e for e in cands if funnel.main_aspect(e) in REL_DEF_ASPECTS
                        and (funnel.score10(e) or 0) >= max(floor, REL_DEF_PREF_MIN)]
                got = funnel.pick_top(pref, k_def, 1, p, seed=pinned + defs, lam=lam)
                if len(got) < k_def:
                    taken = {id(e) for e in got}
                    got += funnel.pick_top([e for e in cands if id(e) not in taken], k_def - len(got), 1, p,
                                           seed=pinned + defs + got, lam=lam)
                defs += got
            # a canônica da relação («cada um»): todos os parágrafos conjuntos que passam no corte, sem os repetidos,
            # até o teto da canônica; o card escolhe ali a sua base temática. Em «só a relação», a base é a do card.
            twins: dict[int, funnel.Entry] = {}
            if self.multi_mode == "each":
                ordered = funnel._order(passing(entries))
                rel_canon = funnel.dedupe(funnel._head(ordered, bases.size(st)), twins=twins)[:bases.size(st)]
            else:
                rel_canon = passing(entries)
            relation = funnel.pick_top(rel_canon, k_rel, seed=pinned + defs, lam=lam)
            chosen = pinned + defs + relation
            in_card = {id(e) for e in relation}
            rest = [e for e in rel_canon if id(e) not in in_card] if self.multi_mode == "each" else []
            pair_in = [e for e in relation if e["item"].get("pair")]
            if pair_in:
                rel["pairVerbetes"] = [{"title": e["item"]["title"], "link": e["item"].get("link")} for e in pair_in]
            # 1.4.196: a relação numera depois das canônicas dos conceitos («cada um», esperadas acima), numa ordem
            # fixa; com ela, o glossário de cada conceito ganha os seus números (os mesmos, se o conceito já os deu)
            r["glossary"]["context"] = self.glossary_cited()
            question_scopes = (self.plan or {}).get("escopos") or {}
            original_questions = list(plan.get("perguntas") or [])
            requested = {f"q{i}": question for i, question in enumerate(original_questions, 1)}
            anchors = {cid: tuple(p for p in parts if p in spec["alvos"]) for cid, spec in question_scopes.items()
                       if question_groups and cid in requested}
            group_queries = {group: " & ".join(groups[p] for p in group) for group in question_groups if len(group) > 1}
            specific = {cid: _question_queries(group, requested[cid], groups) for cid, group in anchors.items()}
            scoped_rows = self.question_sources([*group_queries.values(), *(q for queries in specific.values() for q in queries)])
            omitted = {cid: row["omitidos"] for cid, row in question_scopes.items() if row["omitidos"]}
            ids: list[str] = []
            def_text = _entries_text(pinned + defs, bank, ids_out=ids)
            nucleo_text = "\n\n".join(f"«{p}» (núcleo dos blocos):\n{blocos_run.nucleo_material(nuc[p])}"
                                      for p in parts) if usa_nucleo else ""
            defs_llm = "\n\n".join(x for x in (def_text, nucleo_text) if x)
            rel_text = _entries_text(relation, bank, ids_out=ids)
            _entries_text(rest, bank, ids_out=ids)  # o resto da canônica da relação: numerado, fora da base do card
            known_rows = {self.row_key(e): cid for e, cid in zip(chosen + rest, ids)}
            extra_entries: list[funnel.Entry] = []
            scoped_ids: dict[str, set[str]] = {}
            gl = dict(_concept_blocks(r["glossary"]["context"], parts))
            for key, group in anchors.items():
                if not group:
                    continue
                own = {self.row_key(e) for p in group for e in singles[p]}
                selected = [cid for e, cid in zip(pinned + defs, ids)
                            if e["item"].get("concept") in group or self.row_key(e) in own]
                related = scoped_rows.get(group_queries.get(group, ""), [])
                concentrated = [scoped_rows[q] for q in specific[key][:-1]]
                focused = [rows[i] for i in range(3) for rows in concentrated if i < len(rows)]
                if specific[key]:
                    focused += scoped_rows[specific[key][-1]][:5]
                for entry in [*focused, *related[:6], *(e for p in group for e in singles[p][:2])]:
                    key_row = self.row_key(entry)
                    if key_row not in known_rows:
                        extra_entries.append(entry)
                        _entries_text([entry], bank, ids_out=ids)
                        known_rows[key_row] = ids[-1]
                    selected.append(known_rows[key_row])
                scoped_ids[key] = set(filter(None, selected)) | prompt_ids("\n".join(gl.get(p, "") for p in group))
            self.handoffs.put(bases.CANONICA, bases.RELACAO, {"entries": chosen})  # as vitrines da relação a leem
            self.canon_numbered()  # a base da relação está numerada: com todas, o banco é selado
            excerpts = rel_text
            rated_all = entries + [e for p in parts for e in singles[p]]
            for p in parts:  # a base de entrada da relação: as vitrines a leem (run_side.found_of), como a de um conceito
                self.handoffs.put(bases.ENTRADA, p, bases.Entrada(p, rated_all))
            stats = {"candidates": len(rated_all), "rated": sum(1 for e in rated_all if funnel.score10(e) is not None),
                     "belowMin": sum(1 for e in rated_all if (s := funnel.score10(e)) is not None and s < floor),
                     "duplicates": 0, "canon": len(chosen), "pinned": len(pinned), "definitions": len(defs),
                     "relation": len(relation), "relationCandidates": len(entries),
                     **({"relationCanon": len(rel_canon)} if self.multi_mode == "each" else {})}
            each = self.multi_mode == "each"
            rel["canon"] = self.relation_base(" e ".join(parts), chosen + rest + extra_entries, ids, rated_all, len(pinned), floor,
                                              stats, bases.size(st) if each else k_rel + len(parts) * k_def, cut,
                                              card=chosen if each else None, twins=twins)
            # as perguntas do Orquestrador: cada uma recebe, entre os trechos da base, os que a respondem
            questions = original_questions or list(self.tab("perguntas").get("lista") or [])
            if scoped_ids:
                eligible = {i: scoped_ids[cid] for i, cid in enumerate(requested) if cid in scoped_ids}
                qmap = funnel.question_map(rel_in, questions, chosen + rest + extra_entries, ids, eligible=eligible)
            else:
                qmap = funnel.question_map(rel_in, questions, chosen, ids) if questions else []
            if qmap is None:
                self.warnings.add("Relação: notas por pergunta indisponíveis — o card leu as perguntas sem os trechos de cada uma.")
                qmap = []
            if scoped_ids:
                rel["perguntas"] = [{"pergunta": question, "alvos": question_scopes.get(cid, {}).get("alvos", []),
                                     "omitidos": omitted.get(cid, []),
                                     "ids": (qmap[i]["ids"] if qmap else sorted(scoped_ids.get(cid, set())))}
                                    for i, (cid, question) in enumerate(requested.items())]
            elif qmap:
                rel["perguntas"] = [{"pergunta": x["pergunta"], "ids": x["ids"]} for x in qmap]
            if qmap:
                funnel.mark_questions(rel["canon"], qmap)
            pair = pair_in
            # a definição literal de cada conceito: o verbete homônimo ou, sem ele, a principal do glossário
            gl_parts = {norm(x["term"]): x.get("primary") for x in r["glossary"].get("parts") or []}
            literal = [{"term": p, "definologia": v, "glossary": None if v else _unlabeled(gl_parts.get(norm(p)))}
                       for p, v in zip(parts, verbs)]
            rel["definologia"] = {"text": "", "parts": [], "literal": literal,
                                  "pair": [e["item"]["title"] for e in pair], "composite": not pair}
            rel["reading"] = {"candidates": len(rated_all), "canon": len(chosen), "definitions": len(pinned) + len(defs),
                              "relation": len(relation), **({"pair": len(pair)} if pair else {})}
            # as tabelas leem o mesmo: a definição de cada conceito e os parágrafos da relação
            self.rel_excerpts = f"{def_text}\n\n{rel_text}" if def_text and rel_text else rel_text or def_text
            inferred = not scoped_only and not relation and bool(defs_llm)
            rel["estado"] = "insuficiente"
            scoped_texts = {item["id"]: item["text"] for item in bank.export(set().union(*scoped_ids.values()))
                            if item.get("text")}
            if not excerpts and not inferred and not scoped_texts:
                rel["aviso"] = ("Nenhum parágrafo das obras selecionadas reúne " + names
                                     + ". Os conceitos aparecem separados; veja o que cada um diz nas abas ao lado.")
                _, rel["blocos"], _ = _relacao_verificada({}, [], set(), {}, requested, omitted=omitted)
            else:
                n_def = len(pinned) + len(defs)
                rel_ids = ids[n_def:n_def + len(relation)]

                def write(instr: str = "") -> None:
                    """`instr`: uma instrução a mais (o card refeito)."""
                    model, effort = card_model("relacao", st)
                    dossie_defs = "" if usa_nucleo else "\n\n".join(f"«{p}»: {n}" for p, n in self._nucleos(False).items())
                    direct_questions = []
                    offered = {}
                    for i, (cid, question) in enumerate(requested.items()):
                        lines = [f"{cid}: {question}"]
                        if cid in scoped_ids:
                            lines.append("Alvos desta pergunta: " + ", ".join(question_scopes[cid]["alvos"]))
                            preferred = qmap[i]["ids"] if qmap else []
                            refs = list(dict.fromkeys([*preferred, *sorted(scoped_ids[cid], key=lambda ref: int(ref[1:]))]))[:16]
                            offered[cid] = set(refs) & scoped_texts.keys()
                            lines.extend(f"[{ref}] {scoped_texts[ref]}" for ref in refs if ref in scoped_texts)
                        direct_questions.append("\n".join(lines))
                    text = ms.llm(
                        with_citations(RELACAO_SYSTEM, True),
                        relacao_user(parts, r["glossary"]["context"], excerpts,
                                     focus=plan_focus(self.plan, st.get("porteiraTyped") or ""),
                                     questions=funnel.questions_text(qmap),
                                     pair=[e["item"]["title"] for e in pair], definition=definition,
                                     definitions=defs_llm, inferred=inferred,
                                     dossie_defs=dossie_defs) + (
                                         "\n\nPERGUNTAS PARA RESPONDER DIRETAMENTE:\n"
                                         + ("Use as fontes listadas para cada pergunta que tem alvos próprios.\n" if scoped_ids else "")
                                         + ("Há grupos independentes de alvos. Preencha as respostas por pergunta e deixe a relação geral como insuficiente.\n" if scoped_only else "")
                                         + "\n\n".join(direct_questions) if requested else ""
                                     ) + (f"\n\nINSTRUÇÃO: {instr}" if instr else ""),
                        model=model, effort=effort, verbosity="medium",
                        rag=False, trace=self.tagged("relacao"), hedge_after=60, response_schema=RELACAO_SCHEMA,
                        cache=_cache_mode(st))
                    individuais = set(ids[:n_def]) | prompt_ids("\n".join([defs_llm, dossie_defs, r["glossary"]["context"]]))
                    texts = {item["id"]: item["text"] for item in bank.export(individuais | set(rel_ids))
                             if item.get("text")}
                    texts.update(scoped_texts)

                    def review(missing: dict[str, str], previous: dict[str, str]) -> list[dict[str, Any]]:
                        packet = []
                        for i, cid in enumerate(requested):
                            if cid not in missing:
                                continue
                            allowed = offered.get(cid, individuais | set(rel_ids))
                            preferred = qmap[i]["ids"] if qmap else []
                            priority = dict.fromkeys([*ids[:len(pinned)], *preferred, *sorted(allowed, key=lambda ref: int(ref[1:]))])
                            refs = [ref for ref in priority if ref in allowed and ref in texts][:16]
                            packet.append(f"{cid}: {missing[cid]}\nAlvos: {', '.join(question_scopes.get(cid, {}).get('alvos', []))}"
                                          f"\nResposta já conferida: {previous[cid] or '(vazia)'}\n"
                                          + "\n".join(f"[{ref}] {texts[ref]}" for ref in refs))
                        try:
                            revised = ms.llm(
                                "Complete apenas as perguntas indicadas usando os trechos de cada uma. "
                                "Enuncie primeiro a conclusão positiva que o trecho afirma, em uma unidade própria. "
                                "Se há alternativas, declare em unidade separada qualquer exclusão, só com apoio explícito. "
                                "Para critérios de classificação ou definições, cite literalmente a oração que dá o critério, "
                                "com uma atribuição ao corpus. Use uma única afirmação por item. A resposta conferida "
                                "será preservada, portanto entregue só o que falta. "
                                "Cite os IDs apenas no campo fontes. Use lista vazia quando as fontes não respondem ao pedido.",
                                "\n\n".join(packet), model=model, effort=effort, verbosity="low", rag=False,
                                trace=self.tagged("relacao"), hedge_after=None, response_schema=FOCO_SCHEMA, cache=_cache_mode(st),
                            )
                            return json.loads(revised).get("respostas") or []
                        except Cancelled:
                            raise
                        except Exception:
                            ms.check_cancelled()
                            log.warning("Revisão das respostas da Relação indisponível.", exc_info=True)
                            return []

                    estado, blocks, definitions = _relacao_verificada(
                        json.loads(text), rel_ids, individuais, texts, requested,
                        scoped=offered, omitted=omitted, review=review if question_scopes else None)
                    rel.update(estado=estado, inferred=estado == "inferida", blocos=blocks)
                    rel["definologia"].pop("names", None)
                    rel["definologia"].pop("resumo", None)
                    rel["definologia"].update(definitions)
                    if scoped_only:
                        rel["aviso"] = "As fontes e conclusões são apresentadas para cada conjunto de alvos nas respostas às perguntas."
                    elif estado == "insuficiente":
                        rel["aviso"] = "Não foi possível sustentar uma relação entre os conceitos com os trechos selecionados."
                    elif estado == "indisponivel":
                        rel["aviso"] = "A relação entre os conceitos não pôde ser verificada."
                    elif estado == "inferida":
                        rel["aviso"] = "A relação é uma inferência que parte dos trechos sobre cada conceito."
                    else:
                        rel.pop("aviso", None)
                # o card da Relação pelo executor (cards.py: tempo, estado e conferências; mínimo do registro)
                self.rel_redo = write
                cards_mod.execute(self, "relacao", write,
                                  view=lambda _: {"content": blocos_markdown(rel.get("blocos")), "focus": rel_ids,
                                                  "note": rel.get("aviso") or ""})
        except Exception as exc:  # noqa: BLE001
            log.warning("Relação entre %s falhou", parts, exc_info=True)
            rel.update(estado="indisponivel", aviso="A relação entre os conceitos não pôde ser produzida.")
            rel["error"] = str(exc)[:300]
        rel["done"] = True
        job._touch()


    def _nucleo_blocos(self) -> dict[str, dict[str, Any]]:
        """Os blocos do núcleo de cada conceito (só no modo «cada um»; vazio sem blocos)."""
        if self.multi_mode != "each":
            return {}
        out = {s["term"]: blocos_run.nucleo(self, s["term"]) for s in self.r.get("parts") or [] if s.get("term")}
        return {p: b for p, b in out.items() if b and blocos_run.nucleo_texto(b)}

    def _nucleos(self, completo: bool) -> dict[str, str]:
        """A definição nuclear de cada conceito, dos blocos dele (1.6.002)."""
        out: dict[str, str] = {}
        for s in self.r.get("parts") or []:
            p = s.get("term")
            if not p:
                continue
            blocos = blocos_run.nucleo(self, p) if self.multi_mode == "each" else None
            n = blocos_run.nucleo_texto(blocos, completo) if blocos else ""
            if n:
                out[p] = n
        return out

    def finish_multi(self) -> None:
        """4/5. Seções por conceito e relação, antes da conferência final dos blocos."""
        job, r, parts = self.job, self.r, self.parts
        for fut in self.part_futs:
            fut.result()
        if self.multi_mode == "each":
            shared_canon(r["parts"])
        if self.multi_mode == "each" and self.part_futs and not any(x.get("error") for x in r["parts"]):
            durations.record(self.sections_key, 1000 * (time.perf_counter() - self.sections_t0))
        if self.rel_fut is not None:
            self.rel_fut.result()
        job.check()
        if getattr(self, "part_field", None):  # 1.5.037: o que a triagem tirou de cada conceito (ADR 0003)
            r["conceptField"] = {p: f["info"] for p, f in self.part_field.items()}
        bad = [x["term"] for x in r["parts"] if x.get("error")]
        if not bad:
            durations.record(self.multi_key, 1000 * (time.perf_counter() - self.multi_t0))
        job.step("canonica", "done", f"{len(parts)} conceitos e a relação entre eles")
        job.step("modulos", "error" if self.multi_mode == "each" and len(bad) == len(parts) else "done",
                 (f"{len(parts)} conceitos × {len(self.order)} seções" if self.multi_mode == "each"
                  else f"A relação e a Terminologia de {len(parts)} conceitos")
                 + (f" · falhas: {', '.join(bad)}" if bad else ""))

    def tables_job(self) -> None:
        """Usa a versão final da Compreensão, depois das revisões de sustentação e fronteira."""
        job, r, st, parts = self.job, self.r, self.st, self.parts
        if interpret.scoped_only(self.plan or {}):
            return
        if r.get("relation") is not None and st.get("comparisonTables", DEFAULTS["comparisonTables"]):
            # trecho final da mesma etapa (não reinicia o pill nem o tempo dela)
            tables_key = "tabelas:" + ":".join(card_model("tabelas", st))
            job.detail("blocos", "Montando as tabelas com os blocos conferidos…")
            t_tables = time.perf_counter()
            r["relation"].update(cards_mod.execute(
                self, "tabelas_comparativas",
                lambda: _comparison_tables(parts, r, self.rel_excerpts, st, self.tagged("tabelas"), self.bank,
                                           nucleos=r.get("blocos")),
                view=lambda res: {"content": json.dumps(res.get("tabelas") or "", ensure_ascii=False)
                                  if res.get("tabelas") else "", "note": res.get("tabelasNote") or "",
                                  "error": res.get("tabelasError")}))
            if r["relation"].get("tabelas"):
                durations.record(tables_key, 1000 * (time.perf_counter() - t_tables))
            job._touch()

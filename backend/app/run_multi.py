"""Consulta com vários conceitos: cada conceito («cada um»), a Terminologia de cada um e a relação entre eles."""
from __future__ import annotations

import json
import re
import time
from concurrent.futures import Future
from typing import Any

from . import bases, bloco, blocks, bridge, cards as cards_mod, clusters, durations, funnel, neology, orchestrator, radical, rare as rare_mod, review as review_mod, sentido
from . import mainserver as ms
from .config import DEFAULTS
from .prompts import (RELACAO_SCHEMA, RELACAO_SYSTEM, canon_system, dossie_nuclear, dossie_to_data, plan_focus,
                      remember_article, relacao_definition, relacao_markdown, relacao_user, with_citations)
from .encyclopedia import ec_index
from .rerank import _concept_blocks, sense_input
from .run_concept import public_base
from .run_common import (CARD_PART, _form_pats, by_source as concept_sources, _matched_form, _unlabeled, EC_INDEXES, FAMILY_MAX, FUNNEL_EXTRA, LAYER_EXTRA, LAYER_FORMS, LAYER_KINDS, MULTI_TYPICAL_MS,
                         REL_DEF_ASPECTS, REL_DEF_PREF_MIN, REL_DEF_Q, REL_Q, REL_Q_PLAN, REL_SEM_WAIT, SECTIONS_MULTI_TYPICAL_MS, TABLES_SHARE, TABLES_TYPICAL_MS, bank_entries, definologia_entry,
                         log, reading_of, thesaurus_funnel_forms)
from .steps import (_cache_mode, _checked, _comparison_tables, _entries_text, _find_definologia, _lexical_item,
                    _module_payload, _pretty_label, _semantic_as_sources, Cancelled, explain_questions, card_model,
                    lexical_query, pair_verbetes)
from .textutil import contains_term, is_boolean, norm, plain, term_regexes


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
        self.job.step("dossie", "running", "Lendo os trechos de cada conceito e da relação entre eles…")
        # vários conceitos em paralelo, sem andamento por dentro: estimado pela duração aprendida
        self.multi_key = "dossie-multi:" + ":".join(card_model("dossie", self.st))
        self.multi_t0 = time.perf_counter()
        self.job.estimate("dossie", 0.0, durations.typical(self.multi_key, MULTI_TYPICAL_MS))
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
        part_pats = term_regexes(part)
        boolean = is_boolean(part_q)
        field = rare_mod.field_on(st) and not boolean
        self.handoffs.get("notas", "")
        lexical = sorted(self.part_rated.get(part) or [], key=self.stable_key)  # a ordem das obras, não a das threads

        def one(src: dict[str, Any]) -> list[funnel.Entry]:
            try:
                if boolean:
                    rows = ms.boolean_search(part_q, src["indexId"], self.ai_pool_n).get("results") or []
                else:
                    rows = ms.occurrences(part_q, src["indexId"], self.ai_pool_n, "bm25").get("results") or []
            except Exception:  # noqa: BLE001 — o dossiê segue com as demais obras
                log.warning("Trechos de %r em %s indisponíveis", part, src["indexId"], exc_info=True)
                return []
            label = _pretty_label(src["label"])
            items = [{**_lexical_item(row, k, part_pats), "form": part} for k, row in enumerate(rows, start=1)]
            clusters.enrich_items(src["indexId"], items, st=st)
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
        groups = [("nucleo", forms, FUNNEL_EXTRA), *((x, fs, LAYER_EXTRA) for x, fs in layers.items()),
                  ("sinonimos", [x["form"] for x in syn], LAYER_EXTRA)]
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
        seen_keys = {self.row_key(e) for e in entries + more}
        for e in sem:
            if (k := self.row_key(e)) not in seen_keys:
                seen_keys.add(k)
                more.append(e)
        entries = entries + more
        from . import clusters
        unrated = [e for e in entries if e["item"].get("relevance") is None and "aspects" not in e["item"]]
        ratings = funnel.rate_and_tag(self.sense_ready(), explain_questions(part, [e["item"] for e in unrated]),
                                      [clusters.item_text(e["item"]) for e in unrated], aspects=False) if unrated else []
        if ratings is None:
            self.warnings.add(f"«{part}»: notas da IA indisponíveis — o dossiê e as seções leem os primeiros trechos da busca.")
        funnel.apply([e["item"] for e in unrated], ratings)
        return {"entries": entries, "more": len(more), "forms": forms + [f for fs in layers.values() for f in fs],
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
            # 1.5.001: a família na base; 1.5.002: as locuções do conceito; 1.5.003: o card da Canônica
            nat = sentido.infer_natureza(part, defin_text or gl_text)
            pol = sentido.infer_polaridade(part, defin_text or gl_text)
            confianca: dict[str, int] = {}
            if (not nat or not pol) and (defin_text or gl_text):
                dec = sentido.classify_semantics_decisions(part, defin_text or gl_text, warn=self.warnings.add)
                nat = nat or dec.get("natureza", "")
                pol = pol or dec.get("polaridade", "")
                confianca = dec.get("confianca") or {}
            notes = [("familia", radical.family_note(part, base["entries"])),
                     ("locucoes", neology.locutions_note(part, base.get("keyed") or [])),
                     ("sinonimos", sentido.synonym_note(part, base["entries"], base.get("ids") or [])),  # 1.5.005
                     ("natureza", sentido.natureza_note(part, nat)),
                     ("polaridade", sentido.polaridade_note(part, pol))]
            remember_article(part, [t for _k, t in base.get("keyed") or []])  # 1.5.005: o artigo pelo corpus
            sense = (defin_text or gl_text) + "".join(t for _k, t in notes)
            slot["sense"] = sentido.payload(defin_text or gl_text, ["verbete"] if defin_text else ["glossario"] if gl_text
                                            else [], notes)
            if nat:
                slot["sense"]["natureza"] = nat
            if pol:
                slot["sense"]["polaridade"] = pol
            if confianca:
                slot["sense"]["confianca"] = confianca
            prefix = canon_system(part, sense, base["text"], base["read"], True)  # a temática geral
            has_sense = bool(pinned or gl_text)
            # o mesmo caminho do termo simples: a compreensão e, no fim, os repetidos
            slot["dossie"], slot["dossieNote"] = self.write_dossie(part, prefix, base, has_sense)
            if slot["dossie"]:
                slot["dossieData"] = dossie_to_data(slot["dossie"])
            job.touch_result()
            job.check()

            def put(key: str, payload: dict[str, Any]) -> None:
                bloco.capture(self, part, key, payload)  # ADR 0004, fase 4a (result.blocos)
                slot["modules"][key] = payload
                job.touch_result()

            no_ev = not slot["dossie"] and bool(slot["dossieNote"])
            sist = None
            if self.sist_on:
                spool = ms.ContextPool(max_workers=1, thread_name_prefix=f"dr-sist-{i}")
                sist = spool.submit(self.sistema_job, part, sense, base, slot, no_ev)
                spool.shutdown(wait=False)
            reading["sections"] = self.cards(
                part, prefix, sense, base, put, no_evidence=no_ev,
                rel_block=self.relations_block(part),
                assoc=lambda: self.run_associated(part), label=f"{part}: ",
                specialty=(slot["definologia"] or {}).get("especialidade") or "")
            if sist is not None:
                sist.result()
            self.dedupe_into(slot)
            self.review_concept(part, slot, prefix, base, has_sense)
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
        keys = [k for k in blocks.card_units(self.order)
                if not blocks.group_members(k, self.order) and blocks.CARDS.get(k, {}).get("reads") == "word"]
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


    def relation_job(self) -> None:
        job, st, parts, bank, r = self.job, self.st, self.parts, self.bank, self.r
        per_src = int(st["lexicalPerSource"])
        rel: dict[str, Any] = {"query": "", "totalFound": 0, "sources": [], "dossie": "", "dossieNote": "", "done": False}
        r["relation"] = rel
        entries: list[funnel.Entry] = []  # os parágrafos que reúnem os conceitos (a relação)
        singles: dict[str, list[funnel.Entry]] = {p: [] for p in parts}  # os que têm um conceito só (a definição dele)
        try:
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
            rel["query"] = rel_q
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
                pair_fut = ex.submit(pair_verbetes, parts, ec) if with_ec else None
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
            sem_rel, sem_one = self.relation_semantic(forms)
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
                return [e for e in es if (s := funnel.score10(e)) is None or s >= floor]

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
            defs: list[funnel.Entry] = []
            for p in parts:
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
            ids: list[str] = []
            def_text = _entries_text(pinned + defs, bank, ids_out=ids)
            rel_text = _entries_text(relation, bank, ids_out=ids)
            _entries_text(rest, bank, ids_out=ids)  # o resto da canônica da relação: numerado, fora da base do card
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
            rel["canon"] = self.relation_base(" e ".join(parts), chosen + rest, ids, rated_all, len(pinned), floor,
                                              stats, bases.size(st) if each else k_rel + len(parts) * k_def, cut,
                                              card=chosen if each else None, twins=twins)
            # as perguntas do Orquestrador: cada uma recebe, entre os trechos da base, os que a respondem
            questions = list(self.tab("perguntas").get("lista") or [])
            qmap = funnel.question_map(rel_in, questions, chosen, ids) if questions else []
            if qmap is None:
                self.warnings.add("Relação: notas por pergunta indisponíveis — o card leu as perguntas sem os trechos de cada uma.")
                qmap = []
            if qmap:
                rel["perguntas"] = [{"pergunta": x["pergunta"], "ids": x["ids"]} for x in qmap]
                funnel.mark_questions(rel["canon"], qmap)
            pair = pair_in
            # a definição literal de cada conceito: o verbete homônimo ou, sem ele, a principal do glossário
            gl_parts = {norm(x["term"]): x.get("primary") for x in r["glossary"].get("parts") or []}
            literal = [{"term": p, "definologia": v, "glossary": None if v else _unlabeled(gl_parts.get(norm(p)))}
                       for p, v in zip(parts, verbs)]
            rel["definologia"] = {"text": "", "parts": [], "literal": literal,
                                  "pair": [e["item"]["title"] for e in pair], "composite": not pair}
            rel["reading"] = {"candidates": len(rated_all), "dossie": len(chosen), "definitions": len(pinned) + len(defs),
                              "relation": len(relation), **({"pair": len(pair)} if pair else {})}
            # as tabelas leem o mesmo: a definição de cada conceito e os parágrafos da relação
            self.rel_excerpts = f"{def_text}\n\n{rel_text}" if def_text and rel_text else rel_text or def_text
            inferred = not relation and bool(def_text)
            if inferred:
                rel["inferred"] = True
            if not excerpts and not inferred:
                rel["dossieNote"] = ("Nenhum parágrafo das obras selecionadas reúne " + names
                                     + ". Os conceitos aparecem separados; veja o que cada um diz nas abas ao lado.")
            else:
                def write(instr: str = "") -> None:
                    """`instr`: a instrução da revisão do Orquestrador (o card refeito; review.py)."""
                    model, effort = card_model("relacao", st)
                    nuc_blocks = [f"«{s['term']}»: {n}" for s in (r.get("parts") or [])
                                  if s.get("dossie") and (n := dossie_nuclear(s["dossie"]))]
                    dossie_defs = "\n\n".join(nuc_blocks)
                    text = ms.llm(
                        with_citations(RELACAO_SYSTEM, True),
                        relacao_user(parts, r["glossary"]["context"], excerpts,
                                     focus=plan_focus({**self.plan, "perguntas": questions} if self.plan and questions
                                                      else self.plan, st.get("porteiraTyped") or ""),
                                     questions=funnel.questions_text(qmap),
                                     pair=[e["item"]["title"] for e in pair], definition=definition,
                                     definitions=def_text, inferred=inferred,
                                     dossie_defs=dossie_defs) + review_mod.instruction(instr),
                        model=model, effort=effort, verbosity="medium",
                        rag=False, trace=self.tagged("relacao"), hedge_after=60, response_schema=RELACAO_SCHEMA,
                        cache=_cache_mode(st))
                    data = json.loads(text)
                    rel["dossie"] = _checked(relacao_markdown(data), bank)[0]
                    d = relacao_definition(data)
                    if d:  # a relação por inteiro e cada conceito: abre a Compreensão
                        rel["definologia"].update(text=_checked(d["text"], bank)[0],
                                                  parts=[{**x, "text": _checked(x["text"], bank)[0]} for x in d["parts"]],
                                                  **({"names": d["names"]} if d.get("names") else {}))
                n_def = len(pinned) + len(defs)
                rel_ids = ids[n_def:n_def + len(relation)]
                # o card da Relação pelo executor (cards.py: tempo, estado e conferências; mínimo do registro)
                self.rel_redo = write
                cards_mod.execute(self, "relacao", write,
                                  view=lambda _: {"content": rel.get("dossie") or "", "focus": rel_ids,
                                                  "note": rel.get("dossieNote") or ""})
        except Exception as exc:  # noqa: BLE001
            log.warning("Relação entre %s falhou", parts, exc_info=True)
            rel["error"] = str(exc)[:300]
        rel["done"] = True
        job._touch()


    def review_relation(self) -> None:
        """A revisão do Orquestrador sobre a Relação e as tabelas (ADR 0002, decisão 8): a Relação pode ser refeita."""
        rel = self.r.get("relation")
        if not rel or rel.get("error") or not review_mod.on(self.st):
            return
        self.start_review_step("Relação")
        canon = rel.get("canon") or {}
        # os parágrafos conjuntos que o card leu (em «cada um», os marcados na canônica da relação)
        joint = [x["id"] for x in canon.get("items") or [] if x.get("layer") == "relacao"
                 and (not canon.get("card") or "relacao" in (x.get("blocks") or []))]
        cards = {"relacao": {"content": rel.get("dossie") or "", "note": rel.get("dossieNote") or "", "focus": joint}}
        if rel.get("tabelas") or rel.get("tabelasNote"):
            cards["tabelas_comparativas"] = {"content": json.dumps(rel.get("tabelas") or "", ensure_ascii=False)
                                             if rel.get("tabelas") else "", "note": rel.get("tabelasNote") or ""}
        redo = {"relacao": self.rel_redo} if getattr(self, "rel_redo", None) and rel.get("dossie") else {}
        objective = self.tab("compreensao").get("objetivo") or (self.plan or {}).get("intencao") or ""
        items = canon.get("items") or []
        passages = {
            x["id"]: str((self.bank.get(x["id"]) or x).get("text") or "")
            for x in items if x.get("id")
        }
        info = review_mod.run_review(self, "relação", "", cards, redo, objective,
                                     passages=passages,
                                     fixed={x["id"] for x in items if x.get("pinned") and x.get("id")},
                                     on_stage=lambda m: self._review_stage(m, "Relação"))
        mark = (self.r.get("cardRuns", {}).get("relacao") or {}).get("review")
        if mark:
            rel["review"] = mark
        self._on_review_done(info, "Relação", close=False)


    def finish_multi(self) -> None:
        """4/5. Dossiê e seções: um conjunto por conceito, mais a relação entre eles e as tabelas comparativas."""
        job, r, st, parts = self.job, self.r, self.st, self.parts
        for fut in self.part_futs:
            fut.result()
        if self.multi_mode == "each":
            shared_canon(r["parts"])
        if self.multi_mode == "each" and self.part_futs and not any(x.get("error") for x in r["parts"]):
            durations.record(self.sections_key, 1000 * (time.perf_counter() - self.sections_t0))
        if self.rel_fut is not None:
            self.rel_fut.result()
        job.check()
        if r.get("relation") is not None and st.get("comparisonTables", DEFAULTS["comparisonTables"]):
            # trecho final da mesma etapa (não reinicia o pill nem o tempo dela)
            tables_key = "tabelas:" + ":".join(card_model("tabelas", st))
            job.detail("modulos", "Montando as tabelas comparativas…")
            job.estimate("modulos", TABLES_SHARE, durations.typical(tables_key, TABLES_TYPICAL_MS))
            t_tables = time.perf_counter()
            r["relation"].update(cards_mod.execute(
                self, "tabelas_comparativas",
                lambda: _comparison_tables(parts, r, self.rel_excerpts, st, self.tagged("tabelas"), self.bank),
                view=lambda res: {"content": json.dumps(res.get("tabelas") or "", ensure_ascii=False)
                                  if res.get("tabelas") else "", "note": res.get("tabelasNote") or "",
                                  "error": res.get("tabelasError")}))
            if r["relation"].get("tabelas"):
                durations.record(tables_key, 1000 * (time.perf_counter() - t_tables))
            job._touch()
        self.review_relation()
        if review_mod.on(self.st):
            self.finish_review_step()
        if getattr(self, "part_field", None):  # 1.5.037: o que a triagem tirou de cada conceito (ADR 0003)
            r["conceptField"] = {p: f["info"] for p, f in self.part_field.items()}
        bad = [x["term"] for x in r["parts"] if x.get("error")]
        if not bad:
            durations.record(self.multi_key, 1000 * (time.perf_counter() - self.multi_t0))
        job.step("dossie", "done", f"{len(parts)} conceitos e a relação entre eles")
        if self.sist_on:
            self.sistema_step()
        job.step("modulos", "error" if self.multi_mode == "each" and len(bad) == len(parts) else "done",
                 (f"{len(parts)} conceitos × {len(self.order)} seções" if self.multi_mode == "each"
                  else f"A relação e a Terminologia de {len(parts)} conceitos")
                 + (f" · falhas: {', '.join(bad)}" if bad else ""))

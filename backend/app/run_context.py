"""Contexto da pesquisa: o glossário, o verbete, a conferência pelo corpus e o sentido técnico do termo."""
from __future__ import annotations

import hashlib
import json
from concurrent.futures import Future
from typing import Any

from . import __version__, acepcao, corpus_integrity, corpus_sense, glossary, orchestrator
from . import config, corpus_gate, mainserver as ms
from .rerank import sense_input
from .run_common import bank_entries, definologia_entry, glossary_primary, log
from .encyclopedia import ec_index
from .steps import find_definologia
from .textutil import norm, plain
from .handoff import LEXICA, LEXICA_CONCEITO

SENSE_LEX_WAIT = 20  # s que o Sentido pelo corpus espera a busca léxica das obras (os Encontrados)


class ContextSteps:
    """Etapas da `ResearchRun` (research.py); o estado é o dela."""

    # -- contexto e definologia -----------------------------------------
    def safe_context(self, t: str) -> dict[str, Any]:
        """Glossário do termo, filtrado pelo modo dos Ajustes ({} = sem ele); fora do ar, a pesquisa segue sem
        ele (o dossiê se apoia nos trechos)."""
        if self.gl_mode == "off":
            return {}
        try:
            return glossary.admit(corpus_gate.conteudo.term_context(t, mode=self.gl_mode), self.gl_mode)
        except Exception:  # noqa: BLE001
            log.warning("Glossário indisponível para %r", t, exc_info=True)
            self.warnings.add(f"Glossário: sentido técnico de «{t}» indisponível agora — a pesquisa seguiu sem ele.")
            return {}

    def full_glossary_context(self, t: str) -> dict[str, Any]:
        """Consulta o glossário completo de um conceito (uso na ponte terminológica quando o modo padrão não retornou)."""
        try:
            return corpus_gate.conteudo.term_context(t, mode="full") or {}
        except Exception:  # noqa: BLE001
            return {}


    def glossary_slot(self, ctx: dict[str, Any], term: str) -> dict[str, Any]:
        """O glossário de um conceito como o resultado o guarda (card Definologia: a definição principal e a fonte).
        Numera as definições citadas no banco: chame depois do verbete. `_other` (a retirar): a entrada é outra."""
        ok = glossary.usable(ctx)
        # o MainServer devolve a entrada mais próxima («Assunção da Liderança Interassistencial» para
        # «liderança interassistencial»): outra entrada não é o sentido do termo pesquisado
        entry = str(ctx.get("matched_term") or "")
        other = ok and bool(entry) and norm(entry) != norm(term) and ctx.get("match_kind") != "alias"
        if other and self.gl_mode == "canonical":
            ok = False
            self.warnings.add(f"Glossário: a entrada mais próxima, «{entry}», não é o termo pesquisado e ficou de fora.")
        source = ctx.get("source_name") or ""
        return {
            "found": ok,
            "matchedTerm": (entry if ok and not other else "") or term,
            "context": glossary.cited_context(ctx, self.bank) if ok else "",
            "primary": glossary_primary(ctx) if ok else None,
            "source": f"{source or 'Glossário'} · entrada «{entry}»" if ok and other else source,
            "relatedTerms": (ctx.get("related_terms") if ok else None) or [],
            "mode": self.gl_mode, "kind": ctx.get("_kind") or "",
            "version": ctx.get("glossary_version"), "literalVerified": glossary.literal_verified(ctx),
            "release": ctx.get("glossary_release"),
            "definitions": ctx.get("definitions") or [], "sourceMetadata": ctx.get("source_metadata") or {},
            **({"filtered": True} if ctx.get("_filtered") else {}),
            "_other": other,
        }


    def glossary_cited(self) -> str:
        """Vários conceitos: o glossário de cada um com os números [T#] (chame depois de numerar as canônicas)."""
        out = []
        for p in self.parts:
            c = self.part_ctx[p].result()
            if glossary.usable(c) and c.get("context"):
                out.append(f"{p}: {glossary.cited_context(c, self.bank)}")
        return "\n\n".join(out)


    def works(self) -> list[str]:
        """O escopo de obras da pesquisa, o mesmo em todas as etapas (A18): as escolhidas, com uma Enciclopédia só
        (`selected`); vazio quando o usuário não escolheu (todas) ou quando a seleção explícita é vazia."""
        scope = getattr(self, "scope_info", None)
        if scope is not None:
            if scope.get("explicitEmpty"):
                return []
            return list(self.selected) if scope.get("origin") == "settings" else []
        return list(self.selected) if self.st.get("sources") else []


    def start_context(self) -> None:
        job, r, term = self.job, self.r, self.term
        job.step("contexto", "running", "Conectando ao MainServer…")
        health = ms.health()
        self.sources = sources = ms.lexical_sources()
        self.label_by_index = {s["indexId"]: s["label"] for s in sources}
        self.scope_info = acepcao.resolve_scope(self.st, available=[s["indexId"] for s in sources])
        self.selected = list(self.scope_info["sources"])
        try:
            sem_all = ms.semantic_indexes()
        except Exception:  # noqa: BLE001 — índice semântico pode estar ausente ou desligado
            sem_all = []
        fingerprint = ms.corpus_fingerprint()
        self.bank.corpus = fingerprint
        selected_set = set(self.selected)
        catalog = [
            {k: s[k] for k in ("indexId", "fileStem", "recordCount", "sourceRevision", "revision",
                               "manifestRevision", "edition") if k in s and s[k] is not None}
            for s in sorted(sources, key=lambda s: s["indexId"]) if s["indexId"] in selected_set
        ]
        sem_catalog = [
            {k: s[k] for k in ("indexId", "sourceRevision", "revision", "manifestRevision",
                               "fingerprint", "sourceRows") if k in s and s[k] is not None}
            for s in sorted(sem_all, key=lambda s: str(s.get("indexId") or ""))
            if str(s.get("indexId") or "").strip().lower() in selected_set
        ]
        top_rev = (health or {}).get("corpusRevision") or config.CORPUS_REVISION
        prov: dict[str, Any] = {
            "version": __version__,
            "mainServerVersion": (health or {}).get("version"),
            "corpusRevision": top_rev,
            "corpusFingerprint": fingerprint,
            **({} if sem_all else {"semanticUnavailable": True}),
            "catalogFingerprint": hashlib.sha256(json.dumps(
                [{k: c[k] for k in ("indexId", "fileStem", "recordCount") if k in c} for c in catalog],
                sort_keys=True,
            ).encode()).hexdigest(),
            "sources": catalog,
        }
        if sem_catalog:
            prov["semanticIndexes"] = sem_catalog
        rev_info = corpus_integrity.revision_details(prov)
        if rev_info["distinct"]:
            if len(rev_info["distinct"]) == 1 and not prov.get("corpusRevision"):
                prov["corpusRevision"] = rev_info["distinct"][0]
            elif len(rev_info["distinct"]) > 1:
                prov["corpusRevisions"] = rev_info["distinct"]
        r["provenance"] = prov
        r["scope"] = {"sources": list(self.selected), "explicitEmpty": bool(self.scope_info["explicitEmpty"])}
        r["acepcoes"] = acepcao.concept_senses(list(self.parts or [term]), self.st, main_term=term)

        if self.corpus_only:
            def corpus_context() -> str:
                slot = self.glossary_slot(self.safe_context(term), term)
                other = slot.pop("_other", False)
                r["glossary"] = slot
                job.step("contexto", "done", f"{len(catalog)} obras selecionadas")
                if slot["found"] and slot["literalVerified"] and not other:
                    return (slot["primary"] or {}).get("text", "")
                return ""

            self.ctx_future = self.pool.submit(corpus_context)
            return

        def context_job() -> None:
            if self.parts:  # um sentido por conceito; o glossário da consulta inteira não existe
                ctxs = [self.part_ctx[p].result() for p in self.parts]
                found = [(p, c) for p, c in zip(self.parts, ctxs) if glossary.usable(c) and c.get("context")]
                r["glossary"] = {
                    # sem número ainda: cada conceito numera o seu na ordem dos conceitos (part_job), e a relação
                    # numera este texto depois deles (relation_job: glossary_cited)
                    "found": bool(found), "matchedTerm": term,
                    "context": "\n\n".join(f"{p}: {glossary.cited_context(c)}" for p, c in found),
                    "source": "Glossário", "relatedTerms": [t for c in ctxs for t in (c.get("related_terms") or [])],
                    # a definição literal de cada conceito (card Definologia da relação)
                    "parts": [{"term": p, "primary": glossary_primary(c)} for p, c in zip(self.parts, ctxs)],
                }
            else:
                ctx = self.safe_context(term)
                self.def_future.result()  # o verbete é o T1 da base canônica: numera-o antes do glossário
                if r.get("definologia"):
                    e = definologia_entry(r["definologia"])
                    self.bank.add(e["source"], e["item"], e["indexId"])
                r["glossary"] = self.glossary_slot(ctx, term)
                ok, other = r["glossary"]["found"], r["glossary"].pop("_other")
                if ok and not other and not self.compound:
                    self.gl_pinned = bank_entries(r["glossary"]["context"], self.bank)
                if self.compound:  # a expressão não tem entrada própria: vale o sentido de cada conceito
                    defs = []
                    for p in self.compound:
                        c = self.safe_context(p)
                        text = glossary.cited_context(c, self.bank)
                        defs.append({"term": p, "context": text})
                    r["compound"] = {"parts": self.compound, "glossary": defs}
            job.step("contexto", "done", f"{len(sources)} obras no corpus")

        def definologia_job() -> None:
            if self.parts:  # cada conceito procura o seu verbete
                r["definologia"] = None
                job.step("definologia", "done", "Um verbete por conceito")
                return
            r["definologia"] = find_definologia(term, self.query, ec_index(self.selected))
            job.step("definologia", "done",
                     f"Verbete nº {r['definologia']['numero']}" if r["definologia"] else "Sem verbete homônimo na Enciclopédia")

        if self.parts:  # o glossário de cada conceito, pedido uma vez: o contexto e o conceito o leem
            self.part_ctx = {p: self.pool.submit(self.safe_context, p) for p in self.parts}
        job.step("definologia", "running", "Procurando o verbete…")
        self.def_future = self.pool.submit(definologia_job)
        self.ctx_future: Future = self.pool.submit(context_job)


    def start_corpus_sense(self) -> None:
        """Sentido pelo corpus: os parágrafos que definem o termo (Decisions sobre até 200) e a conferência da
        definição do glossário com eles. Roda já, em paralelo; o funil espera por ele (`sense_ready`)."""
        if self.parts:  # vários conceitos: em «cada um», cada conceito tem o seu (`concept_corpus_sense`)
            return
        term = self.term

        def semantic() -> dict[str, Any] | None:
            # a semântica da pesquisa (1.4.197: sem busca semântica própria quando a pesquisa é só léxica)
            return self.sem_raw_future.result() if self.sem_raw_future is not None else None

        def sense_job() -> None:
            # os candidatos (e a semântica do termo raro, ~5–8 s) não dependem do glossário: vêm enquanto ele chega
            # os Encontrados (a busca léxica de cada obra, antes da nota, que espera por este sentido); a obra que não
            # responde a tempo fica de fora, e sem nenhuma o sentido faz a busca léxica própria, como antes
            try:
                self.handoffs.get(LEXICA, "", timeout=SENSE_LEX_WAIT)
            except TimeoutError:
                log.warning("Sentido pelo corpus: busca léxica incompleta após %s s; segue com as obras prontas", SENSE_LEX_WAIT)
            with self.feed_lock:
                found = list(self.entrada_raw)
            items = corpus_sense.candidates(term, self.works(), self.label_by_index, semantic, found)
            self.ctx_future.result()
            r = self.r
            gl = r["glossary"]
            g_text = gl["context"] if gl.get("found") and not self.compound else ""
            cs = corpus_sense.build(term, items, g_text)
            chk = cs.pop("glossaryCheck", None)
            if chk:
                gl["check"] = chk
                if chk["status"] == "rejected" and gl.get("literalVerified"):
                    gl["check"] = {**chk, "status": "literal_verified", "semanticCheck": "rejected"}
                elif chk["status"] == "rejected":
                    glossary.review_add({"term": term, "matchedTerm": gl.get("matchedTerm"), "kind": gl.get("kind"),
                                         "context": g_text, "checked": chk["checked"], "support": chk["support"],
                                         "researchId": self.job.id})
                    if self.gl_mode == "canonical":
                        gl.update(rejected=g_text, context="", primary=None, found=False, relatedTerms=[])
                        self.gl_pinned = []
                        self.warnings.add(f"Glossário: a definição de «{gl['matchedTerm']}» não foi confirmada pelos "
                                          "parágrafos do corpus e ficou de fora (foi para a lista de revisão).")
                    else:
                        self.warnings.add(f"Glossário: a definição de «{gl['matchedTerm']}» não foi confirmada pelos "
                                          "parágrafos do corpus; mantida porque o glossário está em «Completo».")
            r["corpusSense"] = cs

        self.sense_future = self.pool.submit(sense_job)


    def wait_context(self) -> None:
        self.ctx_future.result()
        self.def_future.result()
        if self.sense_future is not None:
            try:
                self.sense_future.result()
            except Exception:  # noqa: BLE001  (refinamento: sem ele, vale o glossário como antes)
                log.warning("Sentido pelo corpus falhou", exc_info=True)


    def concept_corpus_sense(self, part: str) -> dict[str, Any]:
        """O Sentido pelo corpus de um conceito de «cada um»: os parágrafos que o definem entre os Encontrados dele,
        como o do termo sozinho (`start_corpus_sense`), sem a semântica (a do conceito espera por este sentido). Com
        verbete homônimo, nada: o sentido do conceito é o verbete (`concept_rate_input`)."""
        self.def_future.result()
        if self.concept_verbete(part):
            return {}
        try:
            self.handoffs.get(LEXICA_CONCEITO, part, timeout=SENSE_LEX_WAIT)
        except TimeoutError:
            log.warning("Sentido pelo corpus de «%s»: busca léxica incompleta após %s s; segue com as obras prontas",
                        part, SENSE_LEX_WAIT)
        with self.feed_lock:
            found = list(self.part_raw.get(part) or [])
        items = corpus_sense.candidates(part, self.works(), self.label_by_index, None, found)
        return corpus_sense.build(part, items)  # sem a conferência do glossário: a da consulta não muda por conceito


    def sense_ready(self) -> str:
        """Texto-base das perguntas à IA (termo + sentido técnico); espera o contexto, a definologia e o sentido
        pelo corpus."""
        return sense_input(self.term, self.sense_text(), self.parts or ())


    def focused(self, text: str) -> str:
        """O texto-base das notas da IA com o objetivo da pesquisa (a leitura confirmada na porteira), se houver."""
        objective = orchestrator.objective_line(self.tab("compreensao").get("objetivo") or "")
        return f"{text}\n{objective}" if objective else text


    def sense_text(self) -> str:
        """Sentido técnico do termo: o verbete; sem ele, os parágrafos que definem o termo antes do glossário (que já
        foi conferido). É a lente das notas da IA e dos cards."""
        self.def_future.result()
        self.ctx_future.result()
        r = self.r
        if r.get("definologia"):
            return plain(r["definologia"]["text"])
        self.wait_context()
        gl_ctx = self.compound_glossary() or r["glossary"]["context"]
        corpus = corpus_sense.sense_text(r.get("corpusSense"), has_glossary=bool(gl_ctx))
        return "\n".join(x for x in (corpus, gl_ctx) if x)


    def sense_origins(self) -> list[str]:
        """De onde veio o Sentido de base (`sense_text`), para o card da Canônica: «verbete», ou «corpus» e
        «glossario»; vazio sem nenhum."""
        r = self.r
        if r.get("definologia"):
            return ["verbete"]
        return [k for k, x in (("corpus", corpus_sense.sense_text(r.get("corpusSense"))),
                               ("glossario", self.compound_glossary() or r["glossary"]["context"])) if x]


    def compound_glossary(self) -> str:
        """Sentido dos conceitos de uma expressão composta, no formato «Conceito: definição» (vazio se não for)."""
        defs = (self.r.get("compound") or {}).get("glossary") or []
        return "\n\n".join(f"{d['term']}: {d['context']}" for d in defs if d["context"])

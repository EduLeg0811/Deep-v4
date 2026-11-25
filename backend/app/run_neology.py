"""Etapa da aba Neologia: o termo dentro do corpus (neology.py), um conceito de cada vez.

Começa logo depois do contexto (só depende do termo e das obras) e corre em paralelo a todo o resto; a pesquisa só a
espera no fim (`collect_neology`). Num termo, as definições vêm do Sentido pelo corpus da própria pesquisa; com vários
conceitos, cada um faz o seu (as mesmas perguntas, sem o glossário).
"""
from __future__ import annotations

import time
from concurrent.futures import Future
from typing import Any

from . import bases, cards as cards_mod, corpus_sense, family, neology
from . import mainserver as ms
from .encyclopedia import ec_index
from .run_common import definologia_entry, log, thesaurus_funnel_forms
from .steps import _cache_mode, _checked, card_model
from .textutil import is_inflection, norm


def _bank_item(x: dict[str, Any]) -> dict[str, Any]:
    """Um parágrafo no formato que o banco de citações numera (obra, página, nº)."""
    meta = [m for m in ({"label": "Pág.", "value": x.get("page")}, {"label": "Nº", "value": x.get("number")}) if m["value"]]
    return {"text": x.get("text") or "", "row": x.get("row"), "title": x.get("title") or "", "meta": meta}


class NeologySteps:
    neo_future: Future | None = None
    neo_canons: int
    parts: list[str]
    multi_mode: str

    def canon_numbered(self) -> None:
        """Uma base canônica numerada; com todas (uma por conceito), o banco de citações é selado (número novo
        fica marcado como de fora da canônica: CitationBank.seal), a Neologia segue e não vem mais nenhuma canônica
        (quem espera a de um conceito sem base recebe nada)."""
        self.neo_canons += 1
        # 1.4.196: uma por conceito em «cada um», mais a da relação (que numera depois delas); na relação, só a dela
        expected = 1 if not self.parts else len(self.parts) + 1 if self.multi_mode == "each" else 1
        if self.neo_canons >= expected:
            self.bank.seal()
            self.handoffs.put("numerada", "", True)
            self.handoffs.close(bases.CANONICA)

    def start_neology(self) -> None:
        if not cards_mod.tab_on("neo", self.st):  # Ajuste «Aba em foco»: outra aba em foco
            self.job.step("neologia", "skipped", "Aba fora de foco nos Ajustes")
            return
        self.job.step("neologia", "running", "Lendo o termo no corpus: cronologia, locuções e derivados…")
        self.neo_future = self.pool.submit(self.neology_all)

    def neology_all(self) -> None:
        job = self.job
        t0 = time.perf_counter()
        terms = self.parts or [self.term]
        with ms.ContextPool(max_workers=len(terms), thread_name_prefix=f"dr-neo-{job.id[-6:]}") as ex:
            futs = [ex.submit(self.neology_of, t) for t in terms]
            outs = []
            for f in futs:
                try:
                    outs.append(f.result())
                except Exception as exc:  # noqa: BLE001
                    log.warning("Neologia falhou", exc_info=True)
                    outs.append({"error": str(exc)[:300]})
        for t, out in zip(terms, outs):
            out["ms"] = round(1000 * (time.perf_counter() - t0))
            if self.parts:
                part = next((p for p in self.r.get("parts") or [] if p.get("term") == t), None)
                if part is not None:
                    part["neologia"] = out
            else:
                self.r["neologia"] = out
        self.job.touch_result("parts" if self.parts else "neologia")
        first = outs[0] if outs else {}
        errors = [o for o in outs if o.get("error")]
        if len(errors) == len(outs):
            job.step("neologia", "error", errors[0]["error"])
            return
        n_loc = sum(int((o.get("locutions") or {}).get("total") or 0) for o in outs)
        # 1.4.226: as formulações por traço (pensata, atributo, analogia) não contam como definições
        n_def = sum(1 for o in outs for d in o.get("definitions") or [] if not d.get("trait"))
        n_trait = sum(1 for o in outs for d in o.get("definitions") or [] if d.get("trait"))
        oldest = next((r for r in first.get("chronology") or [] if r.get("year")), None)
        job.step("neologia", "done", " · ".join(x for x in (
            f"desde {oldest['year']}" if oldest and not self.parts else "",
            f"{n_def} {'definição' if n_def == 1 else 'definições'}" if n_def else "",
            f"{n_trait} por traço" if n_trait else "", f"{n_loc} locuções" if n_loc else "") if x) or "pronta")

    def collect_neology(self) -> None:
        if self.neo_future is None:
            return
        try:
            self.neo_future.result()
        except Exception as exc:  # noqa: BLE001
            log.warning("Neologia falhou", exc_info=True)
            self.job.step("neologia", "error", str(exc)[:300])

    # ------------------------------------------------------------------------------------------------------------
    def neology_of(self, term: str) -> dict[str, Any]:
        """A Neologia de um conceito; o que ela mostra é entregue sempre, mesmo se ela falhar (nada: os Termos
        Associados não ficam esperando)."""
        try:
            return cards_mod.execute(self, "neologia", lambda: self._neology_of(term), part=term if self.parts else "")
        finally:
            self.handoffs.put("shown", term, None)

    def _neology_of(self, term: str) -> dict[str, Any]:
        st, bank = self.st, self.bank
        srcs = [s for s in self.selected if s != "__none__"]
        labels = self.label_by_index
        single = not self.parts
        forms = [term] + [f for f in thesaurus_funnel_forms(term, srcs, ("variant",)) if is_inflection(term, f)]
        pool = ms.ContextPool(max_workers=4, thread_name_prefix="neo")
        try:
            nat_f = pool.submit(neology.nature, term)
            fam_f = pool.submit(family.build, term, srcs)
            defs_f = pool.submit(self._neo_definers, term) if not single else None
            if single:
                self.def_future.result()
                verbete = self.r.get("definologia")
            else:
                verbete = self.concept_verbete(term)  # type: ignore[attr-defined]  (run_multi: procurado uma vez)
            try:
                vfull = ms.verbete_full(verbete["verbete"]) if verbete and verbete.get("verbete") else None
            except Exception:  # noqa: BLE001
                log.warning("Neologia: verbete completo indisponível", exc_info=True)
                vfull = None
            try:
                fam = fam_f.result()
            except Exception:  # noqa: BLE001
                log.warning("Neologia: família léxica indisponível", exc_info=True)
                fam = {}
            members = [m["form"] for m in fam.get("members") or [] if not m.get("head")]
            by_src = neology.counts_by_source(forms + members, srcs)
            chrono = neology.chronology(forms, srcs, labels, by_src)
            derived = neology.derived(term, fam, by_src)
            spellings = neology.spellings(term, srcs)
            if single:
                if self.sense_future is not None:
                    try:
                        self.sense_future.result()
                    except Exception:  # noqa: BLE001
                        pass
                cs = self.r.get("corpusSense") or {}
                definers = [*(cs.get("items") or []), *(cs.get("more") or [])]
            else:
                definers = defs_f.result() if defs_f is not None else []
            nat = nat_f.result()
        finally:
            pool.shutdown(wait=False)

        # os trechos que o card mostra e a Etimologia cita: numerados no banco [T#], depois da base canônica (que
        # numera primeiro: o verbete é o T1 e os cards leem a base na ordem); sem base, a pesquisa abre o portão no fim.
        # A base também traz os encontrados do conceito, onde as locuções, os derivados e as formas são lidos.
        # a pesquisa que termina (erro, cancelamento) sem as bases numeradas não prende a etapa
        try:
            self.handoffs.get("numerada", "")
        except RuntimeError:
            return {"term": term, "error": "pesquisa encerrada antes da Neologia"}
        found = bases.keyed_of(self, term)  # type: ignore[arg-type]
        if not found:  # sem canônica do conceito (a relação, um erro): a base de entrada dele, sem trecho a abrir
            from .clusters import item_text

            found = [(f"x{i}", item_text(e["item"]))
                     for i, e in enumerate(bases.entrada_of(self, term)[:neology.TEXTS_MAX])]  # type: ignore[arg-type]
        hits_of = neology.hits_index(found)
        locs = neology.locutions(term, forms, vfull, fam.get("phrases") or [], [t for _k, t in found], hits_of)
        derived = neology.merge_inflections(neology.with_hits(derived, "form", hits_of))
        loc_items = [it for g in locs.get("groups") or [] for it in g.get("items") or []]
        neology.classify_items_polarity(term, [*loc_items, *derived], key="form")
        spellings = neology.with_hits(spellings, "form", hits_of, keep=1)  # o próprio termo fica sempre
        # o que os três cards vão mostrar: os Termos Associados (que esperam por isto) não os repetem
        self.handoffs.put("shown", term, {norm(x) for x in [*(v for d in derived for v in (d.get("term"), d.get("form"), *d.get("variants", []))),
                                                            *(y["form"] for g in locs["groups"] for y in g["items"]),
                                                            *(f["form"] for f in spellings)] if x})
        if found and found[0][0].startswith("x"):  # sem a base: conta, mas não há trecho dos encontrados a abrir
            for x in [*derived, *spellings, *(y for g in locs["groups"] for y in g["items"])]:
                x.pop("hits", None)

        def cite(x: dict[str, Any], index_id: str, source: str) -> str | None:
            """O [T#] do trecho na base canônica (1.4.197, ADR 0001): a Neologia não numera trecho novo; o que não
            está na canônica fica sem número e sem texto."""
            cid = bank.find(source, _bank_item(x), index_id)
            if cid:
                bank.check(f"[{cid}]")  # citado: vai para o resultado (o card abre o trecho no painel)
            return cid

        defs = []
        if verbete and verbete.get("text"):
            defs.append({"source": verbete.get("fonte") or "Enciclopédia da Conscienciologia", "indexId": ec_index(srcs),
                         "title": verbete.get("verbete") or term, "number": str(verbete.get("numero") or ""),
                         "date": verbete.get("data") or "", "author": verbete.get("autor") or "",
                         "text": verbete["text"], "verbete": True})
        seen = {norm(d["text"])[:200] for d in defs}
        rest: list[dict[str, Any]] = []  # as definições além das do card: só a Cronologia das Definições as conta
        for x in definers:
            k = norm(x.get("text") or "")[:200]
            if k and k not in seen and not any(k[:120] in s or s[:120] in k for s in seen):
                seen.add(k)
                (defs if len(defs) - bool(defs and defs[0].get("verbete")) < neology.DEFS_MAX else rest).append({k2: x.get(k2) for k2 in ("source", "indexId", "title", "page", "number", "date", "row", "text")
                             if x.get(k2)} | {"level": x.get("level"), "defines": x.get("defines")}
                | ({"trait": True} if x.get("trait") else {}))
        for d in defs + rest:
            if d.get("verbete") and verbete:
                e = definologia_entry(verbete)  # o mesmo T# da base canônica (o verbete é o T1)
                d["cid"] = cite(e["item"], e["indexId"], e["source"])
            else:
                d["cid"] = cite(d, d.get("indexId") or "", d.get("source") or "")
        # só as definições da base canônica (o verbete fica: ele é fixo nela)
        defs = [d for d in defs if d.get("cid") or d.get("verbete")]
        rest = [d for d in rest if d.get("cid")]
        for r in chrono:  # cada obra da cronologia abre o seu primeiro parágrafo no painel (a Etimologia cita as 4 primeiras)
            r["cid"] = cite(r, r["indexId"], r["source"])
            if not r["cid"]:  # o primeiro parágrafo da obra não está na canônica: a obra, o ano e o total ficam
                r.pop("cid")
                for k in ("text", "row", "page", "number", "title"):
                    r.pop(k, None)
                r["outsideCanon"] = True
        def_chrono = neology.def_chronology(defs + rest)  # todas da canônica: já têm o seu [T#]

        data = {"term": term, "nature": nat, "forms": forms, "spellings": spellings, "chronology": chrono, "locutions": locs,
                "derived": derived, "definitions": defs, "defChronology": def_chrono,
                **({"verbete": {k: verbete.get(k) for k in ("verbete", "numero", "data", "autor", "especialidade", "link")}}
                   if verbete else {}),
                **({"neossinonimo": self.r.get("neossinonimo")} if self.r.get("neossinonimo") else {}),
                **({"root": fam.get("rootDisplay")} if fam.get("rootDisplay") else {})}
        model, effort = card_model("neologia", st)
        texts = dict(found)
        # a Etimologia e as frases das três listas (locuções, derivados, formas): duas chamadas, lado a lado
        with ms.ContextPool(max_workers=2, thread_name_prefix="neo-ia") as ex:
            et_f = ex.submit(neology.etymology_card, term, data, [d for d in defs if d.get("cid")] or defs, verbete,
                             model=model, effort=effort, trace=self.tagged("neologia", "neo:etimologia"),
                             cache=_cache_mode(st), checked=lambda text: _checked(text, bank))
            gl_f = ex.submit(neology.glosses, term, data, defs, texts, model=model, effort=effort,
                             trace=self.tagged("neologia", "neo:glosas"), cache=_cache_mode(st))
            data["etymology"] = et_f.result()
            try:
                neology.apply_glosses(data, gl_f.result(), forms)
                data["defChronology"] = neology.def_chronology(data["definitions"] + rest)
            except Exception:  # noqa: BLE001
                log.warning("Neologia: frases das listas indisponíveis", exc_info=True)
                neology.apply_defs(data, {}, forms)  # sem a IA, o trecho de cada definição sai pela primeira frase
        return data

    def _neo_definers(self, term: str) -> list[dict[str, Any]]:
        """Com vários conceitos: os parágrafos que definem este (as perguntas do Sentido pelo corpus, sem o glossário),
        entre os da base canônica dele (1.4.197, ADR 0001: sem busca própria)."""
        try:
            canon = (self.handoffs.get(bases.CANONICA, term) or {}).get("entries") or []
            rows = []
            for e in canon:
                it = e["item"]
                meta = {m.get("label"): m.get("value") for m in it.get("meta") or []}
                rows.append({"sourceId": e.get("indexId") or "", "title": it.get("title"), "text": it.get("text"),
                             "row": it.get("row"), "score": float(it.get("relevance") or 0) + 0.001,
                             "metadata": {"page": meta.get("Pág.") or "", "number": meta.get("Nº") or ""}})
            items = corpus_sense.candidates(term, [], self.label_by_index, found=rows)
            cs = corpus_sense.build(term, items)
            return [*(cs.get("items") or []), *(cs.get("more") or [])]
        except Exception:  # noqa: BLE001
            log.warning("Neologia: definições de %r indisponíveis", term, exc_info=True)
            return []

"""A compreensão de um conceito: a base canônica, a definição nuclear, a triagem por bloco, os cards e o dossiê."""
from __future__ import annotations

import time
from concurrent.futures import as_completed
from typing import Any

from . import acepcao as acepcao_mod, bases, bloco, blocks, bridge, cards as cards_mod, descriptors, durations, funnel, interdisciplinar, neology, radical, review as review_mod, sentido, sistematizacao, synonyms
from . import mainserver as ms
from .config import role_model
from .prompts import (MODULES, SER_EMPTY_NOTE, canon_system, cognatos_focus, dossie_composite, dossie_to_data,
                      items_line, remember_article, specialties_line, specialty_line)
from .rerank import sense_input
from .run_common import (CANON_TEXT, DOSSIE_TYPICAL_MS, LAYER_FORMS, LAYER_KINDS, NOTES_SHARE, RATED_TEXT,
                         REVIEW_TYPICAL_MS, SECTIONS_TYPICAL_MS, SYNONYMS_NONE_NOTE, THEMATIC_NONE_NOTE,
                         definologia_entry, log, reading_of, thesaurus_funnel_forms)
from .steps import (_cache_mode, _analogias_payload, _dossie_redo_parts, _entries_text, _make_dossie, _module_payload,
                    _semantic_as_sources, card_model, comp_items, dedupe_analogias, dedupe_dossie_internal,
                    equivalents_line, lead_specialties, main_specialty, thesaurus_equivalents)
from .textutil import contains_term, norm, plain, term_regexes

dedupe_dossie = dedupe_dossie_internal


WORD_EMPTY_NOTE = "A análise da palavra não trouxe itens para este termo."
SYN_MAX = 120  # trechos da base temática da Sinonimologia (ADR 0002, decisão 5)
SYN_DEFS = 20  # vagas dos que definem o termo, depois dos que trazem um outro nome
SYN_FORM_MIN = 4  # letras mínimas de uma forma candidata (as curtas, como «ser», casam com quase tudo)
NEAR_MAX = 20  # formas candidatas a termo próximo que vão à Desambiguação
# seções apontadas pela revisão a partir das quais o dossiê inteiro seria refeito (hoje todas as seções apontadas
# usam _dossie_redo_parts em paralelo quando há `secs`; só sem `secs` a chamada única é usada)
SECTIONS_WHOLE = 5


def public_base(term: str, chosen: list[funnel.Entry], ids: list[str], entries: list[funnel.Entry],
                fate: dict[int, tuple[str, funnel.Entry | None]], fixed: set[int], formulas: set[int],
                stats: dict[str, int], max_n: int, numbered: bool, cut: int | None = None,
                **extra: Any) -> dict[str, Any]:
    """A base como a aba Canônica a mostra: os trechos dela (com o número [T#]) e todos os avaliados, com o destino
    de cada um. `cut` None: a base não tem corte de nota (a da relação). `extra`: campos a mais (kind…)."""
    cid = {id(e): c for e, c in zip(chosen, ids)}

    def public(e: funnel.Entry, chars: int) -> dict[str, Any]:
        it = e["item"]
        meta = {m.get("label"): m.get("value") for m in it.get("meta") or []}
        raw = str(it.get("text") or "")
        crows = it.get("contextRows")
        return {"source": e["source"], "indexId": e.get("indexId") or "",
                "title": plain(str(it.get("title") or "")), "page": meta.get("Pág.") or "",
                "number": meta.get("Nº") or "", "text": raw[:chars], "trimmed": len(raw) > chars,
                "level": funnel.level(e), "aspect": funnel.main_aspect(e),
                "via": it.get("via") or ("semantic" if e.get("via") == "semantic" else "lexical"),
                **({"contextRows": [int(x) for x in crows]} if isinstance(crows, list) and len(crows) > 1 else {}),
                **({"leadRow": int(it["leadRow"])} if it.get("leadRow") is not None else {}),
                **({"layer": it["layer"]} if it.get("layer") else {}),
                **({"form": it["form"]} if it.get("form") else {}),
                **({"concept": it["concept"]} if it.get("concept") else {}),
                **({"pair": True} if it.get("pair") else {}),
                **({"deep": True} if it.get("beyondTop") else {}),
                # a nota contínua da Decisions (média dos 5 níveis pela probabilidade), de 0 a 10
                **({"score": round(float(rel) * 10, 1)} if isinstance(rel := it.get("relevance"), (int, float)) else {})}

    items = []
    for e, c in zip(chosen, ids):
        it = e["item"]
        items.append({"id": c, **public(e, CANON_TEXT),
                      **({"pinned": True} if id(e) in fixed else {}),
                      **({"formula": True} if id(e) in formulas else {}),
                      **({"link": it["link"]} if it.get("link") else {})})
    # todos os parágrafos avaliados, com o destino de cada um (aba Canônica, painel lateral): os da base só
    # apontam o trecho; os demais levam o texto encurtado (a pesquisa salva não cresce demais)
    rated = []
    for e in entries:
        status, twin = fate.get(id(e), ("fora", None))
        if status == "base":
            rated.append({"status": status, "ref": cid[id(e)]})
        else:
            # o trecho que ficou no lugar: o número, se está na base; senão (ficou fora do teto), obra e título
            rated.append({"status": status, **public(e, RATED_TEXT),
                          **({} if twin is None else {"twin": cid[id(twin)]} if id(twin) in cid else
                             {"twinOut": {"source": twin["source"],
                                          "title": plain(str(twin["item"].get("title") or ""))}})})
    return {"term": term, "items": items, "rated": rated, "stats": stats, "max": max_n,
            **({"cut": cut} if cut is not None else {}), "numbered": numbered, **extra}


class ConceptSteps:
    """Etapas da `ResearchRun` (research.py); o estado é o dela."""

    def canon(self, term: str, entries: list[funnel.Entry], pinned: list[funnel.Entry]) -> dict[str, Any]:
        """A base canônica de um conceito (bases.build_canonica), a partir da base de entrada dele."""
        return bases.build_canonica(self, bases.Entrada(term, list(entries), list(pinned)))  # type: ignore[arg-type]


    def write_dossie(self, term: str, prefix: str, base: dict[str, Any], has_sense: bool,
                     composite: str = "") -> tuple[str, str]:
        """A compreensão de um conceito (dossiê, aviso)."""
        try:  # as técnicas nomeadas com o termo (um item próprio nos Contextos); sem elas, o dossiê sai como sempre
            techs = [t for t, _ in sistematizacao.named_techniques(term, base["entries"])]
        except Exception:  # noqa: BLE001
            log.warning("Técnicas nomeadas indisponíveis", exc_info=True)
            techs = []
        return cards_mod.execute(
            self, "dossie", lambda: _make_dossie(term, prefix, base["found"], has_sense, self.st, self.tagged("dossie"),
                                                 self.bank, composite, techs),
            part=term if self.parts else "", view=lambda res: {"content": res[0], "note": res[1]})


    def _review_key(self) -> str:
        return "revisao:" + ":".join(role_model(self.st, "orquestrador"))

    def start_review_step(self, label: str = "") -> None:
        """Coloca a etapa «revisao» em curso (idempotente entre threads no modo multiconceito)."""
        detail = f"{label}: auditando cards e dossiê…" if label else "Auditando cards e dossiê…"
        with self.feed_lock:
            step = next((s for s in self.job.steps if s["id"] == "revisao"), None)
            if not step or step["status"] != "running":
                self.job.step("revisao", "running", detail)
                self.rev_t0 = time.perf_counter()
                self.job.estimate("revisao", 0.0, durations.typical(self._review_key(), REVIEW_TYPICAL_MS))
            elif label:
                self.job.detail("revisao", detail)

    def _review_stage(self, msg: str, label: str = "") -> None:
        prefix = f"{label}: " if label else ""
        self.job.progress("revisao", 0.45)
        self.job.estimate("revisao", 0.45, max(2000.0, REVIEW_TYPICAL_MS * 0.55))
        self.job.detail("revisao", f"{prefix}{msg}")

    def _on_review_done(self, info: dict[str, Any], label: str = "", *, close: bool = False) -> None:
        """Registra o resultado de uma revisão; fecha a etapa no conceito único ou atualiza o resumo acumulado."""
        line = review_mod.verdict_line(info, label)
        with self.feed_lock:
            self.r.setdefault("reviews", []).append(info)
            lines = self.__dict__.setdefault("_rev_lines", [])
            if line:
                lines.append(line)
            summary = " · ".join(lines) or "pronta"
        if close:
            self.finish_review_step(summary)
        else:
            self.job.detail("revisao", summary)

    def finish_review_step(self, summary: str = "") -> None:
        """Fecha a etapa «revisao» ao fim das revisões (conceito único ou encerramento de multiconceito)."""
        revs = self.r.get("reviews") or []
        active = [x for x in revs if x.get("cards") or x.get("error")]
        if not active:
            self.job.step("revisao", "skipped", "Nenhum card para revisar")
            return
        errors = [x.get("error") for x in active if x.get("error")]
        if not errors and hasattr(self, "rev_t0"):
            durations.record(self._review_key(), 1000 * (time.perf_counter() - self.rev_t0))
        if not summary:
            lines = self.__dict__.get("_rev_lines") or []
            summary = " · ".join(lines) or "pronta"
        if len(errors) == len(active):
            self.job.step("revisao", "error", str(errors[0])[:300])
        else:
            self.job.step("revisao", "done", summary)

    def review_concept(self, term: str, slot: dict[str, Any], prefix: str, base: dict[str, Any], has_sense: bool,
                       composite: str = "") -> None:
        """A revisão do Orquestrador sobre os cards de conteúdo de um conceito (review.py; ADR 0002, decisão 8): os
        blocos, a Sinonimologia e o dossiê podem ser refeitos; o Foco, a Sistematização e os Termos Associados só
        recebem o apontamento."""
        if not review_mod.on(self.st):
            return
        part = term if self.parts else ""
        self.start_review_step(part)
        got = self.card_redo.get(term) or {}
        redo = dict(got.get("redo") or {})
        cards: dict[str, dict[str, Any]] = {}
        if slot.get("dossie") or slot.get("dossieNote"):
            # `focus`: os trechos que o dossiê realmente leu (fixos + temática geral), para a revisão conferir os [T#]
            cards["dossie"] = {"content": slot.get("dossie") or "", "note": slot.get("dossieNote") or "",
                               "focus": list(base.get("text_ids") or base.get("ids") or [])}
        mods = slot.get("modules") or {}
        for k, p in mods.items():
            if k != "termos_associados" and k in cards_mod.CARDS and cards_mod.CARDS[k].categoria == "conteudo":
                cards[k] = p
        if "termos_associados" in mods and "termos_associados" in cards_mod.CARDS:
            cards["termos_associados"] = mods["termos_associados"]
        if slot.get("dossie") or slot.get("dossieNote"):
            if slot.get("dossie"):
                def redo_dossie(instr: str, secs: list[str] | None = None) -> None:
                    canon = prefix + review_mod.instruction(instr)
                    # Refação por seção em paralelo para qualquer quantidade de seções apontadas; só sem `secs` refaz inteiro
                    if secs and len(secs) < SECTIONS_WHOLE:
                        try:
                            techs = [t for t, _ in sistematizacao.named_techniques(term, base["entries"])]
                        except Exception:  # noqa: BLE001
                            techs = []
                        text = _dossie_redo_parts(term, canon, self.st, self.tagged("dossie"), slot["dossie"], secs,
                                                  self.bank, composite, techs)
                        note = slot.get("dossieNote") or ""
                    else:
                        # 1.4.225: a versão atual vai junto, para a refação inteira corrigir sem cortar o resto
                        canon += ("\n\nVERSÃO ATUAL DO DOSSIÊ (a revisão apontou defeitos nela): mude só o que a "
                                  "instrução da revisão pede; os demais itens ficam, com os mesmos trechos [T#], e um "
                                  f"item só sai se a instrução mandar tirá-lo.\n{slot['dossie']}")
                        text, note = self.write_dossie(term, canon, base, has_sense, composite)
                    if text:  # sem texto novo, fica o anterior
                        slot["dossie"], slot["dossieNote"] = text, note
                        self.dedupe_into(slot)
                        slot["dossieData"] = dossie_to_data(slot["dossie"])
                redo_dossie.by_section = True  # type: ignore[attr-defined]
                redo["dossie"] = redo_dossie
        if slot.get("sistematizacao"):
            from .run_focus import sist_view

            cards["sistematizacao"] = sist_view(slot["sistematizacao"])
        if not part and self.r.get("focus"):
            cards["foco"] = self.r["focus"]
        objective = (self.tab("compreensao").get("objetivo") or (self.plan or {}).get("intencao") or "") if not part else ""
        if not part and (acep := acepcao_mod.line(self.st).strip()):
            objective = f"{objective} {acep}".strip()
        items = (base.get("public") or {}).get("items") or []
        passages = {
            x["id"]: str((self.bank.get(x["id"]) or x).get("text") or "")
            for x in items if x.get("id")
        }
        info = review_mod.run_review(self, term, part, cards, redo, objective,
                                     passages=passages,
                                     fixed={x["id"] for x in items if x.get("pinned") and x.get("id")},
                                     on_stage=lambda m: self._review_stage(m, part))
        # o veredito dos cards que não estão em `modules` (o verso deles o lê em cardRuns; o dossiê, também aqui)
        mark = (self.r.get("cardRuns", {}).get(f"{part}::dossie" if part else "dossie") or {}).get("review")
        if mark:
            slot["dossieReview"] = mark
        self._on_review_done(info, part, close=not self.parts)


    def dedupe_into(self, slot: dict[str, Any]) -> None:
        """1.5.013: deduplica apenas entre as próprias seções internas do dossiê (não corta itens do dossiê por
        coincidirem em título com cards especializados da aba Interrelações)."""
        if slot.get("dossie"):
            slot["dossie"], n = dedupe_dossie(slot["dossie"], slot["modules"])
            if n:
                slot["dossieDeduped"] = n


    def themes(self, term: str, sense: str, base: dict[str, Any]) -> dict[str, dict[str, Any]] | None:
        """Bases temáticas dos blocos (blocks.py): a triagem dos trechos da base (os fixos não passam por ela e entram
        em todas, à frente) e, para cada bloco, os números [T#] e o texto que ele lê. Cada trecho da aba Canônica
        guarda em quais bases entrou. None sem a triagem: os cards leem a base inteira, como antes."""
        entries, ids, bank = base["entries"], base["ids"], self.bank
        n_fixed = base["public"]["stats"]["pinned"]
        fixed, found = entries[:n_fixed], entries[n_fixed:]
        keys = [k for k in blocks.BLOCKS if k in self.order]
        # as lentes do Orquestrador valem para o conceito da consulta (não para os de uma consulta «cada um»)
        lenses = (self.tab("blocos").get("lentes") or {}) if term == self.term else {}
        scores = blocks.triage(sense_input(term, sense), term, found, keys, lenses)
        if scores is None:
            self.warnings.add(f"«{term}»: triagem por bloco indisponível — cada bloco leu a base inteira." if self.parts
                              else "Triagem por bloco indisponível — cada bloco leu a base canônica inteira.")
            return None
        cid = {id(e): c for e, c in zip(entries, ids)}
        # 1.4.179: o bloco lê só a base (sem a busca semântica de reforço): sem trechos que passem, fica fraco
        out: dict[str, dict[str, Any]] = {}
        tags: dict[str, dict[str, Any]] = {cid[id(e)]: {"blocks": [], "blockScores": {
            k: scores[k][n] for k in keys if scores[k][n] is not None}} for n, e in enumerate(found)}
        rules: dict[str, dict[str, Any]] = {}  # aba Canônica: a regra de cada bloco e quantos trechos passaram
        skip = (main_specialty(term), term)  # a especialidade do próprio conceito está em quase todo trecho
        self.theme_raw[term] = {"found": found, "scores": scores, "skip": skip, "fixed": fixed, "cid": cid}
        for k in keys:
            chosen, weak = blocks.thematic(found, scores[k], k, skip)
            widened = False
            if weak:  # 1.4.210: abaixo do mínimo no corte do bloco, a base desce já ao corte da canônica (até o teto)
                wide, wide_weak = blocks.thematic(found, scores[k], k, skip, cut=bases.cut(self.st))
                if len(wide) > len(chosen):
                    chosen, weak, widened = wide, wide_weak, True
            spec = blocks.BLOCKS[k]
            read = fixed + chosen
            out[k] = {"ids": [cid[id(e)] for e in chosen], "read": len(read), "weak": weak,
                      "text": _entries_text(read, bank), **({"widened": True} if widened else {})}
            if blocks.BLOCKS[k].get("diverse"):  # as que o card pode citar, com o apoio na base canônica inteira
                support = blocks.specialty_counts(entries, skip)
                cited = blocks.specialty_counts(read, skip)
                out[k]["specialties"] = sorted(((n, support[n]) for n in cited), key=lambda x: (-x[1], x[0]))
            for e in chosen:
                if cid[id(e)] in tags:
                    tags[cid[id(e)]]["blocks"].append(k)
            rules[k] = {"questions": [q.format(term=term) for q in spec["questions"]], "cut": spec["cut"],
                        "min": spec["min"], "max": spec["max"], "fixed": len(fixed), "chosen": len(chosen),
                        **({"widenedTo": bases.cut(self.st)} if widened else {}),
                        "passed": sum(1 for s in scores[k] if s is not None and s >= spec["cut"]), "weak": weak,
                        **({"lens": lenses[k]} if lenses.get(k) else {})}
        # item novo no lugar do antigo (a pesquisa pode estar sendo gravada ou enviada ao mesmo tempo)
        public = base["public"]["items"]
        for i, x in enumerate(public):
            if x["id"] in tags:
                public[i] = {**x, **tags[x["id"]]}
        base["public"]["blocks"] = rules
        return out


    def skipped(self, key: str) -> str | None:
        """O motivo, se o Orquestrador pulou o card (ADR 0002, decisão 9) e a pessoa não pediu «gerar mesmo assim»."""
        if key in (self.st.get("forceCards") or []):
            return None
        return next((x["motivo"] for x in self.tab("cards").get("pular") or [] if x.get("card") == key), None)


    def widen_theme(self, term: str, key: str) -> dict[str, Any]:
        """A base temática ampliada de um bloco, para o card refeito pela revisão (ADR 0002, decisão 10): o corte do
        bloco desce até o da canônica, uma vez."""
        raw = self.theme_raw[term]
        chosen, weak = blocks.thematic(raw["found"], raw["scores"][key], key, raw["skip"], cut=bases.cut(self.st))
        read = raw["fixed"] + chosen
        return {"ids": [raw["cid"][id(e)] for e in chosen], "read": len(read), "weak": weak,
                "text": _entries_text(read, self.bank), "widened": True}


    def term_expansion(self, term: str) -> str:
        """A forma por extenso do termo no Thesaurus («recin» → «reciclagem intraconsciencial»), ou vazio (1.4.209);
        procurada uma vez por termo."""
        def make() -> str:
            try:
                return bridge.expansion_of(term, thesaurus_funnel_forms(term, list(self.selected)))
            except Exception:  # noqa: BLE001 — sem o Thesaurus, segue a ponte da IA
                log.warning("Formas do Thesaurus indisponíveis para a forma por extenso de %r", term, exc_info=True)
                return ""

        return self.once(self.expansion_cache, norm(term), make)


    def synonym_forms(self, term: str) -> list[str]:
        """As formas candidatas a outro nome do conceito: os sinônimos de mesmo sentido (os da porteira ou os da IA,
        contados nas obras) e a Vizinhança do Thesaurus; sem o próprio termo e sem as curtas demais («ser»)."""
        if self.parts:
            forms = [x["form"] for x in self.concept_synonyms(term)]
            ids = [s["indexId"] for s in self.search_ids]
            forms += thesaurus_funnel_forms(term, ids, LAYER_KINDS["vizinhanca"], LAYER_FORMS)
        else:
            forms = [x["form"] for x in self.rare_info().get("synonyms") or []]
            if self.layer_future is not None:
                try:
                    forms += self.layer_future.result().get("vizinhanca") or []
                except Exception:  # noqa: BLE001 — sem as camadas, ficam os sinônimos
                    log.warning("Vizinhança indisponível para a Sinonimologia", exc_info=True)
        if full := self.term_expansion(term):  # a forma por extenso é outro nome do mesmo conceito
            forms = [full, *forms]
        own = norm(term)
        return list(dict.fromkeys(f for f in forms if f and norm(f) != own and len(norm(f)) >= SYN_FORM_MIN))


    def near_forms(self, term: str) -> list[str]:
        """As formas candidatas a termo próximo, para a Desambiguação (1.4.219): o núcleo (flexões e variantes), a
        Família, a Vizinhança e os sinônimos de mesmo sentido; sem o próprio termo e sem as flexões dele."""
        ids = list(self.selected)
        forms: list[str] = thesaurus_funnel_forms(term, ids)  # o núcleo: variantes, sigla, forma por extenso
        if self.parts:
            forms += thesaurus_funnel_forms(term, ids, LAYER_KINDS["familia"], LAYER_FORMS)
        elif self.layer_future is not None:
            try:
                forms += self.layer_future.result().get("familia") or []
            except Exception:  # noqa: BLE001 — sem as camadas, ficam as demais formas
                log.warning("Família indisponível para a Desambiguação", exc_info=True)
        forms += self.synonym_forms(term)
        own = norm(term)
        stem = own.rstrip("s")
        out = [f for f in dict.fromkeys(forms) if f and norm(f) not in (own, stem, stem + "s", stem + "es")]
        # com acento («paracerebrológica», não «paracerebrologica»; 1.4.220): o card escreve a forma como a recebe
        from .rare import _accented
        from .textutil import is_inflection

        shown = _accented(term, [{"form": f, "inflection": is_inflection(term, f)} for f in out])
        return [shown.get(f, f) for f in out[:NEAR_MAX]]


    def synonym_base(self, term: str, base: dict[str, Any]) -> dict[str, Any]:
        """A base temática da Sinonimologia, por formas (ADR 0002, decisão 5): os trechos da canônica que trazem uma
        forma candidata (ou vieram da camada dos sinônimos e da vizinhança), depois os que definem o termo, até
        SYN_MAX, com os fixos à frente. A triagem por pergunta deixava de fora os trechos em que o outro nome aparece
        de passagem."""
        entries, ids = base["entries"], base["ids"]
        n_fixed = base["public"]["stats"]["pinned"]
        fixed, found = entries[:n_fixed], entries[n_fixed:]
        cid = {id(e): c for e, c in zip(entries, ids)}
        pats = [term_regexes(f) for f in self.synonym_forms(term)]

        def has_form(e: funnel.Entry) -> bool:
            it = e["item"]
            if it.get("via") == "sinonimo" or it.get("layer") in ("sinonimos", "vizinhanca"):
                return True
            text = plain(f"{it.get('title') or ''} {it.get('text') or ''}")
            return any(contains_term(text, p) for p in pats)

        named = [e for e in found if has_form(e)]
        taken = {id(e) for e in named}
        # 1.5.026: trechos com marcadores explícitos de sinonímia/equivalência (ex.: «Sinonimologia», «também chamado»)
        # e variações qualificadoras de escopo cósmico/multidimensional do próprio termo (ex.: «Paradireito Cósmico»,
        # «Paradireito Multidimensional», «Direito Cósmico») entram na base da Sinonimologia
        from .textutil import strip_accents
        own_flat = strip_accents(plain(term)).lower().strip()
        syn_cues = (
            "sinonim", "tambem chamad", "denominad", "conhecid", "equivale", "ou seja", "significa",
            "direito cosmico", "direito multidimensional", "direito cosmoetico", "direito extrafisico",
            f"{own_flat} cosmico", f"{own_flat} multidimensional", f"{own_flat} cosmoetico", f"{own_flat} extrafisico",
        )
        marked = [
            e for e in found if id(e) not in taken and (
                strip_accents(plain(e["item"].get("title") or "")).lower().strip() == own_flat
                or any(
                    c in strip_accents(plain(f"{e['item'].get('title') or ''} {e['item'].get('text') or ''}")).lower()
                    for c in syn_cues
                )
            )
        ]
        taken.update(id(e) for e in marked)
        defs = [e for e in found if id(e) not in taken and funnel.main_aspect(e) == "definicao"][:SYN_DEFS]
        chosen = (named + marked + defs)[:SYN_MAX]
        read = fixed + chosen
        return {"ids": [cid[id(e)] for e in chosen], "read": len(read), "weak": not (named or marked),
                "text": _entries_text(read, self.bank), "named": len(named)}


    def cards(self, term: str, prefix: str, sense: str, base: dict[str, Any], put, *, no_evidence: bool,
              rel_block: str = "", assoc=None, label: str = "", specialty: str = "",
              ) -> dict[str, int]:
        """As seções de um conceito, em paralelo: as que falam do conceito leem a sua base temática (a triagem roda
        à parte; sem ela, a base inteira com `prefix`), as da Terminologia leem só o termo (análise linguística) e
        partem sem esperar a triagem; as quatro analogias saem uma por chamada. `put(key,
        payload)` recebe cada seção assim que fica pronta. Devolve quantos trechos foram apontados a cada card.
        `specialty` (a do verbete) vai a Especialidades e às analogias (Campos)."""
        st, bank = self.st, self.bank
        acep = acepcao_mod.line(st) if term == self.term else ""
        focus_n: dict[str, int] = {}
        main = main_specialty(term)
        spec = specialty_line(specialty, main)

        def lead(out: dict[str, dict[str, Any]]) -> None:
            """Especialidades Conscienciológicas: a do próprio conceito em primeiro, a do verbete em segundo."""
            card = out.get("analogias_campos")
            if card and not card.get("error") and (card.get("content")
                                                   or card.get("note") in (None, "", cards_mod.EMPTY_NOTE)):
                card["content"] = lead_specialties(card.get("content") or "", term, main, specialty)
                if card["content"] and card.get("note") == cards_mod.EMPTY_NOTE:
                    card.pop("note")  # as especialidades preencheram o card vazio
        # a triagem roda à parte: as seções sobre a palavra (e os termos associados) não a esperam
        tx = ms.ContextPool(max_workers=2, thread_name_prefix=f"dr-themes-{self.job.id[-6:]}")
        # 1.4.161: neologismo ou sigla: a ponte para o português comum, que os cards linguísticos leem
        bridge_fut = (tx.submit(bridge.find, term, sense, st, self.tagged("secao:ponte"), _cache_mode(st))
                      if st.get("termBridge", True) and cards_mod.tab_on("cosmo", st) else None)
        themes_fut = None if no_evidence else tx.submit(self.themes, term, sense, base)

        def get_bridge() -> dict[str, str] | None:
            try:
                b = None if bridge_fut is None else bridge_fut.result()
            except Exception:  # noqa: BLE001
                b = None
            if b and b.get("ontologia") and not self.r.get("sense", {}).get("natureza"):
                # Fallback ontológico pela IA quando regex não detectou
                self.r.setdefault("sense", {})["natureza"] = b["ontologia"]
            if b and b.get("neossinonimo"):
                self.r["neossinonimo"] = b["neossinonimo"]
            # a forma por extenso pelo Thesaurus, quando a IA não a deu (a etimologia e os cognatos a leem)
            full = self.term_expansion(term) if st.get("termBridge", True) else ""
            return bridge.with_expansion(b, term, [full] if full else [])

        def get_themes() -> dict[str, dict[str, Any]] | None:
            return None if themes_fut is None else themes_fut.result()

        def focus(key: str) -> list[str] | None:
            ids = base["focus"](key)
            if ids:
                focus_n[key] = len(ids)
            return ids

        def thematic(key: str, step: str, extra: str, wide: bool = False) -> dict[str, Any]:
            """Um card que lê só a sua base temática (com os fixos à frente); `wide`: a ampliada (revisão)."""
            th = self.widen_theme(term, key) if wide else get_themes()[key]  # type: ignore[index]
            focus_n[key] = len(th["ids"])
            mark = {"thematic": True, "focus": th["ids"], **({"thematicWeak": True} if th["weak"] else {}),
                    **({"widened": True} if th.get("widened") else {})}
            if not th["read"] and blocks.BLOCKS[key]["min"]:
                return {"label": MODULES[key]["label"], "content": "", "note": THEMATIC_NONE_NOTE, "error": None, "ms": 0,
                        **mark}
            system = canon_system(term, sense, th["text"], th["read"], True, thematic=True,
                                  weak=th["weak"])
            if key == "especialidades":
                out = interdisciplinar.run(
                    term, st, self.tagged(step, f"secao:{key}"),
                    canon=system, sense=sense, extra=extra, bank=bank,
                    no_evidence=no_evidence, th_text=th["text"], thematic_meta=mark,
                )
            else:
                out = {**_module_payload(key, term, st, self.tagged(step, f"secao:{key}"), canon=system, extra=extra,
                                         bank=bank, sense=sense), **mark}
                if key == "descritores" and out.get("content") and not out.get("error"):
                    out["content"], gone = descriptors.check_card(
                        term, out["content"], th["text"],
                        synonyms_known=[*thesaurus_equivalents(term), *self.synonym_forms(term)],
                        warn=self.warnings.add,
                    )
                    if gone:
                        out["descriptorsRemoved"] = gone
                        if not out["content"]:
                            out["note"] = descriptors.DESCRIPTORS_NONE_NOTE
            if (not wide and not out.get("content") and not out.get("error") and not th.get("widened")
                    and out.get("note") not in (SER_EMPTY_NOTE, descriptors.DESCRIPTORS_NONE_NOTE) and term in self.theme_raw):
                wide_th = self.widen_theme(term, key)
                if wide_th["read"] > th["read"]:
                    return thematic(key, step, extra, wide=True)
            return out

        def extras(key: str, *, items: bool = True) -> str:
            """O que o card recebe além da base, conforme o registro único (`cards.py`)."""
            want = cards_mod.extras_of(key)
            support = ((get_themes() or {}).get(key) or {}).get("specialties") if "specialties" in want else None
            # a acepção confirmada na porteira vai a todo card que lê o corpus (1.4.211; a nota da base não muda)
            near = ""
            if "near" in want and (cands := self.near_forms(term)):
                near = ("\n\nFORMAS CANDIDATAS A TERMO PRÓXIMO (da porteira e do Thesaurus; passe cada uma pelo teste do "
                        "termo próximo: entram só as que passam e têm trecho na base): " + ", ".join(cands) + "\n")
            return (acep + (rel_block if "relations" in want else "") + near + (spec if "specialty" in want else "")
                    + (items_line(comp_items(st)) if items and "items" in want else "")
                    + (equivalents_line(term, self.synonym_forms(term)) if "equivalents" in want else "")
                    + (specialties_line(support) if support else ""))

        def skip_payload(key: str, why: str) -> dict[str, Any]:
            """O card pulado pelo Orquestrador: recolhido na tela, com o motivo e «gerar mesmo assim»."""
            return {"label": MODULES[key]["label"], "content": "", "note": "", "error": None, "ms": 0,
                    "skipped": {"motivo": why}}

        def one(unit: str) -> list[tuple[str, dict[str, Any]]]:
            """Uma unidade do registro: um card, ou um grupo de cards redigidos juntos (as analogias)."""
            members = cards_mod.group_members(unit, self.order)
            if members:
                gone = {k: why for k in members if (why := self.skipped(k))}
                if len(gone) == len(members):
                    return [(k, skip_payload(k, gone[k])) for k in members]
                themes = get_themes()
                # Termos do dossiê para deduplicar contra os blocos analógicos
                dossie_terms: set[str] = set()
                d_data = (self.r.get("dossieData") or {}) if not self.parts else {}
                for it in (d_data.get("relacoes") or []):
                    if it.get("termo"):
                        dossie_terms.add(str(it["termo"]).strip())
                for it in (d_data.get("contextos") or []):
                    if it.get("sintese"):
                        dossie_terms.add(str(it["sintese"]).strip())

                if themes is None:  # sem a triagem: o grupo numa chamada só, sobre a base inteira
                    out = cards_mod.execute(
                        self, members, lambda: _analogias_payload(term, st, self.tagged(f"secao:{unit}"), canon=prefix,
                                                                  extra=acep + rel_block + spec, focus=focus(unit), bank=bank,
                                                                  no_evidence=no_evidence, sense=sense), part=term if self.parts else "")
                    dedupe_analogias(out, term, dossie_terms)
                    lead(out)
                    out.update({k: skip_payload(k, why) for k, why in gone.items()})
                    return list(out.items())
                # um bloco por chamada, cada um com a sua base; depois, sai o item já dito num bloco anterior
                with ms.ContextPool(max_workers=len(members)) as ax:
                    futs = {k: ax.submit(cards_mod.execute, self, k,
                                         (lambda k=k: thematic(k, f"secao:{unit}", extras(k))), part=term if self.parts else "")
                            for k in members if k not in gone}
                    out = {k: f.result() for k, f in futs.items()}
                dedupe_analogias(out, term, dossie_terms)
                for p in out.values():  # o bloco que a deduplicação esvaziou
                    cards_mod.mark_empty(p)
                lead(out)
                out.update({k: skip_payload(k, why) for k, why in gone.items()})
                return list(out.items())
            reads = cards_mod.reads_of(unit, cite_fallback=bool(MODULES[unit].get("cite")))
            if reads == "corpus":
                return [(unit, cards_mod.execute(self, unit, assoc, part=term if self.parts else ""))]
            if reads == "word":  # Terminologia: só o termo (e a ponte, no neologismo e na sigla); não espera a triagem
                b = get_bridge()
                focus_ctx = ""
                if unit == "cognatos":
                    raw_sense = self.sense_text() if hasattr(self, "sense_text") else sense
                    focus_ctx = cognatos_focus(
                        term,
                        query=str(getattr(self, "query", "") or ""),
                        plan=getattr(self, "plan", None),
                        sense=raw_sense,
                    )
                payload = cards_mod.execute(
                    self, unit, lambda: _module_payload(unit, term, st, self.tagged(f"secao:{unit}"),
                                                        extra=extras(unit) + bridge.line(unit, b, term) + focus_ctx),
                    part=term if self.parts else "")
                if (sh := bridge.shown(unit, b)) and not payload.get("error"):
                    payload["bridge"] = sh
                if not payload.get("error") and not str(payload.get("content") or "").strip() and not payload.get("note"):
                    payload["note"] = ("Nenhum cognato pertinente ao foco da pesquisa." if unit == "cognatos"
                                       else WORD_EMPTY_NOTE)  # o card vazio diz que ficou vazio (antes, nada)
                return [(unit, payload)]
            if why := self.skipped(unit):
                return [(unit, skip_payload(unit, why))]
            return [(unit, cards_mod.execute(self, unit, lambda: content(unit), part=term if self.parts else ""))]

        def content(unit: str, instr: str = "", cur: str = "") -> dict[str, Any]:
            """Um card de conteúdo fora dos grupos: a sua base temática (triagem por bloco ou, na Sinonimologia, por
            formas) ou, sem a triagem, a temática geral. `instr`: a instrução da revisão do Orquestrador (refazer)."""
            more = review_mod.instruction(instr, cur)
            if unit == "sinonimologia":
                syn = self.synonym_base(term, base)
                focus_n[unit] = len(syn["ids"])
                # Remove da lente da Sinonimologia a nota "TRECHOS PELOS SINÔNIMOS NA BASE" (que instrui o Dossiê a tratar
                # tais formas apenas como palavras próximas e excluir o que vale para elas), pois aqui elas são os próprios
                # sinônimos candidatos a avaliar.
                sense_syn = (sense or "").split("\n\nTRECHOS PELOS SINÔNIMOS NA BASE:")[0] if sense else ""
                if sense and "\n\nTRECHOS PELOS SINÔNIMOS NA BASE:" in sense:
                    tail = sense.split("\n\nTRECHOS PELOS SINÔNIMOS NA BASE:", 1)[1]
                    if "\n\n" in tail:
                        sense_syn += "\n\n" + tail.split("\n\n", 1)[1]
                system = canon_system(term, sense_syn, syn["text"], syn["read"], True, thematic=True, weak=syn["weak"])
                payload = {**_module_payload(unit, term, st, self.tagged(f"secao:{unit}"), canon=system,
                                             extra=extras(unit, items=False) + more, bank=bank,
                                             no_evidence=no_evidence, sense=sense_syn),
                           "thematic": True, "focus": syn["ids"], "selection": "formas", "named": syn["named"]}
                if payload.get("content") and not payload.get("error"):
                    # o tipo de item: só fica o que é outro nome do mesmo conceito (não o vizinho, o caso particular);
                    # 1.4.228: com o sentido, onde vêm as definições («Definição. Paracérebro: cérebro extrafísico…»)
                    payload["content"], gone = synonyms.check_card(
                        term, payload["content"], syn["text"] + "\n\n" + (sense_syn or ""),
                        registered=[*thesaurus_equivalents(term), *self.synonym_forms(term)],
                        warn=self.warnings.add,
                    )
                    if gone:
                        payload["synonymsRemoved"] = gone
                        if not payload["content"]:
                            payload["note"] = SYNONYMS_NONE_NOTE
                return payload
            themes = get_themes()
            if themes is not None and unit in themes:
                return thematic(unit, f"secao:{unit}", extras(unit) + more, wide=bool(instr))
            if unit == "especialidades":
                f_ids = focus(unit)
                return interdisciplinar.run(
                    term, st, self.tagged(f"secao:{unit}"),
                    canon=prefix, sense=sense, extra=extras(unit, items=False) + more,
                    focus=f_ids, bank=bank, no_evidence=no_evidence,
                    th_text=base.get("text") or (_entries_text(base["entries"], bank) if bank is not None else ""),
                    thematic_meta={"focus": f_ids} if f_ids else None,
                )
            out = _module_payload(unit, term, st, self.tagged(f"secao:{unit}"), canon=prefix,
                                  extra=extras(unit, items=False) + more, focus=focus(unit), bank=bank,
                                  no_evidence=no_evidence, sense=sense)
            if unit == "descritores" and out.get("content") and not out.get("error"):
                out["content"], gone = descriptors.check_card(
                    term, out["content"], base.get("text") or "",
                    synonyms_known=[*thesaurus_equivalents(term), *self.synonym_forms(term)],
                    warn=self.warnings.add,
                )
                if gone:
                    out["descriptorsRemoved"] = gone
                    if not out["content"]:
                        out["note"] = descriptors.DESCRIPTORS_NONE_NOTE
            return out

        keys = cards_mod.card_units(self.order)
        made: dict[str, dict[str, Any]] = {}
        done = 0
        ex = ms.ContextPool(max_workers=12, thread_name_prefix=f"dr-cards-{self.job.id[-6:]}")
        try:
            futs = [ex.submit(one, k) for k in keys]
            # cada seção aparece assim que fica pronta (a interface ordena pela ordem do caderno)
            for fut in as_completed(futs):
                for key, payload in fut.result():
                    made[key] = payload
                    put(key, payload)
                    if payload.get("error"):
                        self.warnings.add(f"Card «{payload.get('label') or key}»: falha na geração ({str(payload['error'])[:120]}).")
                    done += 1
                    if not label:  # com vários conceitos, o pill vai pelo tempo de todos (finish_multi)
                        self.timed_bump("modulos", done / len(self.order), self.sections_t0, self.sections_typical)
                    self.job.detail("modulos", f"{label}{done}/{len(self.order)} · {payload['label']}")
                self.job.check()
        finally:
            # cancelada (ou com erro), a pesquisa não espera as chamadas à IA que ainda estão em andamento
            ex.shutdown(wait=False, cancel_futures=True)
            tx.shutdown(wait=False, cancel_futures=True)
        cards_mod.flag_repeated(self, made, part=term if self.parts else "")  # a repetição entre cards: só sinalizada (ADR 0002, decisão 7)
        # como refazer cada card de conteúdo (revisão do Orquestrador, review.py): a instrução vai ao pedido e, nos
        # blocos com triagem, a base é ampliada uma vez; o refeito substitui o card (put)
        themes = None if themes_fut is None or not themes_fut.done() or themes_fut.exception() else themes_fut.result()
        redo: dict[str, Any] = {}

        def _keep_if_valid(k: str, payload: dict[str, Any], instr: str = "") -> dict[str, Any]:
            old = made.get(k) or {}
            old_has = bool(str(old.get("content") or "").strip())
            if not payload.get("error") and not str(payload.get("content") or "").strip():
                if review_mod.allows_empty_redo(instr, payload):
                    cards_mod.mark_empty(payload)
                    payload["clearedByReview"] = True
            if old_has and (payload.get("error") or (not str(payload.get("content") or "").strip() and not payload.get("note"))):
                put(k, old)
                return old
            put(k, payload)
            return payload

        def redo_block(k: str, instr: str) -> dict[str, Any]:
            cur = str((made.get(k) or {}).get("content") or "")
            payload = thematic(k, f"secao:{k}", extras(k) + review_mod.instruction(instr, cur), wide=True)
            if k == "analogias_campos":
                lead({k: payload})
            return _keep_if_valid(k, payload, instr)

        def redo_content(k: str, instr: str) -> dict[str, Any]:
            cur = str((made.get(k) or {}).get("content") or "")
            payload = content(k, instr, cur)
            return _keep_if_valid(k, payload, instr)

        def redo_assoc(instr: str) -> dict[str, Any]:
            # 1.4.226: os Termos Associados (base do corpus, sem a triagem) refazem o levantamento com a instrução
            payload = self.run_associated(term, review_mod.instruction(instr))
            put("termos_associados", payload)
            return payload

        for k, p in made.items():
            if k == "termos_associados" and not p.get("skipped") and not p.get("error"):
                redo[k] = redo_assoc
                continue
            if cards_mod.CARDS.get(k) is None or cards_mod.CARDS[k].categoria != "conteudo" or p.get("skipped"):
                continue
            if k.startswith("analogias_"):  # só com a triagem (sem ela, as quatro saem de uma chamada só)
                if themes is not None and k in themes:
                    redo[k] = lambda instr, k=k: redo_block(k, instr)
            elif cards_mod.reads_of(k, cite_fallback=True) != "corpus":
                redo[k] = lambda instr, k=k: redo_content(k, instr)
        self.card_redo[term] = {"redo": redo, "made": made}
        return focus_n


    def dossie_and_modules(self) -> None:
        job, r, st, term = self.job, self.r, self.st, self.term
        # 4. Base canônica e dossiê
        self.wait_context()
        job.check()
        if any(s["id"] == "dossie" and s["status"] == "running" for s in job.steps):  # já contando desde as notas da IA
            job.detail("dossie", "Montando a base canônica e sintetizando o sentido técnico…")
            frm = NOTES_SHARE
        else:
            job.step("dossie", "running", "Montando a base canônica e sintetizando o sentido técnico…")
            frm = 0.0
        # a redação é uma chamada só, sem andamento por dentro: estimada pela duração aprendida neste modelo e esforço
        dossie_key = "dossie:" + ":".join(card_model("dossie", st))
        with self.feed_lock:
            self.writing = True
            job.estimate("dossie", frm, durations.typical(dossie_key, DOSSIE_TYPICAL_MS))
        t_write = time.perf_counter()
        if self.sem_future is not None:
            # semântica (só ela ou híbrida): os trechos que ela trouxe, já com nota da IA e sem os repetidos da
            # léxica, também concorrem à base — o conceito dito com outras palavras
            try:
                sem_items = self.sem_future.result()[1]
                for s in _semantic_as_sources({"items": sem_items.get("pool") or sem_items["items"]}):
                    for it in s["items"]:
                        it["via"] = "semantic"
                    self.entrada += [{"source": s["label"], "indexId": s["indexId"], "item": it} for it in s["items"]]
            except Exception:  # noqa: BLE001  (o erro é registrado na coleta da semântica)
                pass
        pinned = ([definologia_entry(r["definologia"])] if r.get("definologia") else []) + self.gl_pinned
        base = self.canon(term, self.entrada, pinned)
        chosen = base["entries"]
        r["canon"] = base["public"]
        n_deep = sum(1 for e in self.entrada if e["item"].get("beyondTop"))  # vindos de além do top do BM25
        n_sem = sum(1 for e in chosen if e["item"].get("via") == "semantic") if self.read_lex else 0  # léxica e semântica
        self.reading = reading_of(base, self.forms_extra,
                                  **({"semanticRead": n_sem} if n_sem else {}),
                                  **({"beyondTop": n_deep, "beyondTopRead": sum(1 for e in chosen if e["item"].get("beyondTop"))}
                                     if n_deep else {}))
        # 1.5.001: a família na base; 1.5.002: as locuções; D1: Decisions API primária para natureza e polaridade
        # com fallback determinístico em infer_natureza / infer_polaridade quando offline.
        sense_raw = self.sense_text()
        dec = sentido.classify_semantics_decisions(term, sense_raw, warn=self.warnings.add) if sense_raw else {}
        nat = dec.get("natureza") or sentido.infer_natureza(term, sense_raw)
        pol = dec.get("polaridade") or sentido.infer_polaridade(term, sense_raw)
        confianca = dec.get("confianca") or {}
        notes = [("irmas", self.sisters_note()), ("familia", radical.family_note(term, chosen)),
                 ("locucoes", neology.locutions_note(term, base.get("keyed") or [])),
                 ("sinonimos", sentido.synonym_note(term, chosen, base.get("ids") or [])),  # 1.5.005
                 ("natureza", sentido.natureza_note(term, nat)),
                 ("polaridade", sentido.polaridade_note(term, pol))]
        remember_article(term, [t for _k, t in base.get("keyed") or []])  # 1.5.005: o artigo pelo corpus
        sense = self.sense_text() + "".join(t for _k, t in notes)
        r["sense"] = sentido.payload(self.sense_text(), self.sense_origins(), notes)  # 1.5.003: o card da Canônica
        if nat:
            r["sense"]["natureza"] = nat
        if pol:
            r["sense"]["polaridade"] = pol
        if confianca:
            r["sense"]["confianca"] = confianca
        prefix = canon_system(term, sense, base["text"], base["read"], True)  # a temática geral (bases.geral)
        has_sense = bool(pinned or (self.compound_glossary() if self.compound else r["glossary"]["context"]))
        composite = ""
        kind = (self.lex_fallback or {}).get("kind", "exact")
        pieces = (self.lex_fallback or {}).get("pieces") or self.compound or []
        names = " e ".join(f"«{p}»" for p in pieces)
        if self.compound and not r.get("definologia"):
            # composta: o dossiê se apoia no sentido de cada conceito e nos parágrafos em que aparecem juntos
            composite = dossie_composite(term, self.compound, together=kind != "exact")

        # 5. Seções: leem a base (as sobre a palavra, só o sentido), não a compreensão — partem já, em paralelo.
        # Sem evidência (a mesma regra do _make_dossie), as sobre o conceito também não são redigidas.
        no_evidence = kind in ("any", "apart") or not (base["found"] or has_sense) or bool(composite and not base["found"])
        job.step("modulos", "running", "Gerando as seções…")
        # 11 seções em paralelo, sem medida por dentro: pelo tempo (duração aprendida neste modelo e esforço), com
        # avanço a cada seção pronta
        sections_key = "modulos:" + ":".join(card_model("sinonimia", st))
        self.sections_t0 = time.perf_counter()
        self.sections_typical = durations.typical(sections_key, SECTIONS_TYPICAL_MS)
        job.estimate("modulos", 0.0, self.sections_typical)

        def put(key: str, payload: dict[str, Any]) -> None:
            bloco.capture(self, term, key, payload)  # ADR 0004, fase 4a: o JSON do card vira bloco (result.blocos)
            r["modules"][key] = payload
            job.touch_result()

        def sections_job() -> dict[str, int]:
            # o bloco de relações espera o Thesaurus (até 5 s): fora da compreensão
            focus = self.cards(
                term, prefix, sense, base, put, no_evidence=no_evidence, rel_block=self.relations_block(),
                specialty=(r.get("definologia") or {}).get("especialidade") or "",
                assoc=lambda: self.assoc_future.result())  # type: ignore[union-attr]  (em andamento desde o início)
            # prontas: o Painel marca a etapa já, sem esperar a compreensão
            errors = [m["label"] for m in r["modules"].values() if m["error"]]
            if not errors:
                durations.record(sections_key, 1000 * (time.perf_counter() - self.sections_t0))
            job.step("modulos", "error" if len(errors) == len(self.order) else "done",
                     f"{len(self.order) - len(errors)}/{len(self.order)} seções" + (f" · falhas: {', '.join(errors)}" if errors else ""))
            return focus

        spool = ms.ContextPool(max_workers=3, thread_name_prefix=f"dr-sections-{job.id[-6:]}")
        sections = spool.submit(sections_job)
        sist = spool.submit(self.sistema_job, term, sense, base, r, no_evidence) if self.sist_on else None
        foc = spool.submit(self.focus_job, term, sense, no_evidence) if self.focus_on else None
        spool.shutdown(wait=False)
        dossie_on = cards_mod.tab_on("dossie", st)
        try:
            if not dossie_on:
                dossie, note = "", ""
                r["dossie"], r["dossieNote"] = dossie, note
                job.step("dossie", "skipped", "Não será processada: aba fora de foco nos Ajustes")
            elif kind in ("any", "apart"):  # nem a frase nem os termos juntos: compor seria inventar a articulação
                dossie, note = "", (f"Sem evidência no corpus: «{term}» não ocorre nas obras selecionadas, e {names} "
                                    "não aparecem juntos em nenhum parágrafo delas. O dossiê não foi redigido "
                                    "para não inventar.")
                r["dossie"], r["dossieNote"] = dossie, note
            else:
                dossie, note = self.write_dossie(term, prefix + acepcao_mod.line(st), base, has_sense, composite)
                if dossie:
                    durations.record(dossie_key, 1000 * (time.perf_counter() - t_write))
                r["dossie"], r["dossieNote"] = dossie, note
                if dossie:
                    r["dossieData"] = dossie_to_data(dossie)
            if dossie and composite:
                where = "dos parágrafos em que aparecem juntos" if kind != "exact" else "dos parágrafos em que a expressão ocorre"
                r["dossieComposite"] = {
                    "parts": self.compound,
                    "note": f"Definição composta: «{term}» não é verbete nem entrada do glossário. O texto foi composto "
                            f"a partir do sentido de {' e '.join(f'«{p}»' for p in self.compound)} e {where}.",
                }
            if dossie_on:
                job.step("dossie", "done", note and "sem evidência no corpus" or
                         f"{len(chosen)} trechos na base canônica" + (" · definição composta" if composite else ""))
        except Exception as exc:  # noqa: BLE001
            r["dossie"] = ""
            job.step("dossie", "error", str(exc)[:300])
            self.warnings.add(f"Dossiê: falha na geração ({str(exc)[:120]}).")
        job.check()

        # as seções partiram junto com a compreensão: aqui só se espera que terminem
        self.reading["sections"] = sections.result()
        if sist is not None:
            sist.result()
            self.sistema_step()
        if foc is not None:
            foc.result()
        self.dedupe_into(r)
        if r.get("dossie"):
            r["dossieData"] = dossie_to_data(r["dossie"])
        self.review_concept(term, r, prefix, base, has_sense, composite)

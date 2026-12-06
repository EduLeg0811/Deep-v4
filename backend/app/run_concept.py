"""A pesquisa de um conceito até as seções: a base canônica, o sentido, a triagem das bases temáticas e os cards que
continuam (Terminologia, Sinonimologia, Termos Associados, Relações Interdisciplinares). O conteúdo da Compreensão sai
dos blocos (blocos_run.py, ADR 0005), em segundo plano."""
from __future__ import annotations

import time
from concurrent.futures import as_completed
from typing import Any

from . import acepcao as acepcao_mod, bases, bloco, tematica, bridge, cards as cards_mod, durations, funnel, interdisciplinar, neology, radical, sentido, synonyms
from . import mainserver as ms
from .prompts_common import canon_system, remember_article, specialty_line
from .prompts_cards import MODULES, cognatos_focus
from .rerank import sense_input
from .run_common import (CANON_TEXT, LAYER_FORMS, LAYER_KINDS, RATED_TEXT,
                         SECTIONS_TYPICAL_MS, SYNONYMS_NONE_NOTE,
                         definologia_entry, log, reading_of, thesaurus_funnel_forms)
from .steps import (_cache_mode, _entries_text, _module_payload,
                    _semantic_as_sources, card_model, equivalents_line, main_specialty, thesaurus_equivalents)
from .textutil import contains_term, norm, plain, term_regexes



WORD_EMPTY_NOTE = "A análise da palavra não trouxe itens para este termo."
SYN_MAX = 160  # trechos da base temática da Sinonimologia (ADR 0002, decisão 5)
SYN_MARKED_PRIORITY = 80  # prioridade garantida para trechos com marcadores explícitos/Sinonimologia
SYN_DEFS = 20  # vagas dos que definem o termo, depois dos que trazem um outro nome
SYN_FORM_MIN = 4  # letras mínimas de uma forma candidata (as curtas, como «ser», casam com quase tudo)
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
        return {"source": e["source"], "indexId": e.get("indexId") or "", "row": it.get("row"),
                "title": plain(str(it.get("title") or "")), "page": meta.get("Pág.") or "",
                "number": meta.get("Nº") or "", "text": raw[:chars], "trimmed": len(raw) > chars,
                "level": funnel.level(e), "aspect": funnel.main_aspect(e),
                **({"ratingStatus": it["ratingStatus"]} if it.get("ratingStatus") else {}),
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

    def canon(self, term: str, entries: list[funnel.Entry], pinned: list[funnel.Entry]) -> bases.Canonica:
        """A base canônica de um conceito (bases.build_canonica), a partir da base de entrada dele."""
        return bases.build_canonica(self, bases.Entrada(term, list(entries), list(pinned)))  # type: ignore[arg-type]


    def themes(self, term: str, sense: str, base: dict[str, Any]) -> dict[str, dict[str, Any]] | None:
        """Bases temáticas dos cards (tematica.py): a triagem dos trechos da base (os fixos não passam por ela e entram
        em todas, à frente) e, para cada card, os números [T#] e o texto que ele lê. Cada trecho da aba Canônica
        guarda em quais bases entrou. None sem a triagem: os cards leem a base inteira, como antes."""
        entries, ids, bank = base["entries"], base["ids"], self.bank
        n_fixed = base["public"]["stats"]["pinned"]
        fixed, found = entries[:n_fixed], entries[n_fixed:]
        keys = [k for k in tematica.TEMATICAS if k in self.order]
        lenses = (self.tab("blocos").get("lentes") or {}) if (term == self.term or term in (self.parts or ())) else {}
        scores = tematica.triagem(sense_input(term, sense), term, found, keys, lenses)
        if scores is None:
            self.warnings.add(f"«{term}»: triagem das bases temáticas indisponível — cada card leu a base inteira."
                              if self.parts else
                              "Triagem das bases temáticas indisponível — cada card leu a base canônica inteira.")
            return None
        cid = {id(e): c for e, c in zip(entries, ids)}
        # 1.4.179: o card lê só a base (sem a busca semântica de reforço): sem trechos que passem, fica fraca
        out: dict[str, dict[str, Any]] = {}
        tags: dict[str, dict[str, Any]] = {cid[id(e)]: {"blocks": [], "blockScores": {
            k: scores[k][n] for k in keys if scores[k][n] is not None}} for n, e in enumerate(found)}
        rules: dict[str, dict[str, Any]] = {}  # aba Canônica: a regra de cada triagem e quantos trechos passaram
        skip = (main_specialty(term), term)  # a especialidade do próprio conceito está em quase todo trecho
        self.theme_raw[term] = {"found": found, "scores": scores, "skip": skip, "fixed": fixed, "cid": cid}
        for k in keys:
            chosen, weak = tematica.thematic(found, scores[k], k, skip)
            widened = False
            if weak:  # 1.4.210: abaixo do mínimo no corte do card, a base desce já ao corte da canônica (até o teto)
                wide, wide_weak = tematica.thematic(found, scores[k], k, skip, cut=bases.cut(self.st))
                if len(wide) > len(chosen):
                    chosen, weak, widened = wide, wide_weak, True
            spec = tematica.TEMATICAS[k]
            read = fixed + chosen
            out[k] = {"ids": [cid[id(e)] for e in chosen], "read": len(read), "weak": weak,
                      "text": _entries_text(read, bank), **({"widened": True} if widened else {})}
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


    def widen_theme(self, term: str, key: str) -> dict[str, Any]:
        """A base temática ampliada de um card, para o card refeito pela revisão (ADR 0002, decisão 10): o corte da
        triagem desce até o da canônica, uma vez."""
        raw = self.theme_raw[term]
        chosen, weak = tematica.thematic(raw["found"], raw["scores"][key], key, raw["skip"], cut=bases.cut(self.st))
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
        # 1.5.026 / E1.3: trechos com marcadores linguísticos explícitos de sinonímia/equivalência têm prioridade
        # garantida na base da Sinonimologia para não serem cortados quando há muitos trechos em `named`.
        from .textutil import strip_accents
        own_flat = strip_accents(plain(term)).lower().strip()
        syn_cues = (
            "sinonimologia", "neossinonim", "sinonim", "tambem chamad", "denominad",
            "conhecid", "equivale", "outro nome", "apelidad", "ou seja", "significa", "isto e",
        )
        marked = [
            e for e in found if (
                strip_accents(plain(e["item"].get("title") or "")).lower().strip() == own_flat
                or any(
                    c in strip_accents(plain(f"{e['item'].get('title') or ''} {e['item'].get('text') or ''}")).lower()
                    for c in syn_cues
                )
            )
        ]
        # Ordena `marked` colocando seções explícitas de Sinonimologia e verbetes homônimos no topo.
        def _mark_prio(e: funnel.Entry) -> int:
            txt = strip_accents(plain(f"{e['item'].get('title') or ''} {e['item'].get('text') or ''}")).lower()
            if "sinonimologia" in txt or "neossinonim" in txt:
                return 0
            if strip_accents(plain(e["item"].get("title") or "")).lower().strip() == own_flat:
                return 1
            return 2

        marked.sort(key=_mark_prio)
        marked_ids = {id(e) for e in marked}
        named_only = [e for e in named if id(e) not in marked_ids]
        taken = marked_ids | {id(e) for e in named_only}
        defs = [e for e in found if id(e) not in taken and funnel.main_aspect(e) == "definicao"][:SYN_DEFS]
        chosen = (marked[:SYN_MARKED_PRIORITY] + named_only + marked[SYN_MARKED_PRIORITY:] + defs)[:SYN_MAX]
        read = fixed + chosen
        return {"ids": [cid[id(e)] for e in chosen], "read": len(read), "weak": not (named or marked),
                "text": _entries_text(read, self.bank), "named": len(named)}


    def cards(self, term: str, prefix: str, sense: str, base: dict[str, Any], put, *, no_evidence: bool,
              rel_block: str = "", assoc=None, label: str = "", specialty: str = "",
              ) -> dict[str, int]:
        """Os cards de um conceito fora dos blocos, em paralelo (1.6.003): os da Terminologia leem só o termo (e a
        ponte) e não esperam a triagem; a Sinonimologia lê a base por formas; Especialidades (aba Interrelações) lê a
        sua base temática (sem a triagem, a base inteira com `prefix`); os de corpus (Termos associados) vêm de
        `assoc`. `put(key, payload)` recebe cada card assim que fica pronto. Devolve quantos trechos foram apontados a
        cada card. `specialty` (a do verbete) vai a Especialidades."""
        st, bank = self.st, self.bank
        acep = acepcao_mod.line(st, term=term, main_term=self.term)
        focus_n: dict[str, int] = {}
        main = main_specialty(term)
        spec = specialty_line(specialty, main)

        # a triagem roda à parte: as seções sobre a palavra (e os termos associados) não a esperam
        tx = ms.ContextPool(max_workers=2, thread_name_prefix=f"dr-themes-{self.job.id[-6:]}")
        # 1.4.161: neologismo ou sigla: a ponte para o português comum, que os cards linguísticos leem
        bridge_fut = (tx.submit(bridge.find, term, sense, st, self.tagged("secao:ponte"), _cache_mode(st))
                      if st.get("termBridge", True) and cards_mod.tab_on("terminologia", st) else None)
        has_tematicas = any(k in tematica.TEMATICAS for k in self.order)
        themes_fut = tx.submit(self.themes, term, sense, base) if (not no_evidence and has_tematicas) else None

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
            """Especialidades sobre a sua base temática (com os fixos à frente); `wide`: a ampliada, quando a primeira
            saiu vazia."""
            th = self.widen_theme(term, key) if wide else get_themes()[key]  # type: ignore[index]
            focus_n[key] = len(th["ids"])
            mark = {"thematic": True, "focus": th["ids"], **({"thematicWeak": True} if th["weak"] else {}),
                    **({"widened": True} if th.get("widened") else {})}
            system = canon_system(term, sense, th["text"], th["read"], True, thematic=True, weak=th["weak"])
            out = interdisciplinar.run(term, st, self.tagged(step, f"secao:{key}"), canon=system, sense=sense,
                                       extra=extra, bank=bank, no_evidence=no_evidence, th_text=th["text"],
                                       thematic_meta=mark)
            if (not wide and not out.get("content") and not out.get("error") and not th.get("widened")
                    and term in self.theme_raw):
                wide_th = self.widen_theme(term, key)
                if wide_th["read"] > th["read"]:
                    return thematic(key, step, extra, wide=True)
            return out

        def extras(key: str) -> str:
            """O que o card recebe além da base, conforme o registro único (`cards.py`); a acepção confirmada na
            porteira vai a todos (1.4.211)."""
            want = cards_mod.extras_of(key)
            return (acep + (rel_block if "relations" in want else "") + (spec if "specialty" in want else "")
                    + (equivalents_line(term, self.synonym_forms(term)) if "equivalents" in want else ""))

        def one(unit: str) -> list[tuple[str, dict[str, Any]]]:
            """Uma unidade do registro: um card."""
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
            return [(unit, cards_mod.execute(self, unit, lambda: content(unit), part=term if self.parts else ""))]

        def content(unit: str) -> dict[str, Any]:
            """A Sinonimologia (base por formas) ou Especialidades (base temática; sem a triagem, a base inteira)."""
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
                                             extra=extras(unit), bank=bank,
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
                return thematic(unit, f"secao:{unit}", extras(unit))
            f_ids = focus(unit)
            return interdisciplinar.run(
                term, st, self.tagged(f"secao:{unit}"),
                canon=prefix, sense=sense, extra=extras(unit),
                focus=f_ids, bank=bank, no_evidence=no_evidence,
                th_text=base.get("text") or (_entries_text(base["entries"], bank) if bank is not None else ""),
                thematic_meta={"focus": f_ids} if f_ids else None,
            )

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
        return focus_n


    def concept_sense(self, term: str, text: str, origins: list[str], base: dict[str, Any],
                      extra: list[tuple[str, str]] = ()) -> tuple[str, dict[str, Any]]:  # type: ignore[assignment]
        """O sentido de um conceito, o mesmo na pesquisa única e em cada conceito de uma consulta com vários
        (1.6.006): natureza e polaridade pela Decisions (D1), com a regra local de reserva; as notas da base (família,
        locuções, sinônimos, natureza, polaridade; `extra` antes delas); o artigo pelo corpus. Devolve o sentido que
        os cards leem (o texto e as notas) e o card «Sentido»."""
        chosen, keyed = base["entries"], base.get("keyed") or []
        dec = sentido.classify_semantics_decisions(term, text, warn=self.warnings.add) if text else {}
        nat = dec.get("natureza") or sentido.infer_natureza(term, text)
        pol = dec.get("polaridade") or sentido.infer_polaridade(term, text)
        notes = [*extra, ("familia", radical.family_note(term, chosen)),
                 ("locucoes", neology.locutions_note(term, keyed)),
                 ("sinonimos", sentido.synonym_note(term, chosen, base.get("ids") or [])),
                 ("natureza", sentido.natureza_note(term, nat)),
                 ("polaridade", sentido.polaridade_note(term, pol))]
        remember_article(term, [t for _k, t in keyed])
        card = sentido.payload(text, origins, notes)
        for k, v in (("natureza", nat), ("polaridade", pol), ("confianca", dec.get("confianca") or {})):
            if v:
                card[k] = v
        return text + "".join(t for _k, t in notes), card

    def dossie_and_modules(self) -> None:
        job, r, st, term = self.job, self.r, self.st, self.term
        # 4. Base canônica e sentido (a etapa «dossie», desde a 1.6.000 «Base canônica»)
        self.wait_context()
        job.check()
        if any(s["id"] == "canonica" and s["status"] == "running" for s in job.steps):  # já contando desde as notas da IA
            job.detail("canonica", "Montando a base canônica e o sentido técnico…")
        else:
            job.step("canonica", "running", "Montando a base canônica e o sentido técnico…")
        with self.feed_lock:
            self.writing = True
        semantic = []
        if self.sem_future is not None:
            # semântica (só ela ou híbrida): os trechos que ela trouxe, já com nota da IA e sem os repetidos da
            # léxica, também concorrem à base — o conceito dito com outras palavras
            try:
                sem_items = self.sem_future.result()[1]
                for s in _semantic_as_sources({"items": sem_items.get("pool") or sem_items["items"]}):
                    for it in s["items"]:
                        it["via"] = "semantic"
                    semantic.extend({"source": s["label"], "indexId": s["indexId"], "item": it} for it in s["items"])
            except Exception:  # noqa: BLE001  (o erro é registrado na coleta da semântica)
                pass
        self.entrada = self.merge_concept_candidates(self.entrada, semantic)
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
        # o sentido (o card da Visão geral), o mesmo núcleo de cada conceito de uma consulta com vários
        sense, r["sense"] = self.concept_sense(term, self.sense_text(), self.sense_origins(), base,
                                               [("irmas", self.sisters_note())])
        prefix = canon_system(term, sense, base["text"], base["read"], True)  # a temática geral (bases.geral)
        has_sense = bool(pinned or (self.compound_glossary() if self.compound else r["glossary"]["context"]))
        kind = (self.lex_fallback or {}).get("kind", "exact")
        pieces = (self.lex_fallback or {}).get("pieces") or self.compound or []
        names = " e ".join(f"«{p}»" for p in pieces)
        # composta (sem verbete nem glossário): a Compreensão parte do sentido de cada conceito
        composite = bool(self.compound and not r.get("definologia"))

        # 5. Seções: leem a base (as sobre a palavra, só o sentido), não a compreensão — partem já, em paralelo.
        # Sem evidência (a mesma regra do _make_dossie), as sobre o conceito também não são redigidas.
        no_evidence = kind in ("any", "apart") or not (base["found"] or has_sense) or (composite and not base["found"])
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
            job.touch_result("modules", "blocos")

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
            if not self.order:  # 1.6.016: nenhuma seção nesta pesquisa (Terminologia e Neologia desligadas): não é erro
                job.step("modulos", "skipped", "Nenhuma seção nesta pesquisa (abas desligadas nos Ajustes)")
            else:
                job.step("modulos", "error" if len(errors) == len(self.order) else "done",
                         f"{len(self.order) - len(errors)}/{len(self.order)} seções" + (f" · falhas: {', '.join(errors)}" if errors else ""))
            return focus

        spool = ms.ContextPool(max_workers=3, thread_name_prefix=f"dr-sections-{job.id[-6:]}")
        sections = spool.submit(sections_job)
        spool.shutdown(wait=False)
        # 1.6.000 (ADR 0005): a Compreensão sai dos blocos; esta etapa é a base e o sentido
        if kind in ("any", "apart"):  # nem a frase nem os termos juntos: os blocos ficam sem base, e a tela diz por quê
            r["aviso"] = (f"Sem evidência no corpus: «{term}» não ocorre nas obras selecionadas, e {names} não "
                               "aparecem juntos em nenhum parágrafo delas. A Compreensão não foi redigida para não inventar.")
        if composite:
            where = "dos parágrafos em que aparecem juntos" if kind != "exact" else "dos parágrafos em que a expressão ocorre"
            r["composto"] = {
                "parts": self.compound,
                "note": f"Expressão composta: «{term}» não é verbete nem entrada do glossário. A Compreensão parte do "
                        f"sentido de {' e '.join(f'«{p}»' for p in self.compound)} e {where}.",
            }
        job.step("canonica", "done", f"{len(chosen)} trechos na base canônica" + (" · expressão composta" if composite else ""))
        job.check()

        # as seções partiram junto com a compreensão: aqui só se espera que terminem
        self.reading["sections"] = sections.result()

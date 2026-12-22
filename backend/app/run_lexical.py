"""Busca léxica e funil: os parágrafos de cada obra, as notas da IA e as formas do Thesaurus que entram na base."""
from __future__ import annotations

import math
from concurrent.futures import Future
from dataclasses import dataclass, field
from typing import Any, Callable

from . import clusters, compound, funnel, interpret, rare, triagem
from . import corpus_gate, mainserver as ms
from .compound import locution_forms, sister_phrases
from .config import DEFAULTS
from .run_common import (defines, by_source, form_pats, matched_form, BEYOND_MAX, BEYOND_TAKE, EXTRA_RANK,
                         FUNNEL_EXTRA, LAYER_EXTRA, FAMILY_MAX, LAYER_FORMS, LAYER_KINDS, NOTES_SHARE, SISTER_SHARE, log,
                         own_term, thesaurus_funnel_forms)
from .steps import cache_mode, lexical_item, pretty_label, Cancelled, EXPLAIN_POOL, EXPLAIN_Q, explain_questions, lexical_query, or_forms
from .textutil import is_boolean, is_inflection, norm, query_matches, term_and_inflections, term_regexes
from .handoff import LEXICA, LEXICA_CONCEITO, NOTAS


@dataclass(frozen=True)
class PlanoEntrada:
    """O que a base de entrada de um termo lê em cada obra além dos parágrafos dele: as formas do núcleo (variantes,
    siglas), as camadas do léxico (Família, Vizinhança), os sinônimos de mesmo sentido, as expressões irmãs (só a
    locução pesquisada sozinha as tem) e as linhas da busca semântica do termo raro. O termo sozinho e cada conceito
    de «cada um» montam o seu plano e passam pelo mesmo `extras_da_obra`."""
    nucleo: list[str]
    camadas: dict[str, list[str]] = field(default_factory=dict)
    sinonimos: list[str] = field(default_factory=list)
    irmas: list[str] = field(default_factory=list)
    semantica: list[dict[str, Any]] = field(default_factory=list)

    def vazio(self) -> bool:
        """Nada a ler nas obras além dos parágrafos do termo."""
        return not (self.nucleo or any(self.camadas.values()) or self.sinonimos or self.irmas or self.semantica)


class LexicalSteps:
    """Etapas da `ResearchRun` (research.py); o estado é o dela."""

    # -- léxica ------------------------------------------------------------
    @staticmethod
    def form_groups(core: list[str], layers: dict[str, list[str]], synonyms: list[str],
                    sisters: list[str] | None = None) -> list[tuple[str, list[str], int]]:
        return [("nucleo", core, FUNNEL_EXTRA), *((layer, forms, LAYER_EXTRA) for layer, forms in layers.items()),
                ("familia", sisters or [], LAYER_EXTRA), ("sinonimos", synonyms, LAYER_EXTRA)]

    def merge_concept_candidates(self, *groups: list[funnel.Entry]) -> list[funnel.Entry]:
        """A mesma identidade do trecho em busca individual, por conceito e na relação."""
        seen = set()
        entries = []
        for group in groups:
            for entry in group:
                key = self.row_key(entry)
                if key not in seen:
                    seen.add(key)
                    entries.append(entry)
        return entries

    def rate_concept_items(self, term: str, items: list[dict[str, Any]]) -> None:
        if not items:
            return
        sense = self.concept_rate_input(term) if term in (self.parts or ()) else self.focused(self.sense_ready())
        ratings = funnel.rate_and_tag(sense, explain_questions(term, items),
                                     [clusters.item_text(it) for it in items], aspects=False)
        if ratings is None or any(r.get("ratingStatus") == "indisponivel" for r in ratings):
            self.warnings.add(f"«{term}»: notas da IA indisponíveis em parte da base de entrada.")
        funnel.apply(items, ratings)

    def start_lexical(self) -> None:
        st = self.st
        if not self.pula("lexica"):
            self.job.step("lexica", "running", "Varrendo as obras…" if self.do_lex
                          else "Lendo os parágrafos com o termo para a base canônica (sem lista)…")
        # funil: a IA avalia os parágrafos do termo em cada obra (funnel.py): todos, se a obra tem até `aiPool`;
        # senão, os `aiPool` primeiros por BM25 e, mais fundo, os que definem o termo. Com muitas obras, o total também
        # tem teto (aiTotal): cada obra fica com a sua parte, e a pesquisa avisa quando isso deixa parágrafos de fora
        n_works = max(1, sum(1 for x in self.sources if x["indexId"] in self.selected))
        self.ai_pool_n = max(EXPLAIN_POOL, min(self.ai_pool_want, self.ai_total // n_works))
        self.fetch_n = min(BEYOND_MAX, max(self.pool_n, self.ai_pool_n))
        if self.corpus_only:
            self.fetch_n = self.pool_n
        self.capped = []  # obras em que o teto somado deixou parágrafos sem avaliação
        self.lex_srcs = [s for s in self.sources if self.read_lex and s["indexId"] in self.selected]
        # locução fora do Thesaurus: as expressões irmãs do corpus («Enciclopédia dos Credores») entram no funil, na
        # camada da Família, e no grafo
        self.sister_future = (self.pool.submit(sister_phrases, self.term, [s["indexId"] for s in self.lex_srcs])
                              if self.locution and self.read_coh and self.lex_srcs and not self.parts else None)
        if self.lex_srcs and not self.corpus_only and not self.parts and not st.get("lexicalQuery"):
            # frase sem ocorrência exata: os termos juntos no parágrafo, depois com variações, depois separados
            got = compound.choose(self.term, self.lex_query, self.compound, [s["indexId"] for s in self.lex_srcs],
                                  [s["indexId"] for s in self.sources], self.pool)
            if got["kind"] != "exact":
                self.lex_fallback = got
                self.lex_query = got["query"]
                self.pats = term_regexes(self.lex_query)
        self._corpus_expanded: dict[str, Any] | None = None
        if (self.corpus_only and self.lex_srcs and not self.parts and not st.get("lexicalQuery")
                and not st.get("lexicalStem") and not is_boolean(self.query) and rare.field_on(st)):
            self._corpus_expanded = self._resolve_corpus_field([s["indexId"] for s in self.lex_srcs])
            if self.corpus_expand_view == "unified":
                extra = self._corpus_expanded["all"]
                if extra:
                    self.lex_query = or_forms(self.lex_query, extra)
                    self.pats = term_regexes(self.lex_query)
                    self.thesaurus_forms = list(dict.fromkeys([*self.thesaurus_forms, *extra]))
        if self.corpus_only and self.lex_srcs and self.parts and not st.get("lexicalStem") and rare.field_on(st):
            self._corpus_expanded = self._resolve_corpus_concepts([s["indexId"] for s in self.lex_srcs])
        if (self.lex_srcs and not self.corpus_only and not self.parts and not self.compound and self.lex_fallback is None
                and not st.get("lexicalQuery") and not is_boolean(self.query)):
            self.forms_future = self.pool.submit(self.funnel_forms)
            # o termo raro nas obras: os sinônimos do corpus (uma camada própria) e a busca semântica dele
            self.rare_future = self.pool.submit(self.rare_layer, [s["indexId"] for s in self.lex_srcs])
            # só o termo (termScope «literal»): o núcleo (variantes, siglas) e nada da família, vizinhança ou sinônimos
            layers = list(LAYER_KINDS) if rare.field_on(st) else []
            if layers:
                ids = [s["indexId"] for s in self.lex_srcs]
                self.layer_future = self.pool.submit(lambda: {x: self.layer_forms(x, ids) for x in layers})
        self.lex_halves = 0  # metades de obra prontas: o Painel enche o pill da léxica
        self.lex_searched_ids = set()  # obras com a busca pronta ou falha (as notas da IA vêm depois, no pill da Compreensão)
        self.notes_n = 0  # obras com as notas da IA prontas: a primeira faixa do pill da Compreensão
        self.writing = False  # a redação da compreensão começou (dali o pill é estimado)
        # os Encontrados de cada obra, antes da nota: o Sentido pelo corpus escolhe entre eles os que definem o termo
        self.entrada_raw: list[dict[str, Any]] = []
        if not self.lex_srcs:
            self.handoffs.put(LEXICA, "", True)  # sem obras na léxica: o Sentido pelo corpus não espera
            self.handoffs.put(NOTAS, "", True)  # nem os conceitos de «cada um»
            self.handoffs.close(NOTAS)
            self.handoffs.close(LEXICA_CONCEITO)
        if self.parts and self.multi_mode == "each" and not self.corpus_only:
            # o Sentido pelo corpus de cada conceito, antes das buscas na fila: a nota do conceito em cada obra o espera
            self.part_sense = {p: self.pool.submit(self.concept_corpus_sense, p) for p in self.parts}
        self.lex_futures = [self.pool.submit(self.fetch_counted, s) for s in self.lex_srcs]
        if not self.corpus_only:
            for fut in self.lex_futures:
                fut.add_done_callback(self.notes_finished)


    def notes_finished(self, _fut: Future) -> None:
        """Obra com as notas da IA prontas (ou falha): a faixa das notas no pill da Compreensão anda."""
        with self.feed_lock:
            self.notes_n += 1
            if self.notes_n >= len(self.lex_srcs):  # todas terminaram (inclusive com erro): o Sentido não espera mais
                self.handoffs.put(LEXICA, "", True)
                self.handoffs.put(NOTAS, "", True)  # «cada um»: a base de entrada de cada conceito está pronta
                self.handoffs.close(NOTAS)
                self.handoffs.close(LEXICA_CONCEITO)  # a obra que falhou antes da busca não conta mais
            # a etapa só aceita andamento em curso: o que chega antes entra ao começar (lex_searched); o aviso que
            # chega atrasado, com a redação já estimada, não a desfaz
            if not self.parts and not self.writing:
                self.job.progress("canonica", NOTES_SHARE * self.notes_n / len(self.lex_srcs))


    def lex_searched(self, sid: str) -> None:
        """Busca pronta (ou falha) numa obra. Com todas, a etapa léxica termina; as notas da IA seguem e o tempo
        delas aparece na Compreensão profunda, que espera por elas. Contar a mesma obra de novo não muda nada."""
        with self.feed_lock:
            if sid in self.lex_searched_ids:
                return
            self.lex_searched_ids.add(sid)
            if len(self.lex_searched_ids) != len(self.lex_srcs):
                return
            self.handoffs.put(LEXICA, "", True)
            self.job.ended("lexica")
            self.job.step("lexica", "done", f"Busca concluída em {len(self.lex_srcs)} obras · notas da IA em andamento")
            if not self.parts:
                self.job.step("canonica", "running", "Avaliando os trechos (notas da IA)…")
                self.job.progress("canonica", NOTES_SHARE * self.notes_n / len(self.lex_srcs))


    def part_searched(self, part: str, sid: str) -> None:
        """Busca do conceito pronta (ou falha) numa obra. Com todas, o Sentido pelo corpus do conceito segue."""
        with self.feed_lock:
            done = self.part_searched_ids.setdefault(part, set())
            if sid in done:
                return
            done.add(sid)
            if len(done) == len(self.lex_srcs):
                self.handoffs.put(LEXICA_CONCEITO, part, True)


    def fetch_counted(self, src: dict[str, Any]) -> dict[str, Any]:
        """A busca numa obra; a que falha também conta como pronta, para o Sentido pelo corpus (o do termo e o de
        cada conceito) não esperar pela obra fora do ar."""
        try:
            return self.fetch(src)
        finally:
            if not self.corpus_only:
                if self.parts and self.multi_mode == "each":
                    for part in self.parts:
                        self.part_searched(part, src["indexId"])
                self.lex_searched(src["indexId"])


    def lex_tick(self, halves: int = 1) -> None:
        with self.feed_lock:
            self.lex_halves += halves
            self.job.progress("lexica", self.lex_halves / (2 * max(1, len(self.lex_srcs))))


    def term_counts(self, terms: list[str]) -> dict[str, int]:
        """Parágrafos de cada termo nas obras lidas (card «Termos da pesquisa»); vazio se a contagem falhar."""
        terms = [t for t in dict.fromkeys(terms) if t and not is_boolean(t)]
        if not terms or not self.lex_srcs or self.parts:
            return {}
        try:
            from .thesaurus import service

            counts = service.corpus_stats().scoped_counts([norm(t) for t in terms], [s["indexId"] for s in self.lex_srcs])
        except ms.SERVICE_ERRORS:
            log.warning("Contagem dos termos da pesquisa indisponível", exc_info=True)
            return {}
        return {t: int(counts[norm(t)]) for t in terms if norm(t) in counts}


    def funnel_forms(self) -> list[str]:
        """Variantes, siglas e expansões do termo que ocorrem nas obras lidas, as mais frequentes primeiro. A locução
        fora do Thesaurus («conscin lúcida») não tem formas registradas: as flexões saem do corpus (locution_forms)."""
        ids = [s["indexId"] for s in self.lex_srcs]
        off = rare.off_forms(self.st)
        have = {norm(f) for f in self.thesaurus_forms} | off  # as variantes já estão na busca léxica; desmarcadas ficam fora
        forms = [f for f in thesaurus_funnel_forms(self.term, ids) if norm(f) not in have]
        if (len(self.term.split()) > 1 and not self.compound and not is_boolean(self.query)
                and not any(is_inflection(self.term, f) for f in [*self.thesaurus_forms, *forms])):
            forms.extend(f for f in locution_forms(self.term, ids)
                         if norm(f) not in have and is_inflection(self.term, f))
        return forms


    def sisters_strong(self) -> list[str]:
        """As expressões irmãs que entram na pesquisa: o mesmo complemento com outro núcleo, com ao menos um quarto
        dos parágrafos da própria locução (e o mínimo de SISTER_MIN); sem as já marcadas na porteira."""
        if self.sister_future is None:
            return []
        try:
            got = self.sister_future.result()
        except Exception:  # sem as irmãs, a pesquisa segue com a locução
            log.exception("Expressões irmãs indisponíveis")
            return []
        floor = max(compound.SISTER_MIN, math.ceil(SISTER_SHARE * int((self.read_coh or {}).get("phrase") or 0)))
        picked = {norm(f) for f in self.thesaurus_forms}
        strong = [x["term"] for x in got if x["kind"] == "sister" and x["docs"] >= floor and norm(x["term"]) not in picked]
        return self.unit_filter(strong, "familia")  # a busca só leva expressões com a locução inteira


    def sisters_note(self) -> str:
        """Para a lente dos cards: as expressões irmãs que entraram na base são tipos da mesma ideia (sem isso, os
        cards só falam do termo pesquisado e deixam de lado os trechos delas)."""
        used = self.sisters_strong()
        if not used:
            return ""
        docs = {x["term"]: x["docs"] for x in (self.sister_future.result() if self.sister_future else [])}
        names = ", ".join(f"«{t}» ({docs.get(t, 0)} parágrafos)" for t in used)
        return ("\n\n" f"EXPRESSÕES IRMÃS NO CORPUS: {names}. São tipos da mesma ideia de «{self.term}», com outra "
                "abrangência ou outro suporte; os trechos delas estão na base e fazem parte do tema: trate-as junto "
                "com o termo, dizendo a diferença entre elas quando o corpus a disser.")


    def form_rows(self, src: dict[str, Any], layer: str, forms: list[str], take: int, seen: set[int]) -> list[dict[str, Any]]:
        """Os parágrafos de `forms` nesta obra que ainda não estão em `seen` (que cresce), sem os curtos demais (o
        mínimo dos Ajustes), marcados como vindos do Thesaurus. Ainda sem nota: quem chama dá a nota."""
        if not forms:
            return []
        q = " | ".join(f'"{f}"' if " " in f else f for f in forms)
        pats = form_pats(forms)
        try:  # as formas da camada contam como um termo só, por relevância (a busca booleana viria na ordem da obra)
            data = corpus_gate.conteudo.occurrences(forms[0], src["indexId"], take, "bm25", variants=forms[1:])
        except ms.SERVICE_ERRORS:  # sem as formas, o funil segue com os parágrafos do termo
            log.warning("Formas do Thesaurus em %s indisponíveis", src["indexId"], exc_info=True)
            return []
        q_pats = term_regexes(q)
        items: list[dict[str, Any]] = []
        for k, row in enumerate(data.get("results") or [], start=1):
            it = lexical_item(row, EXTRA_RANK + k, q_pats)
            if it["row"] in seen:
                continue
            seen.add(it["row"])
            it["via"] = "thesaurus"
            it["form"] = matched_form(it, pats)
            if layer != "nucleo":
                it["layer"] = layer
            items.append(it)
        return items


    def rare_layer(self, ids: list[str]) -> dict[str, Any]:
        """O termo nas obras lidas: {paragraphs, all, rare} e, estudando a ideia (rare.field_on), o campo semântico:
        os sinônimos de mesmo sentido (os da porteira ou os da IA, contados nas obras) e as linhas da busca semântica
        do termo, que o funil lê como os demais parágrafos."""
        forms = [self.term, *thesaurus_funnel_forms(self.term, ids)]
        got = rare.presence(forms, ids)
        out: dict[str, Any] = {"rare": False}
        if got is not None:
            n, whole = got
            out = {"paragraphs": n, "all": whole, "rare": n < rare.RARE_MIN}
        if rare.field_on(self.st):
            ctx = (self.plan or {}).get("intencao") or ""
            out["field"] = True
            out["synonyms"] = rare.field_synonyms(self.term, ctx, ids, forms, self.st, trace=self.tagged("sinonimos"),
                                                  cache=cache_mode(self.st))
            if self.sem_raw_future is not None:
                try:
                    self.sem_raw_future.result()
                except Exception:  # noqa: BLE001
                    pass
            out["semantic"] = rare.semantic(self.term, ctx, ids)
        return out


    def rare_info(self) -> dict[str, Any]:
        fut = self.rare_future
        if fut is None:
            return {"rare": False}
        try:
            return fut.result()
        except Exception:  # sem a contagem, o funil segue como antes
            log.exception("Termo raro: contagem indisponível")
            return {"rare": False}


    def unit_filter(self, forms: list[str], layer: str = "") -> list[str]:
        """A locução não busca pedaços de si: sem as palavras soltas dela, e a Família só com expressões que a trazem
        inteira (compound.contains_unit). Outro termo passa como veio."""
        if not self.locution:
            return forms
        if layer == "familia":
            return [f for f in forms if compound.contains_unit(self.term, f)]
        return compound.unit_only(self.term, forms)

    def layer_forms(self, layer: str, ids: list[str], picked: set[str] = frozenset()) -> list[str]:
        """As formas de uma camada do funil. A Família, quando a porteira a mostrou (`familyForms`, 1.4.149), é a dela:
        a Família da tela de resumo e das órbitas, as `FAMILY_MAX` mais frequentes fora do núcleo (`picked`, as
        marcadas, que a busca já soma por OU; os verbetes da mesma raiz, como «Anticosmoética», entram, embora não sejam
        formas do termo no Thesaurus); senão, a do Thesaurus."""
        shown = self.st.get("familyForms")
        limit = max(1, int(self.st.get("familyMax") or FAMILY_MAX))
        if layer == "familia" and shown is not None:
            out: list[str] = []
            seen = {norm(self.term), *picked}
            for f in (str(x).strip() for x in shown):
                if f and norm(f) not in seen:
                    seen.add(norm(f))
                    out.append(f)
            return self.unit_filter(out, layer)[:limit]
        n_forms = limit if layer == "familia" else LAYER_FORMS
        return self.unit_filter([f for f in thesaurus_funnel_forms(self.term, ids, LAYER_KINDS[layer], n_forms)
                                 if norm(f) not in picked], layer)

    def collect_source_extras(
        self,
        src: dict[str, Any],
        term: str,
        groups: list[tuple[str, list[str], int]],
        seen_rows: set[int],
        *,
        sem_rows: list[dict[str, Any]] | None = None,
        pats: Any = None,
    ) -> list[dict[str, Any]]:
        """Coleta unificada de parágrafos extras de uma obra (formas do Thesaurus, camadas, sinônimos e semântica do
        conceito), com marcação de sinonímia, `own_term` (1.5.006) e enriquecimento de continuidade (`clusters`).
        Compartilhada entre o conceito único (`form_items`) e cada parte do multiconceito (`run_multi.form_entrada`)."""
        off = rare.off_forms(self.st)
        seen = set(seen_rows)
        items = [it for layer, forms, take in groups
                 for it in self.form_rows(src, layer, [f for f in forms if norm(f) not in off], take, seen)]
        for it in items:
            if it.get("layer") == "sinonimos":
                it["via"] = "sinonimo"
        own_term(items, term)  # 1.5.006
        if sem_rows:
            texts = {rare.text_key(it["text"]) for it in items}
            use_pats = pats if pats is not None else self.pats
            for k, row in enumerate(sem_rows, start=1):
                if rare.row_index(row) != src["indexId"]:
                    continue
                it = lexical_item(row, EXTRA_RANK + 500 + k, use_pats)
                key = rare.text_key(it["text"])
                if (it["row"] and it["row"] in seen) or key in texts:
                    continue
                seen.add(it["row"])
                texts.add(key)
                it.update(via="semantic", form=term)
                items.append(it)
        if items:
            clusters.enrich_items(src["indexId"], items, st=self.st)
        return items

    def _resolve_corpus_field(self, ids: list[str]) -> dict[str, Any]:
        """Formas aprovadas pela porteira (núcleo, variantes da raiz/Família e sinônimos) para a Busca Corpus,
        sem acionar chamadas LLM durante a execução."""
        off = rare.off_forms(self.st)
        picked_core = {norm(self.term), *(norm(f) for f in self.thesaurus_forms)}
        core = self.unit_filter([f for f in self.funnel_forms() if norm(f) not in picked_core and norm(f) not in off])
        layers: dict[str, list[str]] = {}
        for layer in LAYER_KINDS:
            fs = [f for f in self.layer_forms(layer, ids, picked_core) if norm(f) not in off]
            if fs:
                layers[layer] = fs
        syn_objs: list[dict[str, Any]] = []
        raw_syn = self.st.get("fieldForms")
        if raw_syn:
            clean_syn = self.unit_filter([f.strip() for f in raw_syn
                                          if f and f.strip() and norm(f) not in off and norm(f) not in picked_core])
            got = rare.counts(clean_syn, ids) if clean_syn else {}
            for f in clean_syn:
                if not got or got.get(f):
                    syn_objs.append({"form": f, "docs": int(got.get(f) or 0), "reason": "marcado na porteira"})
        seen = set(picked_core)
        ordered: list[str] = []
        for f in [*core, *(layers.get("familia") or []), *(layers.get("vizinhanca") or []), *(x["form"] for x in syn_objs)]:
            k = norm(f)
            if f and k not in seen and k not in off:
                seen.add(k)
                ordered.append(f)
        return {"core": core, "layers": layers, "synonyms": syn_objs, "all": ordered}

    def concept_given(self, part: str) -> dict[str, Any]:
        """O conceito como a porteira o confirmou ({termo, acepcao, apoio, familia, fora}); vazio se ela não o ajustou."""
        return next((c for c in self.st.get("concepts") or []
                     if isinstance(c, dict) and norm(c.get("termo") or "") == norm(part)), {})

    def _concept_field(self, part: str, ids: list[str]) -> dict[str, Any]:
        """O campo de um conceito na Busca Corpus, sem LLM: o que a porteira confirmou ou, sem ajuste, as formas do
        Thesaurus. `query` é o conceito com as flexões; `all`, as demais formas, sem as deixadas de fora."""
        given = self.concept_given(part)
        off = rare.off_forms(self.st) | {norm(f) for f in given.get("fora") or [] if f}
        query, flexions = self.term_query(part, part, {**self.st, "fieldOff": sorted(off)}, ids)
        core = thesaurus_funnel_forms(part, ids)
        locution = False
        if " " in part:
            locution = bool(compound.reading(part, ids).get("locution"))
            if not any(is_inflection(part, f) for f in core):
                core = [*core, *(f for f in locution_forms(part, ids) if is_inflection(part, f))]
        seen = {norm(part), *(norm(f) for f in flexions)} | off

        def fresh(forms: list[str], limit: int | None = None) -> list[str]:
            out: list[str] = []
            for f in forms:
                if f and norm(f) not in seen and (limit is None or len(out) < limit):
                    seen.add(norm(f))
                    out.append(f)
            return out

        whole = compound.unit_only if locution else (lambda _term, forms: forms)
        core = fresh(whole(part, core))
        limit = max(1, int(self.st.get("familyMax") or FAMILY_MAX))
        family = given.get("familia")
        if family is None:
            family = thesaurus_funnel_forms(part, ids, LAYER_KINDS["familia"], limit)
        if locution:
            family = [f for f in family if compound.contains_unit(part, f)]
        layers = {"familia": fresh(family, limit),
                  "vizinhanca": fresh(whole(part, thesaurus_funnel_forms(part, ids, LAYER_KINDS["vizinhanca"], LAYER_FORMS)))}
        if not given and any(layers.values()):  # sem ajuste na porteira, o corte por frequência que a tela aplicaria
            freq = rare.counts([part, *layers["familia"], *layers["vizinhanca"]], ids)
            layers = {k: [f for f in fs if part not in freq or not triagem.noisy(freq.get(f), freq[part])]
                      for k, fs in layers.items()}
        support = fresh(whole(part, [str(f).strip() for f in given.get("apoio") or []]))
        docs = rare.counts(support, ids) if support else {}
        synonyms = [{"form": f, "docs": int(docs.get(f) or 0), "reason": "marcado na porteira"}
                    for f in support if not docs or docs.get(f)]
        return {"query": query, "flexions": flexions, "core": core, "layers": {k: v for k, v in layers.items() if v},
                "synonyms": synonyms, "all": [*core, *layers["familia"], *layers["vizinhanca"], *(x["form"] for x in synonyms)]}

    def _join_concepts(self, queries: dict[str, str]) -> str:
        """A consulta dos conceitos juntos: qualquer um («cada um») ou todos no parágrafo (a relação, por pergunta)."""
        def piece(q: str) -> str:
            return f"({q})" if is_boolean(q) else (f'"{q}"' if " " in q else q)

        if self.multi_mode == "each":
            return " | ".join(piece(q) for q in queries.values())
        if interpret.scoped_only(self.plan or {}):
            return " | ".join("(" + " & ".join(piece(queries.get(p) or p) for p in group) + ")"
                              for group in interpret.question_groups(self.plan or {}))
        return " & ".join(piece(q) for q in queries.values())

    def _resolve_corpus_concepts(self, ids: list[str]) -> dict[str, Any]:
        """Busca Corpus com vários conceitos: monta a consulta com o campo de cada um (Unificados) ou deixa nela só os
        conceitos e as flexões (Separados). Devolve as formas somadas, no formato de `_resolve_corpus_field`."""
        fields = {p: self._concept_field(p, ids) for p in self.parts}
        full = {p: or_forms(f["query"], f["all"]) for p, f in fields.items()}
        unified = self.corpus_expand_view == "unified"
        queries = full if unified else {p: f["query"] for p, f in fields.items()}
        if self.multi_mode == "each":
            self.part_query = queries
        self.lex_query = self._join_concepts(queries)
        self.pats = term_regexes(self.lex_query)

        def union(lists: Any) -> list[str]:
            return list({norm(f): f for fs in lists for f in fs}.values())

        merged = {
            "core": union(f["core"] for f in fields.values()),
            "layers": {k: got for k in LAYER_KINDS if (got := union(f["layers"].get(k) or [] for f in fields.values()))},
            "synonyms": list({norm(x["form"]): x for f in fields.values() for x in f["synonyms"]}.values()),
            "all": union(f["all"] for f in fields.values()), "parts": fields, "query": self._join_concepts(full),
        }
        self.thesaurus_forms = union([*(f["flexions"] for f in fields.values()), *([merged["all"]] if unified else [])])
        return merged

    def _concept_extra_items(self, src: dict[str, Any], seen_rows: set[int]) -> list[dict[str, Any]]:
        """Separados, com vários conceitos: os trechos que só as outras formas trazem. Em «cada um», por conceito; na
        relação, os parágrafos que reúnem os conceitos por alguma dessas formas."""
        exp = self._corpus_expanded or {}
        items: list[dict[str, Any]] = []
        if self.multi_mode == "each":
            seen = set(seen_rows)
            for part, f in exp["parts"].items():
                groups = self.form_groups(f["core"], f["layers"], [x["form"] for x in f["synonyms"]])
                got = self.collect_source_extras(src, part, groups, seen, pats=self.pats)
                seen.update(it["row"] for it in got)
                items += [{**it, "part": part} for it in got]
        else:
            try:
                data = corpus_gate.conteudo.boolean_search(exp["query"], src["indexId"], self.fetch_n)
            except ms.SERVICE_ERRORS:
                log.warning("Léxica expandida da relação em %s indisponível", src["indexId"], exc_info=True)
                self.warnings.add(f"Léxica expandida: {pretty_label(src['label'])} indisponível agora.")
                return []
            pats, q_pats = form_pats(exp["all"]), term_regexes(exp["query"])
            for k, row in enumerate(data.get("results") or [], start=1):
                it = lexical_item(row, EXTRA_RANK + k, q_pats)
                if it["row"] not in seen_rows:
                    items.append({**it, "via": "thesaurus", "form": matched_form(it, pats)})
            clusters.enrich_items(src["indexId"], items, st=self.st)
        # o que a lista principal já busca não se repete, mesmo além dos primeiros que ela mostra
        items = [it for it in items if not query_matches(it.get("text") or "", self.lex_query)]
        if self.explain:
            for part in dict.fromkeys(it.get("part") or self.term for it in items):
                self.rate_concept_items(part, [it for it in items if (it.get("part") or self.term) == part])
        return items

    def add_corpus_extras(self, src: dict[str, Any], seen_rows: set[int]) -> None:
        """Busca Corpus em Separados: guarda os trechos das outras formas para a aba Léxica expandida."""
        if self.corpus_expand_view != "separated" or not self._corpus_expanded:
            return
        extra = self.corpus_extra_items(src, seen_rows)
        if extra:
            label = pretty_label(src["label"])
            with self.feed_lock:
                self.entrada += [{"source": label, "indexId": src["indexId"], "item": dict(it)} for it in extra]
                self.forms_extra += len(extra)

    def corpus_extra_items(self, src: dict[str, Any], seen_rows: set[int]) -> list[dict[str, Any]]:
        """Busca Corpus em modo separado: coleta trechos de variantes da raiz e sinônimos para a aba Léxica expandida."""
        exp = getattr(self, "_corpus_expanded", None)
        if not exp or not exp["all"]:
            return []
        if self.parts:
            return self._concept_extra_items(src, seen_rows)
        syn = [x["form"] for x in exp["synonyms"]]
        groups = self.form_groups(exp["core"], exp["layers"], syn)
        items = self.collect_source_extras(src, self.term, groups, seen_rows, pats=self.pats)
        if self.explain and items:
            self.rate_concept_items(self.term, items)
        return items

    def plano_do_termo(self) -> PlanoEntrada:
        """O plano da base de entrada do termo sozinho: as formas e os sinônimos que a pesquisa já calculou."""
        core = self.forms_future.result() if self.forms_future else []
        expanded = {}
        layers = self.layer_future
        if layers is not None:
            try:
                expanded = dict(layers.result())
            except Exception:  # sem as camadas, segue o núcleo
                log.exception("Camadas do léxico indisponíveis")
        info = self.rare_info()
        return PlanoEntrada(self.unit_filter(core), expanded,
                            self.unit_filter([x["form"] for x in info.get("synonyms") or []]),
                            self.sisters_strong() if rare.field_on(self.st) else [],
                            info.get("semantic") or [])

    def extras_da_obra(self, src: dict[str, Any], term: str, plano: PlanoEntrada, seen_rows: set[int],
                       pats: Any) -> list[dict[str, Any]]:
        """Os parágrafos que o plano traz nesta obra além dos do termo (`seen_rows`), já com nota e aspecto: os das
        formas, marcados pela camada, e os da busca semântica do termo raro. O mesmo para o termo e para cada
        conceito."""
        groups = self.form_groups(plano.nucleo, plano.camadas, plano.sinonimos, plano.irmas)
        items = self.collect_source_extras(src, term, groups, seen_rows, sem_rows=plano.semantica, pats=pats)
        self.rate_concept_items(term, items)
        return items

    def form_items(self, src: dict[str, Any], seen_rows: set[int]) -> list[dict[str, Any]]:
        """Os parágrafos que o termo sozinho lê nesta obra além dos dele (`extras_da_obra` com o plano do termo)."""
        return self.extras_da_obra(src, self.term, self.plano_do_termo(), seen_rows, self.pats)


    def run_query(self, src: dict[str, Any], q: str, label: str, take: int,
                  searched: Callable[[], None] | None = None,
                  ) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
        """Busca `q` numa obra: (dados, os `take` trechos exibidos, a reserva do "Mostrar mais", todos os candidatos
        avaliados). A Decisions API dá nota e aspecto a todos os candidatos (funil); se o critério for "explicativos",
        a lista exibida escolhe pela nota entre todos eles; senão, fica a ordem da busca."""
        # além dos `fetch_n` primeiros por BM25, a busca olha mais fundo: dali só seguem os parágrafos com sinal
        # forte de definição (o termo no título ou em destaque, ou a seção Definologia)
        # a obra com até `fetch_n` parágrafos do termo vem inteira, e a IA avalia todos
        wide = self.fetch_n if self.corpus_only else min(BEYOND_MAX, self.fetch_n * 2)
        order = "bm25" if self.explain else self.ordering
        if forms := term_and_inflections(q):  # o termo e as suas flexões, pontuados como um termo só
            data = corpus_gate.conteudo.occurrences(forms[0], src["indexId"], wide, order, variants=forms[1:])
        elif is_boolean(q):  # & | ! "frase" curinga* → motor booleano do MainServer, na ordem da obra
            data = corpus_gate.conteudo.boolean_search(q, src["indexId"], wide)
        else:
            data = corpus_gate.conteudo.occurrences(q, src["indexId"], wide, order)
        total = int(data.get("totalFound") or 0)
        whole = total <= self.fetch_n
        if not self.corpus_only and total > self.ai_pool_n and self.ai_pool_n < self.ai_pool_want:
            with self.feed_lock:
                self.capped.append(pretty_label(src["label"]))
        if searched:  # a busca do termo ou do conceito: os parágrafos vão ao Sentido pelo corpus antes da nota
            rows = [{**row, "sourceId": src["indexId"]} for row in data.get("results") or []]
            with self.feed_lock:
                (self.part_raw.setdefault(label, []) if label in (self.parts or ()) else self.entrada_raw).extend(rows)
            searched()
        q_pats = term_regexes(q)
        items = [lexical_item(row, rank, q_pats) for rank, row in enumerate(data.get("results") or [], start=1)]
        for it in items:
            it["form"] = label  # o termo (ou o conceito) pesquisado: o núcleo do léxico
        if self.corpus_only:
            clusters.enrich_items(src["indexId"], items, st=self.st)
            if self.explain:
                items = self.rate_source_candidates(items, label, label, take)
                items.sort(key=lambda it: (-(it.get("relevance") or 0), it["rank"]))
                for rank, it in enumerate(items, start=1):
                    it["rank"] = rank
            return data, items[:take], items[take:take * 3], []
        if not whole:
            deep = [it for it in items[self.fetch_n:] if defines(it, q_pats)][:BEYOND_TAKE]
            for it in deep:
                it["beyondTop"] = True
            items = items[:self.fetch_n] + deep
        # Capítulo/verbete-âncora (ex.: DAC · Inacabamentologia): traz parágrafos faltantes do mesmo capítulo para a Base Canônica
        anchor_raw = clusters.expand_anchor_chapters(
            src["indexId"], items, [label], st=self.st, max_chapters=2, max_extra=12, require_title_match=True,
        )
        anchor_items: list[dict[str, Any]] = []
        for k, arow in enumerate(anchor_raw, start=1):
            ait = lexical_item(arow, EXTRA_RANK + 700 + k, q_pats)
            ait.update(form=label, via="capitulo_ancora", beyondTop=True, anchorChapter=True)
            anchor_items.append(ait)
        all_items = [*items, *anchor_items]
        clusters.enrich_items(src["indexId"], all_items, st=self.st)
        # a base da Compreensão pelo objetivo da consulta (orquestrador); com vários conceitos, cada conceito com a
        # pergunta que teria sozinho (o termo e o sentido dele)
        rate = bool(all_items) and not (self.parts and self.multi_mode == "relation")
        rate_base = ((self.concept_rate_input(label) if label in (self.parts or ()) else self.focused(self.sense_ready()))
                     if rate else "")
        # 1.4.196: na relação, a base de entrada é a da relação (relation_job): a lista da aba fica na ordem da busca,
        # sem pagar a Decisions por notas que ninguém lê
        if rate:
            all_items = self.rate_source_candidates(all_items, rate_base, label, take)
        # A aba «Busca léxica» mantém apenas os trechos literais; os parágrafos do capítulo-âncora seguem na Base Canônica (4º retorno)
        shown = [it for it in all_items if not it.get("anchorChapter")]
        if self.explain and rate:
            # nota da IA primeiro; empate (ou recusa) resolvido pela posição no BM25
            shown = sorted(shown, key=lambda it: (-(it.get("relevance") or 0), it["rank"]))
            for rank, it in enumerate(shown, start=1):
                it["rank"] = rank
        return data, shown[:take], shown[take:take * 3], all_items


    @ms.decision_stage("busca.relevancia", budget=12)
    def rate_source_candidates(self, items: list[dict[str, Any]], sense: str, term: str, take: int) -> list[dict[str, Any]]:
        """Avalia a primeira faixa BM25 e os destaques. Amplia só quando a obra ficou pouco coberta."""
        if not items:
            return []
        goal = max(max(take, self.n) * 3, math.ceil(int(self.st.get("aiCanon", DEFAULTS["aiCanon"])) / max(1, len(self.lex_srcs))))
        size = max(40, min(120, goal * 2))
        cut = max(float(self.st.get("aiCanonCut", DEFAULTS["aiCanonCut"])), funnel.MENTION_FLOOR) / 10
        known_rows = set()
        unique = []
        for item in items:
            if item["row"] not in known_rows:
                known_rows.add(item["row"])
                unique.append(item)
        first = unique[:size]
        protected = [it for it in unique[size:] if it.get("beyondTop") or funnel.is_formula(it.get("text") or "", term)][:BEYOND_TAKE]
        protected_rows = {it["row"] for it in protected}
        rest = [it for it in unique[size:] if it["row"] not in protected_rows]
        selected: list[dict[str, Any]] = []
        eligible = 0
        for group in (first + protected, *(rest[i:i + size] for i in range(0, len(rest), size))):
            ratings = funnel.rate_and_tag(sense, EXPLAIN_Q.format(term=term), [clusters.item_text(it) for it in group],
                                          aspects=False)
            funnel.apply(group, ratings)
            selected.extend(group)
            eligible += sum((it.get("relevance") or 0) >= cut for it in group)
            if not ratings or any(r.get("ratingStatus") == "indisponivel" for r in ratings):
                self.warnings.add(f"«{term}»: notas indisponíveis em parte da busca léxica.")
            if eligible >= goal or not ratings or all(r.get("ratingStatus") == "indisponivel" for r in ratings):
                break
        return sorted(selected, key=lambda it: it["rank"])


    def fetch(self, src: dict[str, Any]) -> dict[str, Any]:
        if self.parts and self.multi_mode == "each":
            # cada conceito tem a sua parcela dos N trechos: o mais frequente não engole o outro
            per = -(-self.n // len(self.parts))
            picked: list[dict[str, Any]] = []
            reserve: list[dict[str, Any]] = []
            seen: set[int] = set()
            part_totals: dict[str, int] = {}
            for part in self.parts:
                q = self.part_query.get(part) or lexical_query(part, part, self.st)[0]
                data, part_items, part_reserve, rated = self.run_query(
                    src, q, part, per, None if self.corpus_only else lambda part=part: self.part_searched(part, src["indexId"]))
                part_totals[part] = int(data.get("totalFound") or 0)
                label = pretty_label(src["label"])
                with self.feed_lock:  # a base de entrada do conceito (part_job): sem nova busca nem nova nota
                    self.part_rated.setdefault(part, []).extend(
                        {"source": label, "indexId": src["indexId"], "item": dict(it)} for it in rated)
                for it in part_items + part_reserve:
                    it["part"] = part  # a que conceito o trecho pertence (a interface filtra por ele)
                for it in part_items:
                    if it["row"] not in seen:
                        seen.add(it["row"])
                        picked.append(it)
                reserve += part_reserve
            reserve = [it for it in reserve if it["row"] not in seen]
            # as posições valiam dentro de cada conceito: intercala-as e renumera (rank único por obra)
            picked.sort(key=lambda it: it["rank"])
            reserve.sort(key=lambda it: it["rank"])
            for k, it in enumerate(picked + reserve, start=1):
                it["rank"] = k
            total_data = corpus_gate.conteudo.boolean_search(self.lex_query, src["indexId"], 1)  # só o total da união
            if self.corpus_only:
                self.add_corpus_extras(src, {it["row"] for it in picked + reserve})
            else:
                self.lex_searched(src["indexId"])
            self.lex_tick(2)
            return {"src": src, "data": total_data, "items": picked, "reserve": reserve, "partTotals": part_totals}
        searched = None if self.corpus_only else lambda: self.lex_searched(src["indexId"])
        data, items, reserve, rated = self.run_query(src, self.lex_query, self.term, self.n, searched)
        if self.corpus_only:
            self.add_corpus_extras(src, {it["row"] for it in items + reserve})
            self.lex_tick(2)
            return {"src": src, "data": data, "items": items, "reserve": reserve}
        self.lex_tick()
        if self.parts:  # a relação: a base de entrada é a dela (relation_job), não a desta lista
            self.lex_tick()
            return {"src": src, "data": data, "items": items, "reserve": reserve}
        extra = self.form_items(src, {it["row"] for it in rated})
        self.lex_tick()
        label = pretty_label(src["label"])
        with self.feed_lock:  # candidatos do funil: o dossiê e as seções escolhem entre eles (cópia isolada da lista léxica)
            self.entrada += [{"source": label, "indexId": src["indexId"], "item": dict(it)} for it in rated + extra]
            self.forms_extra += len(extra)
        return {"src": src, "data": data, "items": items, "reserve": reserve}


    def collect_lexical(self) -> None:
        job, st = self.job, self.st
        failed: list[str] = []
        zero: list[dict[str, str]] = []  # obras selecionadas sem ocorrência (entram no Panorama com 0)
        for done_count, (fut, fsrc) in enumerate(zip(self.lex_futures, self.lex_srcs), start=1):
            try:
                res = fut.result()
            except Cancelled:
                raise
            except Exception as exc:  # uma obra fora do ar não derruba a pesquisa
                log.exception("Busca léxica em %s falhou", fsrc["indexId"])
                failed.append(pretty_label(fsrc["label"]))
                if len(failed) == len(self.lex_futures):
                    raise RuntimeError(f"Busca léxica indisponível em todas as obras: {str(exc)[:200]}") from exc
                continue
            src, data = res["src"], res["data"]
            if len(self.lex_searched_ids) == len(self.lex_srcs) and not self.parts:  # a léxica já terminou: o andamento é das notas
                job.detail("canonica", f"Avaliando os trechos (notas da IA): {done_count}/{len(self.lex_futures)} obras")
            else:
                job.detail("lexica", f"{done_count}/{len(self.lex_futures)} obras · {src['label']}")
            total = int(data.get("totalFound") or 0)
            if total <= 0:
                zero.append({"indexId": src["indexId"], "label": pretty_label(src["label"])})
                continue
            items = res["items"]
            if st.get("displayOrder", "source") == "source":
                items.sort(key=lambda it: it["row"])
            self.lex_sources.append({
                "indexId": src["indexId"],
                "code": src["id"],
                "label": pretty_label(src["label"]),
                "total": total,
                "shown": len(items),
                "items": items,
                "more": res.get("reserve") or [],
                **({"partTotals": res["partTotals"]} if res.get("partTotals") else {}),
            })
        if self.capped:
            n_sel = len(self.lex_srcs)
            cap = f"{self.ai_total:,}".replace(",", ".")
            out = sorted(set(self.capped))
            self.warnings.add(f"Leitura da IA: com {n_sel} obras, cada uma teve no máximo {self.ai_pool_n} parágrafos "
                              f"avaliados (teto de {cap} somadas as obras), em vez de {self.ai_pool_want}; ficaram "
                              f"parágrafos de fora em {len(out)}: {', '.join(out)}.")
        if failed:
            self.warnings.add("Busca léxica: " + ", ".join(failed) + " indisponível(is) agora — a pesquisa seguiu sem "
                              + ("essa obra." if len(failed) == 1 else "essas obras."))
        lex = self.lex_sources
        lex.sort(key=lambda s: (-s["total"], s["label"]))
        total_found = sum(s["total"] for s in lex)
        corpus_exp = getattr(self, "_corpus_expanded", None)
        funnel_forms = corpus_exp["core"] if corpus_exp else (self.forms_future.result() if self.forms_future else [])
        if corpus_exp:
            layer_forms = {k: list(v) for k, v in corpus_exp["layers"].items() if v}
        else:
            try:  # as camadas do léxico que o funil leu (card «Termos da pesquisa»)
                layer_forms = {k: v for k, v in self.layer_future.result().items() if v} if self.layer_future is not None else {}
            except Exception:
                log.exception("Camadas do léxico indisponíveis")
                layer_forms = {}
        sisters = self.sisters_strong()
        if sisters:  # as expressões irmãs que o funil leu, na camada da Família (Termos da pesquisa, Família Léxica)
            have = {norm(f) for f in layer_forms.get("familia") or []}
            layer_forms["familia"] = [*(layer_forms.get("familia") or []), *(f for f in sisters if norm(f) not in have)]
        # 1.4.159: o resultado registra as formas que a busca leu: sem as tiradas na porteira (a busca já as deixava
        # de fora em `form_items`; o card «Termos da pesquisa» as mostrava como lidas)
        off = rare.off_forms(self.st)
        if off:
            funnel_forms = [f for f in funnel_forms if norm(f) not in off]
            layer_forms = {k: kept for k, v in layer_forms.items() if (kept := [f for f in v if norm(f) not in off])}
        term_counts = {} if (self.corpus_only and not corpus_exp) else self.term_counts([self.term, *self.thesaurus_forms, *funnel_forms,
                                        *(f for v in layer_forms.values() for f in v)])
        # o termo raro e os parágrafos que a base leu por outras formas (Thesaurus, sinônimos, semântica)
        info = {k: v for k, v in self.rare_info().items() if k != "semantic"}
        if corpus_exp and corpus_exp["synonyms"]:
            info["field"] = True
            info["synonyms"] = corpus_exp["synonyms"]
        if info.get("rare") or info.get("field"):
            info["semanticRead"] = sum(1 for e in self.entrada if e["item"].get("via") == "semantic")
        # o campo semântico nas obras (Panorama): os parágrafos das formas além do termo, por obra (somadas as formas)
        field_forms = [f for f in dict.fromkeys([*funnel_forms, *(f for v in layer_forms.values() for f in v),
                                                 *(x["form"] for x in info.get("synonyms") or [])])
                       if norm(f) != norm(self.term) and norm(f) not in rare.off_forms(self.st)]
        field_by: dict[str, int] = {}
        # o mesmo por camada (Panoramas da Visão geral): a família e os sinônimos (vizinhança do Thesaurus e IA), sem as flexões
        syn_set = {norm(f) for f in [*(layer_forms.get("vizinhanca") or []), *(x["form"] for x in info.get("synonyms") or [])]}
        layers_of = {"familia": [f for f in field_forms if norm(f) not in syn_set and not is_inflection(self.term, f)],
                     "sinonimos": [f for f in field_forms if norm(f) in syn_set]}
        by_layer: dict[str, dict[str, int]] = {}
        if field_forms and self.lex_srcs:
            ids = [s["indexId"] for s in self.lex_srcs]

            def per_source(i: str) -> tuple[int, dict[str, int]]:
                got = rare.counts(field_forms, [i])
                return sum(got.values()), {k: sum(got.get(f, 0) for f in fs) for k, fs in layers_of.items()}

            with ms.ContextPool(max_workers=6) as ex:
                for i, (n, parts) in zip(ids, ex.map(per_source, ids)):
                    if n:
                        field_by[i] = n
                    for k, v in parts.items():
                        if v:
                            by_layer.setdefault(k, {})[i] = v
        # as flexões entre as formas lidas (plural, gênero, grau): a primeira órbita do card «Termos da pesquisa»
        infl = [f for f in dict.fromkeys([*self.thesaurus_forms, *funnel_forms, *(f for v in layer_forms.values() for f in v)])
                if is_inflection(self.term, f)]
        root_display = ""
        if not self.parts:
            try:
                from . import family as fam_mod
                fam_info = fam_mod.build(self.term)
                if fam_info.get("found") and fam_info.get("rootDisplay"):
                    root_display = str(fam_info["rootDisplay"])
            except Exception:
                log.exception("Família léxica de %r indisponível", self.term)
                pass
        others = [e for e in self.entrada if e["item"].get("via") in ("thesaurus", "sinonimo", "semantic")]
        self.r["lexical"] = {"totalFound": total_found, "sources": lex, "perSource": self.n, "ordering": self.ordering,
                             **({"rare": info} if info.get("rare") else {}),
                             "field": {"scope": "campo" if rare.field_on(self.st) else "literal",
                                       **({"synonyms": info["synonyms"]} if info.get("synonyms") else {}),
                                       **({"semanticRead": info["semanticRead"]} if info.get("semanticRead") else {}),
                                       **({"inflections": infl} if infl else {}),
                                       **({"rootDisplay": root_display} if root_display else {}),
                                       **({"forms": field_forms, "bySource": field_by} if field_by else {}),
                                       **({"byLayer": by_layer} if by_layer else {})},
                             **({"alsoRead": by_source(others, self.n)} if others and (corpus_exp or not self.parts) else {}),
                             "query": self.lex_query, "thesaurusForms": self.thesaurus_forms, "skipped": not self.do_lex,
                             "zeroSources": sorted(zero, key=lambda z: z["label"]),
                             **({"funnelForms": funnel_forms, "funnelExtra": self.forms_extra} if funnel_forms else {}),
                             **({"layerForms": layer_forms} if layer_forms else {}),
                             **({"termCounts": term_counts} if term_counts else {}),
                             **({"fallback": {k: self.lex_fallback[k] for k in ("kind", "note", "pieces", "corpusTotal")}}
                                if self.lex_fallback else {})}
        self.r["stats"] = [{"label": s["label"], "code": s["code"], "total": s["total"], "shown": s["shown"]} for s in lex]
        if not self.do_lex:
            # só semântica: a lista léxica não aparece (nem no Word); fica a contagem literal, para o Panorama
            lexical = self.r["lexical"]
            lexical["literal"] = {"totalFound": total_found, "zeroSources": lexical["zeroSources"],
                                  "sources": [{"indexId": s["indexId"], "label": s["label"], "total": s["total"]} for s in lex]}
            lexical.update(totalFound=0, sources=[], zeroSources=[])
            self.r["stats"] = []
            if self.read_lex:
                job.step("lexica", "done", f"{total_found} parágrafos com o termo lidos pela base canônica · sem lista "
                         "(busca semântica)" + (f" · +{self.forms_extra} de formas do tesauro" if self.forms_extra else ""))
        if self.do_lex:
            kind = (self.lex_fallback or {}).get("kind")
            job.step("lexica", "done", f"{total_found} parágrafos em {len(lex)} obras"
                     + (f" · +{len(self.thesaurus_forms)} formas do tesauro" if self.thesaurus_forms else "")
                     + (f" · +{self.forms_extra} parágrafos de formas do tesauro no funil" if self.forms_extra else "")
                     + {"together": " · termos juntos (a frase exata não ocorre)",
                        "together_prefix": " · termos juntos, com variações (a frase exata não ocorre)",
                        "apart": " · os termos não aparecem juntos"}.get(kind or "", ""))
        job.check()

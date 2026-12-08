"""As etapas em paralelo à compreensão: busca semântica, grafo, Thesaurus, vitrines e termos associados."""
from __future__ import annotations

import time
from concurrent.futures import Future
from typing import Any

import numpy as np

from . import bases, blocos_run, cards as cards_mod, durations, semantic_query as sq
from . import corpus_gate, mainserver as ms
from .associations import associated_terms
from .config import DEFAULTS, role_model
from .prompts_cards import MODULES
from .rerank import sense_input
from .run_common import (_Skipped, EARLY_GRAPHS, GRAPH_MARKS, GRAPH_TYPICAL_MS, PENSATAS_POOL, REL_TERMS, REL_WAIT,
                         SEM_POOL_MAX, SEMANTIC_TYPICAL_MS, SHOWCASE_TYPICAL_MS, log)
from .showcase import score_candidates, selected_thoughts, semantic_entries, suggested_entries
from .encyclopedia import EC, EC_AUTHORS, EC_WV, ec_index, mode_index
from .steps import Cancelled, _cache_mode, _semantic_items, _with_rag
from .textutil import norm, plain
from .handoff import MOSTRADOS, SEMANTICA

SHOWN_WAIT = 20  # s: o máximo que os Termos Associados esperam a lista da Neologia (derivados, locuções, formas)
_GRAPH_POOL = ms.ContextPool(max_workers=4, thread_name_prefix="dr-graph")


class SideSteps:
    """Etapas da `ResearchRun` (research.py); o estado é o dela."""

    # -- semântica -----------------------------------------------------------
    def start_semantic(self) -> None:
        """A coleta de candidatos só depende do termo e começa já; o filtro (repetidos da léxica, nota da IA)
        roda quando a léxica terminar (start_semantic_finish)."""
        st = self.st
        m_total = int(st["lexicalPerSource"])  # um só controle de quantidade para as duas buscas
        self.m_total = m_total
        self.cand_factor = 3  # ≥3: o excedente alimenta o "Mostrar mais" (mesmo fator da léxica)
        # candidatos pela base canônica, não pela lista: os aprovados pela IA concorrem todos à base (até o seu teto)
        self.sem_want = min(SEM_POOL_MAX, max(m_total * self.cand_factor, int(st.get("aiCanon", DEFAULTS["aiCanon"]))))
        if self.corpus_only:
            self.sem_want = min(SEM_POOL_MAX, m_total * self.cand_factor)
        self.dedupe = self.do_lex  # híbrida: tira da semântica o que a léxica já trouxe
        self.drop_literal = self.do_lex  # híbrida: só os trechos sem o termo literal (os com ele já vêm da léxica)

        def semantic_raw() -> dict[str, Any]:
            if self.corpus_only:
                return self.corpus_semantic_query(max(10, self.sem_want))
            # candidatos além do N: a nota de relevância da IA descarta os que só tangenciam o tema
            # com a leitura da consulta, a busca procura pelo objetivo, não só pelo termo
            query = self.tab("semantica").get("consulta") or self.term  # a frase que o orquestrador deu
            return self.deep_semantic_query(query, max(10, self.sem_want))

        self.sem_raw_future: Future | None = None
        if self.do_sem:
            self.job.step("semantica", "running", "Calculando similaridade nas obras selecionadas…")
            # uma chamada ao MainServer, sem andamento por dentro: estimada pela duração aprendida nestes Ajustes
            self.sem_key = f"semantica:vec:{st['model']}:{st.get('effort') or 'low'}"
            self.sem_t0 = time.perf_counter()
            self.job.estimate("semantica", 0.0, durations.typical(self.sem_key, SEMANTIC_TYPICAL_MS))
            self.sem_raw_future = self.pool.submit(semantic_raw)
        else:
            self.job.step("semantica", "skipped", "Tipo de pesquisa: léxica")

    @staticmethod
    def _compose_query_vector(query: str, context: str) -> np.ndarray:
        """Combina o vetor da consulta (35%) com o do contexto semântico conjunto «query: context» (65%),
        evitando que sub-tokens de neologismos isolados dominem sobre o significado real."""
        vectors = np.stack(ms.embed([query, f"{query}: {context[:1600]}"]))
        lengths = np.linalg.norm(vectors, axis=1)
        if not np.all(np.isfinite(lengths) & (lengths > 0)):
            raise ValueError("Vetor vazio ou inválido na consulta com contexto.")
        q_vec, c_vec = vectors / lengths[:, None]
        vector = 0.35 * q_vec + 0.65 * c_vec
        return vector / np.linalg.norm(vector)

    def _semantic_spec(self, query: str, *, include_glossary: bool = True) -> dict[str, Any]:
        """Constrói (com cache por execução) o vetor semântico unificado e a âncora de sentido para Deep Research,
        Busca Corpus e Vitrines independentes — sem depender de verbete nem de glossário."""
        cache = getattr(self, "_sem_spec_cache", None)
        if cache is None:
            cache = {}
            self._sem_spec_cache = cache
        key = (query, include_glossary)
        if key in cache:
            return cache[key]

        st = self.st
        term = getattr(self, "term", "") or query
        acep = str(st.get("acepcao") or "").strip()
        user_sense = str(st.get("userSense") or "").strip()
        plan = getattr(self, "plan", None) or st.get("queryPlan") or {}
        plan_intent = " — ".join(
            str(plan.get(k) or "").strip() for k in ("intencao", "recorte", "sentido") if plan.get(k)
        )
        glossary = ""
        if include_glossary:
            if getattr(self, "ctx_future", None) is not None:
                try:
                    raw_ctx = self.ctx_future.result()
                    glossary = plain(raw_ctx).strip() if isinstance(raw_ctx, str) and raw_ctx else ""
                except Cancelled:
                    raise
                except Exception:
                    log.exception("Glossário indisponível para o sentido")
                    glossary = ""
            if not glossary and not getattr(self, "corpus_only", False):
                gl_slot = ((getattr(self, "r", None) or {}).get("glossary") or {})
                if gl_slot.get("found", True) and gl_slot.get("literalVerified", True):
                    gl_text = gl_slot.get("context") or (gl_slot.get("primary") or {}).get("text") or ""
                    glossary = plain(gl_text).strip()[:2000]
        def_slot = ((getattr(self, "r", None) or {}).get("definologia") or {})
        def_text = plain(str(def_slot.get("text") or "")).strip()[:1200] if isinstance(def_slot, dict) else ""

        lex_refs: list[tuple[str, int]] = []
        for src in (getattr(self, "lex_sources", None) or []):
            sid = str(src.get("indexId") or "").lower()
            for it in (src.get("items") or [])[:3]:
                rnum = it.get("row")
                if sid and isinstance(rnum, int) and rnum > 0:
                    lex_refs.append((sid, rnum))

        spec = sq.build_semantic_query(
            query,
            term,
            self.works(),
            acepcao=acep,
            user_sense=user_sense,
            plan_intent=plan_intent,
            glossary_text=glossary,
            definologia_text=def_text,
            lex_refs=lex_refs or None,
            use_corpus_centroid=True,
        )
        spec["glossaryUsed"] = bool(glossary)
        self.job.check()
        cache[key] = spec
        return spec

    def deep_semantic_query(self, query: str, limit: int, spec: dict[str, Any] | None = None) -> dict[str, Any]:
        """Busca semântica do Deep Research usando o motor unificado (centróide real do corpus + sentido declarativo),
        sem disparar LLM + file_search remoto (`use_rag=True`) no MainServer. `spec`: o vetor de outro termo (um
        conceito de «cada um»); sem ele, o do termo da pesquisa."""
        st = self.st
        spec = spec or self._semantic_spec(query, include_glossary=True)
        vector = spec["vector"]
        raw_min = float(st["semanticMinScore"])
        use_calibrated = raw_min == float(DEFAULTS["semanticMinScore"])
        extra_kw: dict[str, Any] = {"source_ids": self.works(), "exclude_lexical": self.dedupe}
        if vector is not None:
            extra_kw["vector"] = vector
        meta = {
            "query": query,
            "composedVector": vector is not None,
            "contextSources": spec["contextSources"] if vector is not None else [],
            "minScore": raw_min,
            "calibrated": use_calibrated,
            "dedupe": self.dedupe,
        }
        if use_calibrated:
            try:
                return {**corpus_gate.conteudo.semantic_overview(
                    query, limit, 0.0,
                    False, st["model"], st.get("effort") or "low",
                    ignore_base_calibration=False, **extra_kw,
                ), "queryMeta": meta, "_rateInput": spec["rateInput"]}
            except TypeError:
                pass
        return {**corpus_gate.conteudo.semantic_overview(
            query, limit, raw_min,
            False, st["model"], st.get("effort") or "low",
            **extra_kw,
        ), "queryMeta": {**meta, "calibrated": False}, "_rateInput": spec["rateInput"]}

    def corpus_semantic_query(self, limit: int) -> dict[str, Any]:
        raw_min = float(self.st["semanticMinScore"])
        query = self.tab("semantica").get("consulta") or self.term
        scope = {"use_rag": False, "source_ids": self.works(), "exclude_lexical": self.dedupe}

        def _call(**kw: Any) -> dict[str, Any]:
            return corpus_gate.conteudo.semantic_overview(query, limit, raw_min, **scope, **kw)

        want_glossary = bool(self.st.get("semanticGlossaryContext", DEFAULTS["semanticGlossaryContext"]))
        spec = self._semantic_spec(query, include_glossary=want_glossary)
        vector = spec["vector"]
        glossary_status: str | None = None
        if want_glossary:
            if not spec["glossaryUsed"]:
                glossary_status = "unavailable"
            elif vector is not None and "glossário" in spec["contextSources"]:
                glossary_status = "used"
            else:
                glossary_status = "fallback"

        meta = {
            "query": query,
            "composedVector": vector is not None,
            "contextSources": spec["contextSources"] if vector is not None else [],
            "minScore": raw_min,
            "calibrated": False,
            "dedupe": self.dedupe,
        }
        out = _call(vector=vector) if vector is not None else _call()
        return {
            **out,
            **({"glossaryContext": glossary_status} if glossary_status else {}),
            "queryMeta": meta,
            "_rateInput": spec["rateInput"],
        }


    def start_semantic_finish(self) -> None:
        """A etapa final da semântica (as notas da IA); a relação a espera pela entrega «semantica»."""
        if not self.sem_raw_future:
            self.handoffs.close(SEMANTICA)
            return
        st = self.st

        def semantic_finish() -> tuple[dict[str, Any], dict[str, Any]]:
            sem = self.sem_raw_future.result()  # type: ignore[union-attr]
            # corte unificado com a base canônica (aiCanonCut / 10), com fallback para semanticMinRelevance legado
            min_rel = float(st["semanticMinRelevance"]) if "semanticMinRelevance" in st else (bases.floor(st) / 10.0)
            rate_input = (
                (sem.get("_rateInput") or sense_input(self.term, ""))
                if self.corpus_only
                else self.focused(self.sense_ready())
            )
            # só semântica: trechos com o termo literal também valem (na híbrida, a léxica já os trouxe)
            items = _semantic_items(sem, self.lex_sources if self.dedupe else [], self.pats if self.drop_literal else [],
                                    self.m_total, self.label_by_index,
                                    rate_input, self.term,
                                    warn=self.warnings.add,
                                    min_relevance=min_rel,
                                    cand_factor=self.cand_factor, pool_max=self.sem_want)
            if context := sem.get("glossaryContext"):
                items["glossaryContext"] = context
            if qmeta := sem.get("queryMeta"):
                items["queryMeta"] = qmeta
            return sem, items

        self.sem_future = self.pool.submit(semantic_finish)
        self.handoffs.put(SEMANTICA, "", self.sem_future)
        # a etapa fecha quando o trabalho termina (o resultado só é recolhido no fim da pesquisa, depois dos cards)
        if not self.corpus_only:
            self.sem_future.add_done_callback(self.semantic_finished)


    def semantic_finished(self, fut: Future) -> None:
        job = self.job
        job.ended("semantica")
        try:
            sem, items = fut.result()
        except Exception as exc:
            log.exception("Busca semântica falhou")
            job.step("semantica", "error", str(exc)[:300])
            return
        durations.record(self.sem_key, 1000 * (time.perf_counter() - self.sem_t0))
        self.sem_payload = _with_rag(sem, items)
        job.step("semantica", "done", f"{len(self.sem_payload['items'])} trechos inéditos selecionados"
                 + (f" · {self.sem_payload['discardedByAI']} descartados pela IA" if self.sem_payload.get("discardedByAI") else ""))


    def collect_semantic(self) -> None:
        job, r = self.job, self.r
        try:
            if self.sem_future is None:
                raise _Skipped
            if self.corpus_only:
                self.semantic_finished(self.sem_future)
            sem, items = self.sem_future.result()
            # a etapa já foi fechada ao terminar (semantic_finished); aqui só se guarda o resultado
            r["semantic"] = self.sem_payload or _with_rag(sem, items)
            rc = sem.get("ragContext") or {}
            if rc.get("model"):  # chamada de expansão feita dentro do MainServer
                self.trace.append({"requested": self.st["model"], "model": rc["model"], "step": "semantica",
                                   "effort": rc.get("effort") or self.st.get("effort") or "low", "downgraded": False})
        except _Skipped:
            r["semantic"] = {"items": [], "skipped": True}
        except Exception as exc:  # noqa: BLE001  (o erro já foi registrado na etapa, ao terminar)
            r["semantic"] = {"items": [], "error": str(exc)}
        job.check()


    # -- grafo (em segundo plano) ---------------------------------------------
    def start_graph_prepare(self) -> None:
        """Fase 1 (parágrafos do termo e associações do anel 1): só depende do termo e das obras."""
        st = self.st
        self.graph_on = cards_mod.enabled("grafo", st) and "__none__" not in self.selected
        if not self.graph_on:
            self.job.step("grafo", "skipped", "Desativado nos Ajustes (Avançado › Grafo)")
            return
        if self.parts:
            # com vários conceitos, o grafo só começa no pós-pesquisa (AFTER_DONE); não marca «running» antes da hora
            self.job.detail("grafo", "Inicia após a síntese dos conceitos")
            self.prep_future = None
            return
        self.job.step("grafo", "running", "Construindo em segundo plano…")
        self.graph_typical = durations.typical("grafo", GRAPH_TYPICAL_MS)
        from . import graph as graph_mod

        def prepare_job() -> dict[str, Any] | None:
            try:
                # 1.4.198 (ADR 0001): o grafo lê a base canônica; espera ela ficar pronta. A locução e as expressões
                # irmãs que entraram na pesquisa (a mesma ideia com outro núcleo) são lidas junto
                base = self.handoffs.get(bases.CANONICA, self.term)
                canon = graph_mod.canon_paras({"result": {"canon": base["public"]}}) if base else []
                return graph_mod.prepare_graph(self.term, self.works(), self.graph_phase,
                                               forms=self.sisters_strong(), canon=canon)
            except Exception:  # a fase final refaz esta etapa
                log.exception("Grafo: fase 1 antecipada falhou")
                return None

        # com vários conceitos, o grafo é montado ao fim (pós-pesquisa)
        self.prep_future = None if self.parts else self.pool.submit(prepare_job)


    def graph_phase(self, msg: str) -> None:
        """Fase anunciada pelo grafo: vira marco real no pill, que dali enche pelo tempo até o marco seguinte
        (com a duração típica aprendida do grafo repartida pelas fases)."""
        for i, (prefix, frac) in enumerate(GRAPH_MARKS):
            if msg.startswith(prefix):
                nxt = GRAPH_MARKS[i + 1][1] if i + 1 < len(GRAPH_MARKS) else 1.0
                self.job.estimate("grafo", frac, (nxt - frac) * self.graph_typical, to=min(0.95, nxt))
                break
        self.job.detail("grafo", msg)


    def start_graph_final(self) -> None:
        """Assim que a semântica e a definologia estiverem prontas, em paralelo ao dossiê e às seções.
        O pós-pesquisa o recolhe e grava."""
        if not self.graph_on or self.parts:
            return
        from . import graph as graph_mod

        job, r = self.job, self.r

        def graph_job() -> dict[str, Any]:
            prepared = self.prep_future.result() if self.prep_future else None
            if self.sem_future is not None and not self.sem_future.done():
                # o resto do grafo usa os vizinhos semânticos: o pill fica no marco, e o subtítulo diz por quê
                job.progress("grafo", GRAPH_MARKS[2][1])
                job.detail("grafo", "Aguardando a busca semântica…")
            self.wait_context()
            semantic: dict[str, Any] = {}
            if self.sem_future is not None:
                try:
                    semantic = _with_rag(*self.sem_future.result())
                except Exception:  # noqa: BLE001  (o erro é registrado na coleta da semântica)
                    semantic = {}
            snap = {"term": self.term, "settings": self.st,
                    "result": {"semantic": semantic, "definologia": r.get("definologia"),
                               "corpusSense": r.get("corpusSense"), "glossary": r.get("glossary"),
                               "sense": r.get("sense") or {"base": self.sense_text()},
                               # as relações tipadas: o bloco Relações (1.6.002)
                               "_dossieGetter": lambda: blocos_run.relacoes_md(blocos_run.nucleo(self, self.term))}}
            t0 = time.perf_counter()
            try:
                graph = cards_mod.execute(self, "grafo",
                                          lambda: graph_mod.build_graph(snap, self.graph_phase, prepared=prepared))
            except Exception as exc:
                job.step("grafo", "error", str(exc)[:200])
                raise
            # trabalho do grafo, sem a espera pela semântica (a fase preparatória conta à parte)
            durations.record("grafo", 1000 * (time.perf_counter() - t0 + (prepared or {}).get("seconds", 0)))
            job.step("grafo", "done", f"{len(graph.get('nodes') or [])} termos")
            return graph

        EARLY_GRAPHS[job.id] = _GRAPH_POOL.submit(graph_job)


    # -- tesauro e vitrines -----------------------------------------------------
    def start_thesaurus(self) -> None:
        """Formas verificadas + mapa de relações, em paralelo; sem tesauro gerado a etapa é pulada."""
        self.job.step("tesauro", "running", "Consultando o tesauro…")
        # formas, contagens e relações valem só para as obras selecionadas (todas selecionadas = corpus inteiro)
        scope = [i for i in self.selected if i != "__none__"]
        if len(scope) >= len(self.sources):
            scope = []
        term, st = self.term, self.st

        def thesaurus_job() -> dict[str, Any] | None:
            from .thesaurus import service

            look = service.lookup(term, scope)
            if not look.get("available"):
                return None
            # andamento medido: formas prontas = 5%; o mapa de relações (parágrafos recebidos, depois varridos) vai até 95%
            self.job.progress("tesauro", 0.05)
            try:
                exp = service.expand(term, True, scope, int(st.get("thesaurusRelated", DEFAULTS["thesaurusRelated"])),
                                     on_progress=lambda f: self.job.progress("tesauro", 0.05 + 0.9 * f))
            except ms.SERVICE_ERRORS:  # relações dependem do MainServer; as formas não
                log.warning("Mapa de relações indisponível", exc_info=True)
                exp = service.expand(term, False)
            return {"lookup": look, "expand": exp}

        self.th_future: Future = self.pool.submit(thesaurus_job)
        # a etapa fecha quando o trabalho termina (o resultado só é recolhido no fim da pesquisa, depois dos cards)
        self.th_future.add_done_callback(self.thesaurus_finished)


    def thesaurus_finished(self, fut: Future) -> None:
        job = self.job
        job.ended("tesauro")
        try:
            th_res = fut.result()
        except Exception as exc:
            log.exception("Thesaurus falhou")
            job.step("tesauro", "error", str(exc)[:300])
            return
        if th_res is None:
            job.step("tesauro", "skipped", "Tesauro não gerado (scripts/build_thesaurus.py)")
            return
        self.r["thesaurus"] = th_res  # já na pesquisa: a aba ganha o número junto com o fim do pill
        look = th_res["lookup"]
        rel = sum(len((c.get("relations") or {}).get("related", [])) for c in th_res["expand"].get("concepts", []))
        if look.get("found"):
            n_forms = sum(len(g["forms"]) for g in look["groups"])
            job.step("tesauro", "done", f"{n_forms} formas em {len(look['groups'])} tipos · {rel} relacionados")
        elif self.parts:
            job.step("tesauro", "done", f"{len(self.parts)} conceitos · {rel} relacionados")
        else:
            job.step("tesauro", "done", "Termo fora do tesauro")


    def collect_thesaurus(self) -> None:
        """Espera o Thesaurus terminar. O resultado é guardado ao fechar a etapa (thesaurus_finished); aqui só se o
        aviso de fim, que corre na thread do trabalho, ainda não tiver chegado."""
        try:
            th_res = self.th_future.result()
            if th_res is not None:
                self.r.setdefault("thesaurus", th_res)
        except Exception:  # noqa: BLE001  (o erro já foi registrado na etapa, ao terminar)
            pass
        self.job.check()


    def start_showcase(self) -> None:
        """Verbetes Sugeridos / Pensatas Selecionadas (showcase.py): na origem `canon`, escolhe na base canônica
        com corte configurável (`showcaseCut`); na origem `independent`, faz busca vetorial semântica dedicada na
        Enciclopédia (sempre na divisão escolhida: WV / autores / inteira) e no Léxico de Ortopensatas."""
        self.show_n = int(self.st.get("showcaseTotal", DEFAULTS["showcaseTotal"]))
        if self.show_n <= 0:
            self.job.step("vitrines", "skipped", "Desativado nos Ajustes")
            return
        if not (cards_mod.tab_on("verbetes", self.st) or cards_mod.tab_on("pensatas", self.st)):
            self.job.step("vitrines", "skipped", "Aba fora de foco nos Ajustes")
            self.show_n = 0
            return
        mode = str(self.st.get("showcaseMode") or DEFAULTS["showcaseMode"])
        cut = float(self.st.get("showcaseCut", DEFAULTS["showcaseCut"])) / 10.0
        target_ec = ec_index(self.selected) if self.corpus_only else mode_index(self.st.get("encMode"), self.selected)
        is_ind = mode == "independent"
        self.job.step("vitrines", "running",
                      "Buscando verbetes e pensatas por semântica vetorial…" if is_ind
                      else "Escolhendo verbetes e pensatas na base canônica…")
        self.show_t0 = self.show_ready = time.perf_counter()
        self.show_typical = durations.typical("vitrines", SHOWCASE_TYPICAL_MS)
        self.job.estimate("vitrines", 0.0, self.show_typical)
        terms = list(self.parts or [self.term])

        def run_canon(key: str, fn, source_id: str, n: int, **extra: Any) -> list[dict[str, Any]]:
            found = self.found_of(terms)
            self.show_ready = max(self.show_ready, time.perf_counter())  # a duração aprendida conta daqui, sem a espera

            def work() -> list[dict[str, Any]]:
                rate_in = self.focused(self.sense_ready())
                scored = score_candidates(
                    found,
                    self.term,
                    source_id,
                    rate_in,
                    index=extra.get("index"),
                    max_candidates=max(36, n * 2),
                )
                return fn(scored, n, min_rate=cut, **extra)

            return cards_mod.execute(self, key, work)

        def run_independent(key: str, fn, source_id: str, n: int, **extra: Any) -> list[dict[str, Any]]:
            def work() -> list[dict[str, Any]]:
                query = self.tab("semantica").get("consulta") or self.term
                target_div = extra.get("index") or source_id
                # Ao filtrar uma divisão da EC (wv ou autores) a partir do índice inteiro, pede margem extra.
                limit = min(SEM_POOL_MAX, max(40, n * 3 if target_div in (EC_WV, EC_AUTHORS) else n * 2))
                want_gl = not self.corpus_only or bool(self.st.get("semanticGlossaryContext", DEFAULTS["semanticGlossaryContext"]))
                spec = self._semantic_spec(query, include_glossary=want_gl)
                sem_kw: dict[str, Any] = {"source_ids": [source_id], "exclude_lexical": False}
                if spec["vector"] is not None:
                    sem_kw["vector"] = spec["vector"]
                sem = corpus_gate.conteudo.semantic_overview(
                    query,
                    limit,
                    float(self.st.get("semanticMinScore", DEFAULTS["semanticMinScore"])),
                    False,
                    None if self.corpus_only else self.st["model"],
                    None if self.corpus_only else self.st.get("effort") or "low",
                    **sem_kw,
                )
                # Pool híbrido (Léxica + Semântica): garante que verbetes da divisão escolhida (ex.: ec_wv) e
                # pensatas literais do LO com o termo exato nunca fiquem fora da vitrine.
                lex_entries: list[dict[str, Any]] = []
                try:
                    lex_rows = corpus_gate.conteudo.occurrences(self.term, target_div, min(SEM_POOL_MAX, max(20, n * 2)), "bm25").get("results") or []
                    for row in lex_rows:
                        md = row.get("metadata") if isinstance(row.get("metadata"), dict) else {}
                        lex_entries.append({
                            "indexId": target_div,
                            "item": {
                                "row": row.get("row") or md.get("number"),
                                "title": str(row.get("title") or md.get("title") or ""),
                                "text": str(row.get("text") or ""),
                                "score": float(row.get("score") or 0),
                                "via": "lexical",
                                "link": str(row.get("link") or md.get("link") or ""),
                                "meta": [{"key": k, "label": k, "value": v} for k, v in (
                                    ("number", md.get("number") or row.get("row")),
                                    ("numverb", md.get("numverb")),
                                    ("page", row.get("page") or md.get("page") or md.get("pagina")),
                                    ("area", md.get("area")),
                                    ("theme", md.get("theme")),
                                    ("author", md.get("author")),
                                    ("date", md.get("date")),
                                    ("link", row.get("link") or md.get("link")),
                                ) if v not in (None, "")],
                            },
                        })
                except ms.SERVICE_ERRORS:  # sem léxica, segue com a semântica
                    pass
                entries = score_candidates(
                    [*lex_entries, *semantic_entries(sem, source_id)],
                    self.term,
                    source_id,
                    spec["rateInput"],
                    index=extra.get("index"),
                    max_candidates=max(36, n * 2),
                )
                return fn(entries, n, min_rate=cut, **extra)

            return cards_mod.execute(self, key, work)

        if self.corpus_only:
            self.show_futures = {}
            if cards_mod.tab_on("verbetes", self.st) and target_ec in self.selected:
                self.show_futures["verbetes"] = self.pool.submit(
                    run_independent, "vitrine_verbetes", suggested_entries, EC, self.show_n * 3, index=target_ec)
            if cards_mod.tab_on("pensatas", self.st) and "lo" in self.selected:
                self.show_futures["pensatas"] = self.pool.submit(
                    run_independent, "vitrine_pensatas", selected_thoughts, "lo", max(self.show_n * 3, PENSATAS_POOL))
            if not self.show_futures:
                self.job.step("vitrines", "skipped", "Selecione as obras correspondentes às vitrines nos Ajustes")
            return
        if is_ind:
            self.show_futures = {
                "verbetes": self.pool.submit(run_independent, "vitrine_verbetes", suggested_entries, EC, self.show_n * 3, index=target_ec),
                "pensatas": self.pool.submit(run_independent, "vitrine_pensatas", selected_thoughts, "lo", max(self.show_n * 3, PENSATAS_POOL)),
            }
        else:
            # os verbetes seguem a divisão da Enciclopédia escolhida nas obras (só Waldo Vieira, só os demais autores)
            self.show_futures = {
                "verbetes": self.pool.submit(run_canon, "vitrine_verbetes", suggested_entries, EC, self.show_n * 3, index=ec_index(self.selected)),
                "pensatas": self.pool.submit(run_canon, "vitrine_pensatas", selected_thoughts, "lo", max(self.show_n * 3, PENSATAS_POOL)),
            }
        for fut in self.show_futures.values():  # vale a que terminar por último
            fut.add_done_callback(self.showcase_finished)


    def found_of(self, terms: list[str]) -> list[dict[str, Any]]:
        """A base canônica dos conceitos dados, sem repetir o mesmo parágrafo (espera cada uma ficar pronta); na
        relação, a base dela."""
        out: list[dict[str, Any]] = []
        seen: set[tuple[str, Any]] = set()
        got = [(self.handoffs.get(bases.CANONICA, t) or {}).get("entries") or [] for t in terms]
        if not any(got):  # a relação: os conceitos não têm canônica própria
            got = [(self.handoffs.get(bases.CANONICA, bases.RELACAO) or {}).get("entries") or []]
        for es in got:
            for e in es:
                key = (str(e.get("indexId")), (e.get("item") or {}).get("row") or id(e))
                if key not in seen:
                    seen.add(key)
                    out.append(e)
        return out


    def showcase_finished(self, _fut: Future) -> None:
        """Uma vitrine terminou: o pill avança; com as duas prontas, o resultado vai já para a pesquisa e a etapa
        fecha (as abas ganham o número junto com o fim do pill)."""
        futs = self.show_futures or {}
        with self.feed_lock:
            done = sum(f.done() for f in futs.values())
            self.job.ended("vitrines")
            if done < len(futs):
                self.timed_bump("vitrines", done / len(futs), self.show_t0, self.show_typical)
                return
            if self.show_closed:
                return
            self.show_closed = True
        durations.record("vitrines", 1000 * (time.perf_counter() - self.show_ready))
        self.store_showcase()
        self.job.step("vitrines", "done", " · ".join(f"{len(self.r[key])} {key}" for key in futs))


    def store_showcase(self) -> None:
        """Guarda as duas vitrines na pesquisa, uma vez só (ao fechar a etapa ou, se ainda não, no recolhimento)."""
        with self.feed_lock:
            if self.show_stored:
                return
            self.show_stored = True
        r = self.r
        for key, fut in (self.show_futures or {}).items():
            try:
                got = fut.result()
                r[key + "More"] = got[self.show_n:]  # a sobra alimenta o "Mostrar mais"
                r[key] = got[:self.show_n]
            except Exception as exc:
                log.exception("Vitrine %s falhou", key)
                r[key + "More"], r[key] = [], []
                self.warnings.add(f"Vitrine de {key}: indisponível nesta pesquisa ({str(exc)[:120]}).")


    def collect_showcase(self) -> None:
        if self.show_futures:  # em geral já guardadas ao fechar a etapa (showcase_finished); aqui só espera e garante
            for fut in self.show_futures.values():
                try:
                    fut.result()
                except Exception:  # noqa: BLE001  (o aviso sai em store_showcase)
                    pass
            if self.corpus_only:
                self.showcase_finished(next(iter(self.show_futures.values())))
            else:
                self.store_showcase()
        self.job.check()


    # -- dossiê e seções (um termo) ------------------------------------------------
    def run_associated(self, t: str, extra: str = "") -> dict[str, Any]:
        """Termos Associados não usa o dossiê (levantamento no corpus + LLM próprio): começa já, em vez de
        esperar o Dossiê — era a seção que mais segurava o fim."""
        st = self.st
        t0 = time.perf_counter()
        label = MODULES["termos_associados"]["label"]
        try:
            # lê a base de entrada do conceito (de onde sai a canônica): espera a canônica dele ficar pronta; sem
            # ela (a relação, um erro), a pesquisa abre o portão no fim e o levantamento busca os parágrafos do termo
            pool = bases.keyed_of(self, t)  # type: ignore[arg-type]
            # o que a Neologia já mostra (derivados, locuções, formas) sai antes de a IA escolher (1.4.155); ela sai
            # logo depois da base (sem IA), e a espera tem teto: sem a lista, os associados seguem como antes
            shown: set[str] | None = None
            if t in (self.parts or [self.term]):
                try:
                    shown = self.handoffs.get(MOSTRADOS, t, timeout=SHOWN_WAIT)
                except TimeoutError:
                    log.warning("Termos Associados: a lista da Neologia não chegou em %s s; segue sem tirá-la", SHOWN_WAIT)
            from . import rare as rare_mod
            if off := rare_mod.off_forms(st):
                shown = set(shown or ()) | off
            t0 = time.perf_counter()  # o tempo do card conta do levantamento, não da espera pela base
            model, effort = role_model(st, "secoes")
            # 1.4.230: o sentido do termo (a mesma lente dos blocos); num conceito de vários, segue sem ele, como antes
            sense = ""
            if not self.parts and t == self.term:
                try:
                    sense = self.sense_text()  # type: ignore[attr-defined]
                except Exception:
                    log.exception("Termos Associados: sentido indisponível; segue sem ele")
            res = associated_terms(t, self.selected, [s["indexId"] for s in self.sources], model=model, effort=effort,
                                   trace=self.tagged("associados"), warn=self.warnings.add, cache=_cache_mode(st),
                                   found=pool, exclude=shown, extra=extra, sense=sense)
            out = {"label": label, "error": None, "ms": round((time.perf_counter() - t0) * 1000), **res}
            if not out.get("content") and not out.get("note"):  # sem candidatos: o card fecha com o aviso
                n = int(out.get("paragraphs") or 0)
                out["note"] = (f"Poucos parágrafos com o termo ({n}) para montar a lista de termos associados." if n
                               else "Nenhum parágrafo com o termo nas obras selecionadas para montar a lista.")
            return out
        except Exception as exc:
            log.exception("Termos Associados de %r falharam", label)
            return {"label": label, "content": "", "error": str(exc)[:300],
                    "ms": round((time.perf_counter() - t0) * 1000)}


    def relations_block(self, part: str = "") -> str:
        """Termos que andam com o conceito no corpus (mapa de relações do Thesaurus), para as seções que situam o
        conceito entre outros. Espera o Thesaurus no máximo REL_WAIT s; sem ele, as seções seguem sem o bloco.
        `part`: com vários conceitos, o mapa daquele conceito (o Thesaurus calcula um por conceito da consulta)."""
        try:
            th = self.th_future.result(timeout=REL_WAIT)
        except Exception:  # noqa: BLE001  (lento ou indisponível: a coleta do Thesaurus registra o erro)
            return ""
        concepts = ((th or {}).get("expand") or {}).get("concepts") or []
        if part:
            key = norm(part)
            concepts = [c for c in concepts if key in (norm(str(c.get("term") or "")), norm(str(c.get("head") or "")))]
        rows = [x for c in concepts[:1] for x in ((c.get("relations") or {}).get("related") or [])][:REL_TERMS]
        if not rows:
            return ""
        if not part:
            self.reading["relatedTerms"] = len(rows)
        terms = "; ".join(f"{x['display']} ({x['together']} parágrafos juntos)" for x in rows)
        pri = [] if part else self.tab("interrelacoes").get("prioridades") or []
        first = ("\n\nPRIORIDADES DESTA PESQUISA (orquestrador): considere primeiro, entre os vizinhos, a ligação com "
                 + "; ".join(pri) + ".") if pri else ""
        return first + ("\n\nTERMOS QUE ANDAM COM O CONCEITO NO CORPUS (mapa de relações do Thesaurus: aparecem nos mesmos "
                "parágrafos bem acima do acaso, nas obras lidas; do mais forte ao mais fraco). Use como pista dos "
                "conceitos vizinhos a considerar; não são trechos e não se citam:\n" + terms)

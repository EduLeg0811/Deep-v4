"""Uma execução da pesquisa, etapa por etapa.

Lançamento: tudo que só depende do termo e das obras começa já, em paralelo; cada etapa seguinte espera apenas
o que realmente usa (a nota da IA da léxica espera o sentido do termo, o dossiê espera a léxica, as seções
esperam o dossiê). `ResearchRun.run` mostra a ordem; cada método é uma etapa (lança a tarefa ou recolhe o
resultado) e guarda no próprio objeto o que as etapas seguintes usam.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING, Any

from . import bases, cards as cards_mod, compreensao, durations, glossary, interpret, orchestrator, rare, schema, taxonomia
from .prompts_cards import MODULE_ORDER
from .puladas import puladas
from . import mainserver as ms
from . import mainserver_telemetria as telemetria
from .citations import CitationBank
from .compound import reading as compound_reading
from .config import DEFAULTS, role_model
from .handoff import Handoffs, MOSTRADOS, NUMERADA
from .rerank import Warnings
from .run_common import (EARLY_GRAPHS, REPORT_TYPICAL_MS, SEM_POOL_MAX, StepTrace, bank_entries, glossary_primary, log,
                         thesaurus_funnel_forms)
from .run_concept import ConceptSteps
from .run_context import ContextSteps
from .run_focus import FocusSteps
from .run_lexical import LexicalSteps
from .run_multi import MultiSteps
from .run_neology import NeologySteps
from .run_side import SideSteps
from .run_state import ConceptState, ContextState, LexicalState, MultiState, RunStateField, SideState, Tamanhos
from .speller import split_concepts
from .steps import cache_mode, lexical_query, multi_query, or_forms
from .usage import llm_summary
from .textutil import is_boolean, is_inflection, norm, term_regexes
from .thesaurus import service as th_service
from . import mainserver_cache as ms_cache

if TYPE_CHECKING:
    from .pipeline import Job

# pipeline, main e os testes importam daqui também os auxiliares que ficaram em run_common
__all__ = ["EARLY_GRAPHS", "ResearchRun", "StepTrace", "bank_entries", "glossary_primary",
           "thesaurus_funnel_forms"]

def _tamanhos(st: dict[str, Any], do_lex: bool, corpus_only: bool) -> Tamanhos:
    n = int(st["lexicalPerSource"])  # um só controle de quantidade para a léxica e a semântica
    ordering = st.get("ordering") or "explain"
    cand_factor = 3
    sem_want = min(SEM_POOL_MAX, n * cand_factor if corpus_only else
                   max(n * cand_factor, int(st.get("aiCanon", DEFAULTS["aiCanon"]))))
    return Tamanhos(n=n, ordering=ordering, explain=ordering == "explain", pool_n=n * 3,
                    ai_pool_want=int(st.get("aiPool", DEFAULTS["aiPool"])),
                    ai_total=int(st.get("aiTotal", DEFAULTS["aiTotal"])), cand_factor=cand_factor, sem_want=sem_want,
                    dedupe=do_lex, drop_literal=do_lex,
                    show_n=int(st.get("showcaseTotal", DEFAULTS["showcaseTotal"])))


class ResearchRun(ContextSteps, LexicalSteps, SideSteps, ConceptSteps, FocusSteps, MultiSteps, NeologySteps):
    """Uma pesquisa: `run` encadeia as etapas, que ficam nos run_*.py por assunto."""

    # Contêineres de estado por estágio delegados por descritores explícitos (run_state.py)
    sources = RunStateField("context", "sources")
    label_by_index = RunStateField("context", "label_by_index")
    selected = RunStateField("context", "selected")
    scope_info = RunStateField("context", "scope_info")
    gl_pinned = RunStateField("context", "gl_pinned")
    sense_future = RunStateField("context", "sense_future")
    ctx_future = RunStateField("context", "ctx_future")
    def_future = RunStateField("context", "def_future")
    part_ctx = RunStateField("context", "part_ctx")
    part_sense = RunStateField("context", "part_sense")
    verbete_cache = RunStateField("context", "verbete_cache")
    expansion_cache = RunStateField("context", "expansion_cache")

    lex_sources = RunStateField("lexical", "lex_sources")
    lex_srcs = RunStateField("lexical", "lex_srcs")
    entrada = RunStateField("lexical", "entrada")
    entrada_raw = RunStateField("lexical", "entrada_raw")
    forms_future = RunStateField("lexical", "forms_future")
    rare_future = RunStateField("lexical", "rare_future")
    layer_future = RunStateField("lexical", "layer_future")
    sister_future = RunStateField("lexical", "sister_future")
    lex_futures = RunStateField("lexical", "lex_futures")
    ai_pool_n = RunStateField("lexical", "ai_pool_n")
    fetch_n = RunStateField("lexical", "fetch_n")
    capped = RunStateField("lexical", "capped")
    _corpus_expanded = RunStateField("lexical", "corpus_expanded")
    forms_extra = RunStateField("lexical", "forms_extra")
    lex_halves = RunStateField("lexical", "lex_halves")
    lex_searched_ids = RunStateField("lexical", "lex_searched_ids")
    notes_n = RunStateField("lexical", "notes_n")
    writing = RunStateField("lexical", "writing")

    part_futs = RunStateField("multi", "part_futs")
    rel_fut = RunStateField("multi", "rel_fut")
    rel_excerpts = RunStateField("multi", "rel_excerpts")
    part_rated = RunStateField("multi", "part_rated")
    part_raw = RunStateField("multi", "part_raw")
    part_searched_ids = RunStateField("multi", "part_searched_ids")
    part_syn = RunStateField("multi", "part_syn")
    entrada_cache = RunStateField("multi", "entrada_cache")
    search_ids = RunStateField("multi", "search_ids")
    part_field = RunStateField("multi", "part_field")

    reading = RunStateField("concept", "reading")
    theme_raw = RunStateField("concept", "theme_raw")
    neo_canons = RunStateField("concept", "neo_canons")
    blocos_futures = RunStateField("concept", "blocos_futures")

    orch_future = RunStateField("side", "orch_future")
    orch_fallback = RunStateField("side", "orch_fallback")
    sem_future = RunStateField("side", "sem_future")
    sem_raw_future = RunStateField("side", "sem_raw_future")
    sem_payload = RunStateField("side", "sem_payload")
    prep_future = RunStateField("side", "prep_future")
    assoc_future = RunStateField("side", "assoc_future")
    show_futures = RunStateField("side", "show_futures")
    show_closed = RunStateField("side", "show_closed")
    show_stored = RunStateField("side", "show_stored")
    th_future = RunStateField("side", "th_future")
    tax_future = RunStateField("side", "tax_future")

    n = RunStateField("tam", "n")
    ordering = RunStateField("tam", "ordering")
    explain = RunStateField("tam", "explain")
    pool_n = RunStateField("tam", "pool_n")
    ai_pool_want = RunStateField("tam", "ai_pool_want")
    ai_total = RunStateField("tam", "ai_total")
    m_total = RunStateField("tam", "m_total")
    cand_factor = RunStateField("tam", "cand_factor")
    sem_want = RunStateField("tam", "sem_want")
    dedupe = RunStateField("tam", "dedupe")
    drop_literal = RunStateField("tam", "drop_literal")
    show_n = RunStateField("tam", "show_n")

    def __init__(self, job: Job) -> None:
        self.job = job
        st = job.settings
        self.corpus_only = st.get("researchMode") == "corpus"
        # na Busca Corpus o prefixo é do modo Literal ou da porteira desligada: ao estudar a ideia, valem as formas dela
        self.stem_ignored = bool(self.corpus_only and st.get("lexicalStem") and rare.field_on(st)
                                 and st.get("porteiraMode") != "off")
        if self.stem_ignored:
            st = {**st, "lexicalStem": False}
        self.st = st
        self.corpus_expand_view = st.get("corpusExpandView") or "unified"
        self.term, self.query = job.term, job.query
        self.search_type = st.get("searchType") or "lexical"
        self.do_lex, self.do_sem = self.search_type != "semantic", self.search_type != "lexical"
        plan = st.get("queryPlan") or None
        self.plan: dict[str, Any] | None = plan if plan and norm(plan.get("term") or "") == norm(self.term) else None
        # consulta com mais de um conceito («Paradireito e Cosmoética»), a pedido do usuário na porteira
        mode = st.get("multiMode") or "single"
        parts = []
        if mode in ("each", "relation") and not st.get("lexicalQuery"):
            planned = (self.plan or {}).get("conceitos") or []
            if (self.plan or {}).get("mode") == "relation" and norm(" e ".join(planned)) == norm(self.term):
                parts = list(planned)
            else:
                parts = split_concepts(self.term)
        if len(parts) < 2:
            mode, parts = "single", []
        self.multi_mode, self.parts = mode, parts
        # expressão composta («Comunex de Paraprocedência»): a frase não é termo, mas junta conceitos que são
        # (a locução do corpus, como «personalidade antigargalo», fica de fora: é um conceito só)
        # o corpus diz se a frase é uma locução («livro dos credores»: uma unidade, também pela estrutura «X de Y»)
        # ou se junta conceitos (compound.reading)
        srcs = [x for x in st.get("sources") or [] if x != "__none__"]
        read = (compound_reading(self.term, srcs) if not parts and not st.get("lexicalQuery")
                and not is_boolean(self.query) and len(self.term.split()) > 1 else {})
        if read and st.get("asPhrase"):  # a porteira perguntou e o usuário escolheu a frase como um termo só
            read = {**read, "parts": None, "locution": True}
        self.locution = bool(read.get("locution"))
        self.read_coh = read.get("cohesion")
        # a Busca Corpus lê a locução (as formas e o filtro dos pedaços), mas não troca a frase pelos conceitos
        self.compound = read.get("parts") if self.search_type != "semantic" and not self.corpus_only else None
        # a locução segue como frase: os prefixos (lexicalStem) a desfariam em palavras soltas (livro* & dos* & …)
        lst = {**st, "lexicalStem": False} if self.locution else st
        self.part_query: dict[str, str] = {}  # «cada um»: a consulta léxica de cada conceito
        if parts and mode == "relation" and interpret.scoped_only(self.plan or {}):
            searches = [multi_query(list(group), st, "relation") for group in interpret.question_groups(self.plan or {})]
            self.lex_query = " | ".join(f"({query})" for query, _ in searches)
            self.thesaurus_forms = list(dict.fromkeys(form for _, forms in searches for form in forms))
        elif parts and mode == "relation":
            self.lex_query, self.thesaurus_forms = multi_query(parts, st, "relation")
        elif parts:  # «cada um»: cada conceito busca o que buscaria sozinho; a lista da consulta é a união
            # na Busca Corpus, a flexão que a porteira deixou fora do conceito não entra (também em «só os termos»)
            out = {p: {**st, "fieldOff": [*(st.get("fieldOff") or []), *(self.concept_given(p).get("fora") or [])]}
                   if self.corpus_only else st for p in parts}
            self.part_query = {p: self.term_query(p, p, out[p], srcs)[0] for p in parts}
            self.lex_query = " | ".join(f"({q})" if is_boolean(q) else (f'"{q}"' if " " in q else q)
                                        for q in self.part_query.values())
            self.thesaurus_forms = []
        else:
            self.lex_query, self.thesaurus_forms = self.term_query(self.term, self.query, lst, srcs)
            if self.locution and not self.thesaurus_forms and not is_boolean(self.lex_query):
                # a locução busca também as suas formas («recuperação dos cons»), que a coesão já contou
                off = rare.off_forms(st)
                unit = [f for f in (self.read_coh or {}).get("forms") or [] if norm(f) not in off]
                self.lex_query, self.thesaurus_forms = or_forms(self.lex_query, unit), unit
        self.lex_fallback: dict[str, Any] | None = None  # consulta alternativa, se a frase exata não ocorre
        self.sem_lex_filter = ""  # a consulta léxica com que o MainServer tira da semântica os repetidos (híbrida)
        self.pats = term_regexes(self.lex_query)
        self.r = job.result
        # só semântica: a léxica ainda corre, sem lista, para a base canônica ler os parágrafos com o termo (o Tipo
        # escolhe o que se vê, não o quanto a IA lê), também com vários conceitos
        self.read_lex = not self.corpus_only or self.do_lex
        if parts:
            self.r["multi"] = {"mode": mode, "parts": parts}
            # na relação, cada conceito ganha só a Terminologia (análise da palavra, sem o corpus)
            self.r["parts"] = [{"term": p, "modules": {}} for p in parts]
        self.gl_mode = glossary.mode_of(st)  # glossário: off | canonical | full (ver glossary.py)
        self.trace: list[dict[str, Any]] = []  # modelo/esforço efetivos devolvidos pelo MainServer
        self.warnings = Warnings()  # partes que não puderam ser aplicadas (ver result.warnings)
        if outdated := th_service.aviso():
            self.warnings.add(outdated)
        if self.stem_ignored:
            self.warnings.add("O Prefixo das palavras (*) não foi aplicado: ao estudar a ideia, a busca usa as formas da porteira.")
        if self.plan:
            if omitted := self.plan.get("alvosOmitidos"):
                self.warnings.add("Alvos fora do limite da pesquisa: " + ", ".join(omitted) + ".")
            for question in self.plan.get("perguntasOmitidas") or []:
                self.warnings.add(f"Pergunta fora do limite da pesquisa: «{question}».")
        # trechos numerados [T#] que os textos gerados citam, com a conferência do apoio de cada citação
        self.bank = CitationBank(check_support=True)
        job.bank = self.bank
        self.order = cards_mod.active_order(MODULE_ORDER, st)  # as seções das abas ativas (Ajuste «Aba em foco»)
        self.pool: ThreadPoolExecutor = None  # type: ignore[assignment]  (criado em run)
        self.feed_lock = threading.Lock()
        # contêineres tipados de estado e artefatos intermediários por estágio (acessíveis também pelos descritores)
        self.context = ContextState()
        self.lexical = LexicalState()
        self.multi = MultiState()
        self.concept = ConceptState()
        self.side = SideState()
        self.tam = _tamanhos(st, self.do_lex, self.corpus_only)
        # 1.4.189: as entregas entre as etapas (handoff.py), por nome e conceito; quem espera desiste se a pesquisa
        # acabar. «found»: os encontrados do conceito (a base ampla avaliada), que as vitrines e a Sistematização leem
        # (em `canon`; na relação, em relation_job). «pool»: os mesmos, como a Neologia e os Termos Associados os leem,
        # [(chave, texto)]; a chave é o [T#] do trecho na base ou «r<i>». «numerada»: todas as bases numeradas (a
        # Neologia numera os seus trechos depois). «shown»: o que os cards da Neologia mostram (sem acento), que os
        # Termos Associados tiram antes de a IA escolher (1.4.155). «lexica»: a busca léxica
        # terminou (o Sentido pelo corpus espera). «semantica»: o future da etapa final da semântica (a relação espera).
        self.handoffs = Handoffs(self.alive)


    def term_query(self, term: str, query: str, st: dict[str, Any], srcs: list[str]) -> tuple[str, list[str]]:
        """A consulta léxica de um termo (o da pesquisa ou um conceito de «cada um») e as formas somadas a ela."""
        q, forms = lexical_query(term, query, st)
        # a Busca léxica é do termo literal com as variantes dele (plural, gênero, grau: as do Thesaurus com
        # ocorrência nas obras); siglas, compostos e sinônimos vão à Léxica expandida (o funil da base)
        if (len(term.split()) == 1 and not forms and not st.get("lexicalQuery")
                and not st.get("lexicalStem") and not is_boolean(query)
                and (not self.corpus_only or rare.field_on(st) or st.get("porteiraMode") != "off")):
            off = rare.off_forms(st)
            variants = [f for f in thesaurus_funnel_forms(term, srcs, ("variant",))
                        if is_inflection(term, f) and norm(f) not in off]
            if variants:
                return or_forms(q, variants), variants
        return q, forms


    def pula(self, sid: str) -> bool:
        """A etapa que os Ajustes desligam (`puladas.py`) fica pulada no Painel, com o motivo."""
        why = puladas(self.st).get(sid)
        if why:
            self.job.step(sid, "skipped", why[:1].upper() + why[1:])
        return bool(why)

    def alive(self) -> None:
        """Quem espera uma entrega desiste: a pesquisa foi cancelada (Cancelled) ou terminou com erro."""
        self.job.check()
        if self.job.status != "running":
            raise RuntimeError("pesquisa encerrada")


    # ------------------------------------------------------------------
    def _servicos(self, workers: int, prefix: str) -> list[dict[str, Any]]:
        """Liga a pesquisa ao cliente do MainServer: as threads do `pool` herdam o registro das chamadas à Decisions,
        o custo das contas próprias, o cache das respostas (o Ajuste «Respostas em cache») e o cancelamento."""
        job = self.job
        decisions: list[dict[str, Any]] = []
        ms.track_decisions(decisions)
        ms.sink_llm(self.trace)
        ms_cache.cache_decisions(cache_mode(self.st))
        ms.set_cancel_check(job.check)
        self.pool = job.pool = ms.ContextPool(max_workers=workers, thread_name_prefix=f"{prefix}-{job.id[-6:]}")
        return decisions

    def run(self) -> None:
        job = self.job
        decisions = self._servicos(20, "dr")
        if self.corpus_only:
            self.run_corpus(decisions)
            return
        self.orch_future = self.pool.submit(self.orchestrate)  # o que cada aba estuda: antes de tudo, em paralelo
        self.start_context()
        self.start_semantic()
        self.start_lexical()
        self.start_corpus_sense()
        self.start_neology()  # a palavra no corpus: só depende do termo, das obras e do sentido pelo corpus
        self.start_graph_prepare()
        self.start_thesaurus()
        self.assoc_future = (None if self.parts or not cards_mod.tab_on("neo", self.st)
                             else self.pool.submit(self.run_associated, self.term))
        if self.parts:
            self.start_multi()
        self.collect_lexical()
        # as vitrines só são usadas no fim: começam depois das notas da IA, fora da janela que atrasa a pesquisa
        self.start_showcase()
        self.start_semantic_finish()
        self.start_graph_final()
        if self.parts:
            self.finish_multi()
        else:
            self.dossie_and_modules()
        self.start_taxonomia()
        self.collect_semantic()
        self.collect_thesaurus()
        self.handoffs.close(bases.ENTRADA)  # conceito sem base (erro): as vitrines seguem sem a base de entrada dele
        self.collect_showcase()
        self.handoffs.close(NUMERADA)  # sem base numerada (relação, erro): a Neologia numera agora
        self.handoffs.close(bases.CANONICA)
        self.handoffs.close(MOSTRADOS)
        self.collect_neology()
        compreensao.finalizar(self)  # blocos, conferência, síntese, tabelas, Foco e captura, nessa ordem
        self.pool.shutdown(wait=False)
        self.job.step("relatorio", "running", "Consolidando termos e grafias…")
        self.job.estimate("relatorio", 0.0, durations.typical("relatorio", REPORT_TYPICAL_MS))
        if self.sister_future is not None:  # card «Termos da pesquisa» e Família Léxica: as irmãs e as que entraram
            try:
                used = set(self.sisters_strong())
                self.r["sisters"] = [{**x, **({"used": True} if x["term"] in used else {})}
                                     for x in self.sister_future.result()]
            except Exception:  # noqa: BLE001
                log.warning("Expressões irmãs indisponíveis", exc_info=True)
                pass
        if self.reading:  # quantos trechos o funil avaliou e quantos cada card leu
            self.r["reading"] = self.reading
        decisions = telemetria.snapshot_decisions(decisions)
        self.r["llm"] = llm_summary(self.trace, self.st, telemetria.decisions_usage(decisions), attempts=decisions)
        if provenance := self.r.get("provenance"):
            usage = self.r["llm"]
            provenance.update(models=usage["models"], stepModels=usage["stepModels"],
                              promptsVersion=usage["promptsVersion"], promptVersions=usage["promptVersions"])
            bases_used = [(p.get("canon") or {}).get("items") or [] for _, p in schema.conceitos(self.r, self.term)]
            bases_used.append(((self.r.get("relation") or {}).get("canon") or {}).get("items") or [])
            excerpt_keys = sorted({(str(t.get("indexId") or ""), str(t.get("row") or ""), str(t.get("text") or ""))
                                   for items in bases_used for t in items})
            provenance["evidenceFingerprint"] = hashlib.sha256(json.dumps(excerpt_keys).encode()).hexdigest()
        if "firstUsefulMs" not in self.r:
            for term, concept in schema.conceitos(self.r, self.term):
                pinned = next((p for p in (concept.get("canon") or {}).get("items") or [] if p.get("pinned") and p.get("text")), None)
                checked = next((it for it in ((self.r.get("blocos") or {}).get(term, {}).get("definologia") or {}).get("itens") or []
                                if it.get("sustentacao") == "conferida"), None)
                if pinned or checked:
                    self.r["firstUsefulMs"] = round(1000 * (time.perf_counter() - job.started_clock))
                    break
        if decisions:  # espera das chamadas à Decisions: mede as travadas no Relatório
            self.r["decisions"] = {**telemetria.decisions_summary(decisions), "byStage": telemetria.decisions_by_stage(decisions)}
        # citações retiradas: número inexistente e trecho que não sustenta a frase
        self.r["citationStats"] = {**self.bank.stats, "supportChecked": self.bank.check_support}
        job.check()
        try:  # a grafia exibida das formas que o vocabulário do MainServer colou (hífen, parênteses, acentos)
            from .thesaurus import hyphen
            self.r["formDisplay"] = hyphen.display_map(self.r)
        except Exception:  # noqa: BLE001
            log.warning("Grafias de exibição indisponíveis", exc_info=True)
        self.r["warnings"] = self.warnings.list()

    def run_corpus(self, decisions: list[dict[str, Any]]) -> None:
        """Recupera trechos e vitrines sem iniciar a produção editorial."""
        self.start_context()
        self.start_semantic()
        self.start_lexical()
        self.start_showcase()
        self.collect_lexical()
        self.start_semantic_finish()
        self.collect_semantic()
        self.collect_showcase()
        self.ctx_future.result()
        self.pool.shutdown(wait=False)
        records = telemetria.snapshot_decisions(decisions)
        self.r["llm"] = llm_summary(self.trace, self.st, telemetria.decisions_usage(records), attempts=records)
        self.r["warnings"] = self.warnings.list()
        self.job.check()


    def rebuscar(self, lexica: bool, semantica: bool, lex_sources: list[str] | None = None) -> None:
        """Refaz só a busca léxica e/ou a semântica da Busca Corpus (o refinamento), com o cache e o cancelamento da
        pesquisa. `lex_sources`: as obras da léxica já feita, que a semântica usa quando a léxica não se refaz."""
        self._servicos(12, "dr-ref")
        try:
            self.start_context()
            if lex_sources is not None:
                self.lex_sources = list(lex_sources)
            if semantica:
                self.start_semantic()
            if lexica:
                self.start_lexical()
                self.collect_lexical()
            if semantica:
                self.start_semantic_finish()
                self.collect_semantic()
            self.ctx_future.result()
        finally:
            self.pool.shutdown(wait=False)

    def start_taxonomia(self) -> None:
        """Estratificação temática emergente da Base Canônica (aba «Taxonomia», opcional no Deep Research)."""
        self.tax_future = None
        if self.pula("taxonomia"):
            return
        canon_items: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for _, concept in schema.conceitos(self.r, self.term):
            for it in (concept.get("canon") or {}).get("items") or []:
                cid = str(it.get("id") or "")
                if cid and cid not in seen_ids:
                    seen_ids.add(cid)
                    canon_items.append(it)
        for it in ((self.r.get("relation") or {}).get("canon") or {}).get("items") or []:
            cid = str(it.get("id") or "")
            if cid and cid not in seen_ids:
                seen_ids.add(cid)
                canon_items.append(it)
        if not canon_items:
            self.job.step("taxonomia", "skipped", "Sem Base Canônica para estratificar")
            return
        self.job.step("taxonomia", "running", f"Estratificando {len(canon_items)} trechos da Base Canônica…")
        sense = ""
        try:
            sense = self.sense_ready()
        except Exception:  # noqa: BLE001
            pass
        self.tax_future = self.pool.submit(
            cards_mod.execute,
            self,
            "taxonomia",
            lambda: taxonomia.build(
                self.term,
                canon_items,
                sense,
                self.st,
                trace=self.tagged("taxonomia"),
                cache=cache_mode(self.st),
            ),
        )

    def collect_taxonomia(self) -> None:
        fut = getattr(self, "tax_future", None)
        if fut is None:
            return
        try:
            res = fut.result()
            self.r["taxonomia"] = res
            g_n = len(res.get("grupos") or [])
            s_n = len(res.get("singulares") or [])
            detail = (
                f"{g_n} {'bloco' if g_n == 1 else 'blocos'}"
                + (f" · {s_n} {'aporte singular' if s_n == 1 else 'aportes singulares'}" if s_n else "")
            ) if g_n or s_n else (res.get("note") or "Sem blocos extraídos")
            self.job.step("taxonomia", "done", detail)
        except Exception as exc:  # noqa: BLE001
            log.warning("Taxonomia falhou para %r", self.term, exc_info=True)
            self.r["taxonomia"] = {"term": self.term, "totalItems": 0, "criterioGeral": "", "grupos": [], "singulares": [], "error": str(exc)[:300]}
            self.job.step("taxonomia", "error", str(exc)[:200])

    # -- orquestração ------------------------------------------------------------
    def orchestrate(self) -> dict[str, Any]:
        """O que cada aba estuda (orchestrator.py): a tabela e, com a leitura da porteira, o diretor por cima."""
        pair = self.parts if self.parts else []
        base = orchestrator.table(self.plan, self.term, pair)
        out = base
        if self.plan and orchestrator.wanted(self.plan):
            t0 = time.perf_counter()
            model, effort = role_model(self.st, "orquestrador")
            out = orchestrator.direct(self.plan, self.st.get("porteiraTyped") or self.term, base, pair,
                                      trace=self.tagged("orquestrador"), cache=cache_mode(self.st),
                                      model=model, effort=effort)
            out["ms"] = round(1000 * (time.perf_counter() - t0))
        if self.orch_fallback is not None:  # chegou depois do prazo: as abas já seguiram a tabela, e é ela que vale
            self.orch_fallback["diretorMs"] = out.get("ms")
            return self.orch_fallback
        self.r["orchestration"] = out
        self.job.touch_result()
        return out


    def orch(self) -> dict[str, Any]:
        """A orquestração pronta; o diretor tem até orchestrator.DEADLINE s, e depois a pesquisa segue com a tabela."""
        if self.orch_future is not None:
            try:
                return self.orch_future.result(timeout=orchestrator.DEADLINE)
            except Exception:  # noqa: BLE001 — lento ou com erro: a tabela
                log.warning("Orquestrador sem resposta a tempo; segue a tabela", exc_info=True)
        if self.orch_fallback is None:
            self.orch_fallback = orchestrator.table(self.plan, self.term, self.parts or [])
            self.orch_fallback["erro"] = "a IA do Orquestrador não respondeu a tempo"
            self.r["orchestration"] = self.orch_fallback
        return self.orch_fallback


    def tab(self, name: str) -> dict[str, Any]:
        """A instrução do orquestrador para uma aba (alcance, termos, objetivo…)."""
        return (self.orch().get("abas") or {}).get(name) or {}


    def timed_bump(self, sid: str, frac: float, t0: float, typical_ms: float, to: float = 0.95) -> None:
        """Parte concluída de uma etapa feita de partes em paralelo, sem medida por dentro: o pill vai pelo menos a
        `frac` e segue pelo tempo que ainda falta da duração típica (nunca recua: Job.estimate)."""
        left = max(1500.0, typical_ms - 1000 * (time.perf_counter() - t0))
        self.job.estimate(sid, min(frac, to), left, to)


    def tagged(self, step: str, card: str | None = None) -> "StepTrace":
        """O `trace` da pesquisa com cada chamada marcada pela etapa (tokens e custo por etapa no Relatório)."""
        return StepTrace(self.trace, step, getattr(self.job, "prompts", None), card)

"""API do DeepResearch (porta 8020). Orquestra o MainServer (porta 8000)."""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import re
import threading
from collections.abc import Iterable
from typing import Annotated, Any, Literal

from fastapi import FastAPI, HTTPException, Path, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import AfterValidator, BaseModel, Field, create_model

from . import __version__, mainserver as ms
from . import pipeline, schema, speller
from .casing import normalize_term
from .config import (AI_ROLES, BOT_ENABLED, TEC_ENABLED, DEFAULTS, PAPEIS, TABS_PADRAO, EFFORTS, MAINSERVER_URL, MAX_QUERY_LENGTH,
                     MODEL_EFFORTS, MODELS, PRICES, PRICES_CHECKED, REPORTS_DIR, USD_BRL, effort_ok, role_model)
from .interpret import MAX_CONCEPTS, MAX_QUESTION_CONCEPTS
from .research_store import MissingResearch, RevisionConflict, generation_lock, lock as _lock
from .storage import replace_atomic  # noqa: F401 — mantido para compatibilidade com rotas extraídas e testes

# o termo de cada pedido: todo em maiúsculas, a sigla fica e o resto vai para minúsculas (casing.py)
Term = Annotated[str, AfterValidator(normalize_term)]
# as abas que o Ajuste «Abas» marca (cards.ABAS_ESCOLHA)
Aba = Literal["mapa", "caderno", "neo", "terminologia", "verbetes", "pensatas", "grafo", "taxonomia"]

logging.basicConfig(level=logging.INFO, format="%(levelname)s:%(name)s:%(message)s")
log = logging.getLogger("deepresearch")

def _warm_vocab() -> None:
    """1.5.000: o vocabulário do corpus (a família pelo radical da porteira) carrega em segundo plano ao subir, para a
    primeira porteira não esperar (~10 s). Sem o MainServer, nada: a família fica só com o tesauro."""
    def warm() -> None:
        try:
            from . import contagens

            contagens.warm_vocab()
        except Exception:  # noqa: BLE001
            log.info("Vocabulário do corpus não carregado na subida (MainServer fora do ar?)")

    threading.Thread(target=warm, name="warm-vocab", daemon=True).start()


@contextlib.asynccontextmanager
async def _lifespan(_app: FastAPI):
    recovered = pipeline.recover_interrupted_jobs()
    if recovered:
        log.info("Checkpoints interrompidos recuperados na subida: %d", recovered)
    _warm_vocab()
    # 1.5.034: os .json soltos do cache antigo do LLM vão de uma vez para o SQLite, em segundo plano
    threading.Thread(target=ms.migrate_legacy_cache, name="llm-cache-migrate", daemon=True).start()
    yield


app = FastAPI(title="DeepResearch", version=__version__, lifespan=_lifespan)

# Só a própria máquina: o backend inicia pesquisas (gasta IA), apaga e abre arquivos. Uma página de outro
# site aberta no navegador não pode chamá-lo — nem com requisições "simples", que o CORS não bloqueia.
_LOCAL_ORIGIN = r"https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?"
app.add_middleware(
    CORSMiddleware, allow_origin_regex=_LOCAL_ORIGIN, allow_methods=["*"], allow_headers=["*"], allow_credentials=True
)


# Host próprio: barra o "DNS rebinding" (site externo apontando seu domínio para 127.0.0.1), cujos GETs
# do mesmo site nem enviam Origin. "testserver" é o host do TestClient.
_LOCAL_HOST = r"(localhost|127\.0\.0\.1|\[::1\]|testserver)(:\d+)?"


@app.middleware("http")
async def local_only(request: Request, call_next):
    origin = request.headers.get("origin")
    if origin and not re.fullmatch(_LOCAL_ORIGIN, origin):
        return JSONResponse({"detail": "Origem não permitida."}, status_code=403)
    if not re.fullmatch(_LOCAL_HOST, request.headers.get("host", ""), re.I):
        return JSONResponse({"detail": "Host não permitido."}, status_code=403)
    return await call_next(request)


if BOT_ENABLED:
    from .bot.ontology import ingest_after_done as _ingest_ontology
    from .bot.routes import router as _bot_router

    app.include_router(_bot_router)
    pipeline.AFTER_DONE.append(_ingest_ontology)

if TEC_ENABLED:
    from .tec import ingest_after_done as _ingest_tec, router as _tec_router

    app.include_router(_tec_router)
    pipeline.AFTER_DONE.append(_ingest_tec)


# Id de pesquisa validado na rota: nada de "..\" chegando a caminhos de arquivo.
JobId = Annotated[str, Path(pattern=pipeline.JOB_ID_PATTERN)]

DOCX_STALE = ".docx_desatualizado"  # marca: o Word estava aberto quando o grafo mudou
DOCX_LOCKED = "O relatório está aberto no Word; feche-o para que seja atualizado (o grafo já foi salvo)."
def _saved_for_update(job_id: str) -> dict[str, Any]:
    data = pipeline.read_snapshot(job_id)
    if not schema.atual(data) or data.get("status") != "done" or job_id in pipeline.JOBS:
        raise HTTPException(404, "Pesquisa concluída não encontrada.")
    return data


def _save_revision(job_id: str, data: dict[str, Any], *, expected: int | None = None) -> None:
    try:
        pipeline.research_store().save(job_id, data, expected=expected)
    except MissingResearch:
        raise HTTPException(404, "Pesquisa removida durante a atualização.") from None
    except RevisionConflict:
        raise HTTPException(409, "A pesquisa mudou durante a geração. Atualize e tente novamente.") from None


def _refresh_outputs(job_id: str, data: dict[str, Any], graph: dict[str, Any] | None = None, *,
                     reload: bool = False) -> bool:
    """Regera a imagem do grafo (se dado) e o .docx, uma gravação por vez em cada pesquisa.
    `reload`: relê a pesquisa do disco dentro do lock (para quem segurou `data` por muito tempo e não
    pode desfazer o que outra rota gravou nesse intervalo).
    Devolve False se o Word estiver com o .docx aberto: fica a marca, e o próximo download ou
    "Abrir no Word" tenta de novo."""
    from .graph_image import render_graph_png
    from .report_docx import build_report

    out = REPORTS_DIR / job_id
    with _lock(job_id):
        if reload:
            current = pipeline.read_snapshot(job_id)
            if current is None:
                return False
            data = current
        if graph is not None:
            current_graph = out / "graph.json"
            if reload and current_graph.is_file():
                graph = json.loads(current_graph.read_text(encoding="utf-8"))
            render_graph_png(graph, out / "graph.png")
        name = (data.get("result") or {}).get("docx")
        if not name:
            return True
        try:
            build_report(data, out / name)
        except PermissionError:
            log.warning("Relatório %s aberto no Word; atualização adiada", job_id)
            (out / DOCX_STALE).touch()
            return False
        (out / DOCX_STALE).unlink(missing_ok=True)
        return True


def _docx_ready(job_id: str) -> bool:
    """Antes de entregar o .docx, aplica uma atualização que ficou pendente. False se ainda bloqueado."""
    if not (REPORTS_DIR / job_id / DOCX_STALE).exists():
        return True
    data = pipeline.load_saved(job_id)
    return bool(data) and _refresh_outputs(job_id, data, reload=True)


class QuestionScope(BaseModel):
    alvos: list[str] = Field(default_factory=list, max_length=MAX_QUESTION_CONCEPTS)
    omitidos: list[str] = Field(default_factory=list)


class QueryPlan(BaseModel):
    tipo: Literal["conceito", "relacao", "contraponto", "area", "contexto", "pergunta"]
    conceitos: list[str] = Field(min_length=1, max_length=MAX_CONCEPTS)
    moldura: str = Field(default="", max_length=60)
    sentido: str = Field(default="", max_length=200)
    recorte: str = Field(default="", max_length=120)
    intencao: str = Field(default="", max_length=300)
    perguntas: list[str] = Field(default_factory=list, max_length=6)
    escopos: dict[str, QuestionScope] = Field(default_factory=dict, max_length=6)
    alvosOmitidos: list[str] = Field(default_factory=list)
    perguntasOmitidas: list[str] = Field(default_factory=list)
    termos_foco: list[str] = Field(default_factory=list, max_length=10)
    term: str = Field(default="", max_length=300)
    mode: Literal["single", "relation"] = "single"


# Ajustes › Modelos e esforços: um campo de texto por modelo e por esforço de cada papel de IA, gerados de
# config.AI_ROLES (um papel novo = uma linha lá e o padrão em DEFAULTS); a validação é a de _check_roles
_AIRoleFields = create_model("_AIRoleFields", **{k: (str, DEFAULTS[k]) for pair in AI_ROLES.values() for k in pair})


class ConceptField(BaseModel):
    """Um conceito como a porteira o confirmou: o termo, a acepção, os termos de apoio (sinônimos e vizinhos que
    ficaram) e os que a pessoa ou a triagem deixaram fora."""
    termo: str = Field(min_length=1, max_length=200)
    acepcao: str = Field(default="", max_length=600)
    apoio: list[str] = Field(default_factory=list, max_length=40)
    fora: list[str] = Field(default_factory=list, max_length=120)


class ResearchRequest(_AIRoleFields):
    researchMode: Literal["deep", "corpus"] = "deep"
    earlyCore: bool = DEFAULTS["earlyCore"]
    adaptiveDecisions: bool = DEFAULTS["adaptiveDecisions"]
    term: Term = Field(min_length=1, max_length=MAX_QUERY_LENGTH)
    lexicalQuery: str | None = Field(default=None, max_length=250)
    lexicalPerSource: int = Field(default=DEFAULTS["lexicalPerSource"], ge=1, le=200)
    semanticMinScore: float = Field(default=DEFAULTS["semanticMinScore"], ge=0.0, le=1.0)
    semanticGlossaryContext: bool = DEFAULTS["semanticGlossaryContext"]
    asPhrase: bool = False  # porteira: a frase escolhida como um termo só (a pesquisa a lê como locução)
    searchType: Literal["lexical", "semantic", "hybrid"] = DEFAULTS["searchType"]
    lexicalMatch: Literal["auto", "all", "any", "phrase"] = DEFAULTS["lexicalMatch"]
    lexicalStem: bool = DEFAULTS["lexicalStem"]
    ordering: str = DEFAULTS["ordering"]
    displayOrder: str = "source"  # source | relevance
    sources: list[str] = Field(default_factory=lambda: list(DEFAULTS["sources"]), max_length=200)
    graphPrefetch: bool = DEFAULTS["graphPrefetch"]
    # Ajuste «Abas»: as abas produzidas além das essenciais (cards.ABAS_ESCOLHA)
    tabs: list[Aba] = Field(default_factory=lambda: list(TABS_PADRAO), max_length=20)
    showcaseTotal: int = Field(default=DEFAULTS["showcaseTotal"], ge=0, le=60)
    showcaseMode: Literal["canon", "independent"] = DEFAULTS["showcaseMode"]
    showcaseCut: int = Field(default=DEFAULTS["showcaseCut"], ge=0, le=10)
    encMode: Literal["wv", "authors", "all"] | None = None
    comparisonTables: bool = DEFAULTS["comparisonTables"]
    termScope: Literal["ask", "campo", "literal"] = DEFAULTS["termScope"]
    # campo semântico conferido na porteira: os sinônimos marcados (None = a pesquisa os pede à IA) e as formas
    # desmarcadas (de qualquer origem), que ficam fora da busca
    fieldForms: list[str] | None = Field(default=None, max_length=30)
    fieldOff: list[str] | None = Field(default=None, max_length=120)
    # 1.4.149: a Família que a porteira mostrou (a Família da tela de resumo e das órbitas), da mais frequente à
    # menos; com a ideia, é ela a camada Família do funil (None = a pesquisa a tira do Thesaurus, como antes)
    familyForms: list[str] | None = Field(default=None, max_length=120)
    familyMax: int = Field(default=DEFAULTS["familyMax"], ge=1, le=40)
    # 1.5.037 (ADR 0003, etapa 4): o campo de cada conceito confirmado na porteira (relação, «cada conceito»); o
    # conceito que não vem aqui passa pela triagem na própria pesquisa
    concepts: list[ConceptField] | None = Field(default=None, max_length=8)
    glossaryMode: Literal["off", "canonical", "full"] = DEFAULTS["glossaryMode"]
    aiPool: int = Field(default=DEFAULTS["aiPool"], ge=30, le=5000)
    aiTotal: int = Field(default=DEFAULTS["aiTotal"], ge=100, le=30000)
    aiCanon: int = Field(default=DEFAULTS["aiCanon"], ge=10, le=2000)
    aiCanonCut: int = Field(default=DEFAULTS["aiCanonCut"], ge=1, le=10)
    compItems: int = Field(default=DEFAULTS["compItems"], ge=4, le=30)
    interdisciplinar: bool = DEFAULTS["interdisciplinar"]
    interWebSearch: bool = DEFAULTS["interWebSearch"]
    llmCache: bool = DEFAULTS["llmCache"]
    blocosConferencia: bool = DEFAULTS["blocosConferencia"]
    # ADR 0004: os cards da aba Compreensão escolhidos nos Ajustes; vazio = todos (planejador)
    cardsBlocos: list[str] = Field(default_factory=lambda: ["nenhum"], max_length=20)
    thesaurusRelated: int = Field(default=DEFAULTS["thesaurusRelated"], ge=10, le=200)
    # a acepção do termo confirmada na porteira (acepcao.py; 1.4.211) e as outras, que os cards deixam de fora
    acepcao: str = Field(default="", max_length=600)
    acepcaoOutras: list[str] = Field(default_factory=list, max_length=4)
    # explicação/nuance opcional informada pelo usuário na porteira (orienta triagem, semântica e cards)
    userSense: str = Field(default="", max_length=600)
    multiMode: Literal["single", "each", "relation"] = "single"  # consulta com vários conceitos: ver pipeline
    porteiraMode: Literal["off", "grafia", "variantes", "auto"] = DEFAULTS["porteiraMode"]  # «auto» (antigo) = variantes
    corpusExpandView: Literal["unified", "separated"] = DEFAULTS["corpusExpandView"]
    # o que a porteira recebeu e por que mudou (card «Termos da pesquisa»); None = o termo seguiu como digitado
    porteiraTyped: str | None = Field(default=None, max_length=MAX_QUERY_LENGTH)
    porteiraReason: str | None = Field(default=None, max_length=300)
    # a leitura da consulta confirmada na porteira (interpret.plan): o que estudar, além dos conceitos buscados
    queryPlan: QueryPlan | None = None


@app.get("/api/health")
def health() -> dict[str, Any]:
    try:
        upstream = ms.health()
        ok = True
    except Exception as exc:  # noqa: BLE001
        upstream, ok = {"error": str(exc)}, False
    return {
        "ok": True,
        "version": __version__,
        "mainServer": {"url": MAINSERVER_URL, "ok": ok, **upstream},
        "runtime": {"pipeline": pipeline.runtime_snapshot(), "mainserver": ms.telemetry_snapshot()},
    }


@app.get("/api/arranjos")
def arranjos_decl() -> dict[str, Any]:
    """Os cards como receitas de blocos e os arranjos (ADR 0004, fase 5)."""
    from . import arranjos

    return arranjos.declaracao()


@app.get("/api/metrics")
def metrics() -> dict[str, Any]:
    """Telemetria operacional em tempo real (filas, semáforos, latências P50/P95, caches e hedges)."""
    return {
        "ok": True,
        "pipeline": pipeline.runtime_snapshot(),
        "mainserver": ms.telemetry_snapshot(),
    }


@app.get("/api/options")
def options() -> dict[str, Any]:
    try:
        sources = [
            {"indexId": s["indexId"], "code": s["id"], "label": pipeline._pretty_label(s["label"]),
             "records": s.get("recordCount")}
            for s in ms.lexical_sources()
        ]
    except Exception:  # noqa: BLE001
        log.warning("Obras do MainServer indisponíveis", exc_info=True)
        sources = []
    return {"defaults": DEFAULTS, "models": MODELS, "efforts": EFFORTS, "modelEfforts": MODEL_EFFORTS, "sources": sources,
            "prices": {"models": PRICES, "checked": PRICES_CHECKED, "usdBrl": USD_BRL},
            "features": {"bot": BOT_ENABLED, "tec": TEC_ENABLED},
            "settingsKeys": sorted(ResearchRequest.model_fields)}  # o que a pesquisa aceita (scripts/benchmark.py)


from .routes_corpus import (  # noqa: E402, F401
    ClusterBuildRequest,
    ClusterConfigRequest,
    ThesaurusParagraphs,
    _form_display,
    _spelled,
    build_router as _build_corpus_router,
)

app.include_router(_build_corpus_router())


class CheckTermRequest(BaseModel):
    term: Term = Field(min_length=1, max_length=MAX_QUERY_LENGTH)
    porteiraMode: Literal["grafia", "variantes", "auto"] = DEFAULTS["porteiraMode"]  # «auto» (antigo) = variantes
    sources: list[str] = Field(default_factory=list, max_length=200)  # contagens nas obras selecionadas
    familyMax: int = Field(default=DEFAULTS["familyMax"], ge=1, le=40)
    glossaryMode: Literal["off", "canonical", "full"] = DEFAULTS["glossaryMode"]
    interpret: bool = True  # a IA lê o que a consulta pede (`plan` na resposta)
    model: str = DEFAULTS["model"]  # leitura curta e corretor
    effort: str = DEFAULTS["effort"]
    reasoningModel: str = DEFAULTS["reasoningModel"]
    dossieEffort: str = DEFAULTS["dossieEffort"]
    llmCache: bool = DEFAULTS["llmCache"]


def _decisions_cache(on: bool):
    """O Ajuste «Respostas em cache» também nas perguntas à Decisions deste pedido (fora de uma pesquisa)."""
    return ms.cache_decisions("use" if on else "refresh")


@app.post("/api/check-term")
def check_term(payload: CheckTermRequest) -> dict[str, Any]:
    """Porteira ortográfica: devolve o termo corrigido (ou o mesmo, se já estava certo) e, em `glossary`,
    as opções quando o glossário conhece o termo sob outra forma (o usuário escolhe)."""
    settings = payload.model_dump()
    roles = ("corretor",) if payload.porteiraMode == "grafia" else ("leitura", "leitura_pergunta", "corretor")
    _check_roles(settings, roles)
    with _decisions_cache(payload.llmCache):
        return speller.check_with_glossary(payload.term, payload.glossaryMode, porteira=payload.porteiraMode,
                                           sources=payload.sources, interpret_query=payload.interpret,
                                           st=settings)


class CorpusMatchRequest(BaseModel):
    term: Term = Field(min_length=1, max_length=300)
    sources: list[str] = Field(default_factory=list, max_length=200)
    model: str = DEFAULTS["model"]  # o nível «rápido»: a 1ª conferência
    effort: str = DEFAULTS["effort"]
    reasoningModel: str = DEFAULTS["reasoningModel"]  # o nível «raciocínio»: a 2ª, se a 1ª não achou nada nas obras
    useAi: bool = True


def _check_models(pairs: list[tuple[str, str]]) -> None:
    """400 se algum modelo não existe ou não aceita o esforço pedido (config.MODEL_EFFORTS)."""
    for model, effort in pairs:
        if model not in MODELS:
            raise HTTPException(400, f"Modelo inválido. Use: {', '.join(MODELS)}")
        if not effort_ok(model, effort):
            raise HTTPException(400, f"Esforço de raciocínio inválido para {model}: {effort}.")


def _check_roles(st: dict[str, Any], roles: Iterable[str] = PAPEIS) -> None:
    """400 se o modelo ou o esforço do nível de algum papel de IA (config.PAPEIS → AI_ROLES) for inválido."""
    levels = {AI_ROLES[PAPEIS[r][0]] for r in roles}
    _check_models([(st.get(mk) or DEFAULTS[mk], st.get(ek) or DEFAULTS[ek]) for mk, ek in levels])


@app.post("/api/corpus-match")
def corpus_match(payload: CorpusMatchRequest) -> dict[str, Any]:
    """Porteira: o termo não aparece nas obras; as formas literais do corpus que lhe correspondem (variações sem
    IA e, com `useAi`, a IA com busca nos arquivos), cada uma com os parágrafos nas obras e no corpus."""
    st = payload.model_dump()
    _check_roles(st, ("conferencia", "conferencia2"))
    model, effort = role_model(st, "conferencia")
    return speller.corpus_match(payload.term, payload.sources, model, payload.useAi, effort,
                                role_model(st, "conferencia2"))


# Rotas de corpus/clusters/glossário montadas via `routes_corpus.py`.


class PreviewRequest(BaseModel):
    terms: list[str] = Field(min_length=1, max_length=6)
    sources: list[str] = Field(default_factory=list, max_length=200)
    lexicalStem: bool = DEFAULTS["lexicalStem"]
    lexicalMatch: Literal["auto", "all", "any", "phrase"] = DEFAULTS["lexicalMatch"]


@app.post("/api/search-preview")
def search_preview(payload: PreviewRequest) -> dict[str, Any]:
    """Porteira: para cada termo, a consulta léxica efetiva, as formas que o tesauro soma a ela (`forms`)
    e as que o funil lê a mais (`funnel`), com os Ajustes atuais. Só o tesauro local: sem IA."""
    from .research import thesaurus_funnel_forms
    from .steps import lexical_query

    st = payload.model_dump()
    items = []
    for raw in payload.terms:
        t = raw.strip()[:200]
        if not t:
            continue
        q, forms = lexical_query(t, t, st)
        funnel = thesaurus_funnel_forms(t, payload.sources)
        items.append({"term": t, "query": q, "forms": forms, "funnel": [f for f in funnel if f not in forms]})
    return {"items": items}


class FieldRequest(BaseModel):
    term: Term = Field(min_length=1, max_length=200)
    sources: list[str] = Field(default_factory=list, max_length=200)
    llmCache: bool = True
    ai: bool = True  # False: só o Thesaurus (rápido); a porteira pede os sinônimos da IA à parte
    chooseSense: bool = False
    sense: str = Field(default="", max_length=600)
    model: str = DEFAULTS["model"]  # o nível «rápido» (os sinônimos do conceito)
    effort: str = DEFAULTS["effort"]


@app.post("/api/term-field")
def term_field(payload: FieldRequest) -> dict[str, Any]:
    """Porteira, «a ideia»: o campo semântico do termo, para marcar e desmarcar antes da pesquisa: as formas do
    Thesaurus (núcleo, família, vizinhança) e os sinônimos de mesmo sentido que a IA sugere, cada um contado nas
    obras. Os sinônimos vêm de uma chamada à LLM (o modelo do papel «conferencia», com a busca nos arquivos)."""
    from . import rare

    _check_roles(payload.model_dump(), ("raro",))
    with _decisions_cache(payload.llmCache):
        return _spelled(rare.field_preview(payload.term.strip(), payload.sources,
                                           cache="use" if payload.llmCache else "refresh", ai=payload.ai,
                                           st=payload.model_dump()))


@app.post("/api/research")
def create(payload: ResearchRequest) -> dict[str, Any]:
    settings = payload.model_dump()
    if payload.researchMode == "deep":
        _check_roles(settings)
    elif "ordering" not in payload.model_fields_set:
        settings.pop("ordering")
    job = pipeline.start_job(payload.term, settings)
    return job.snapshot(full=False)


@app.get("/api/research")
def history() -> dict[str, Any]:
    return {"items": pipeline.list_history()}


@app.get("/api/research/{job_id}")
def get(job_id: JobId) -> dict[str, Any]:
    data = pipeline.load_saved(job_id)
    if not data:
        saved = pipeline.read_snapshot(job_id)
        if schema.legado(saved):
            archive = schema.leitura_legada(saved)
            archive["archive"]["docx"] = pipeline.docx_path(job_id) is not None
            return archive
        raise HTTPException(404, "Pesquisa não encontrada.")
    if isinstance(data.get("result"), dict):
        # a grafia de exibição das formas coladas, lida da tabela do tesauro a cada abertura: as pesquisas antigas
        # (sem ela, de antes da 1.4.137) e as gravadas antes de uma correção da tabela (1.4.191: as de 3 e 4 partes)
        res = data["result"]
        res["formDisplay"] = {**(res.get("formDisplay") or {}), **_form_display(res)}
    return data


@app.get("/api/research/{job_id}/archive")
def download_archive(job_id: JobId) -> FileResponse:
    if not schema.legado(pipeline.read_snapshot(job_id)):
        raise HTTPException(404, "Pesquisa arquivada não encontrada.")
    return FileResponse(pipeline.REPORTS_DIR / job_id / "result.json", filename=f"pesquisa-{job_id}.json",
                        media_type="application/json")


@app.get("/api/research/{job_id}/prompts")
def prompts_get(job_id: JobId, step: str, part: str = "") -> dict[str, Any]:
    """Verso do card: os pedidos inteiros enviados à LLM numa etapa (vírgulas: várias) e, na consulta «A e B», num
    conceito."""
    rows = pipeline.load_prompts(job_id, step, part)
    if rows is None:
        raise HTTPException(404, "Pesquisa não encontrada.")
    return {"prompts": rows}


@app.delete("/api/history")
def clear_history() -> dict[str, Any]:
    """Apaga todas as pesquisas salvas (as em andamento ficam)."""
    out = pipeline.delete_all_saved()
    if BOT_ENABLED and out.get("deleted"):
        try:
            from .bot import ontology

            ontology.clear_all()
        except Exception:  # noqa: BLE001
            log.warning("Ontologia Viva: falha ao limpar após apagar histórico", exc_info=True)
    if TEC_ENABLED and out.get("deleted"):
        try:
            from .tec import clear_all as _clear_tec

            _clear_tec()
        except Exception:  # noqa: BLE001
            log.warning("Catálogo TEC: falha ao limpar após apagar histórico", exc_info=True)
    return out


@app.delete("/api/research/{job_id}")
def delete(job_id: JobId) -> dict[str, Any]:
    job = pipeline.JOBS.get(job_id)
    if job and job.status == "running":
        job.cancelled = True
        return {"ok": True, "cancelled": True}
    with _lock(job_id):
        ok = pipeline.delete_saved(job_id)
    if ok and BOT_ENABLED:
        try:
            from .bot import ontology

            ontology.remove_research(job_id)
        except Exception:  # noqa: BLE001
            log.warning("Ontologia Viva: falha ao remover %s", job_id, exc_info=True)
    if ok and TEC_ENABLED:
        try:
            from .tec import remove_research as _remove_tec

            _remove_tec(job_id)
        except Exception:  # noqa: BLE001
            log.warning("Catálogo TEC: falha ao remover %s", job_id, exc_info=True)
    return {"ok": ok}


@app.post("/api/research/{job_id}/cancel")
def cancel(job_id: JobId) -> dict[str, Any]:
    job = pipeline.JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Pesquisa não está em execução.")
    job.cancelled = True
    return {"ok": True}


@app.get("/api/research/{job_id}/events")
async def events(job_id: JobId) -> StreamingResponse:
    job = pipeline.JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Pesquisa não está em execução.")

    async def stream():
        version = -1
        result_version = -1
        while True:
            current, rv, status = job.event_state()
            if current != version or status != "running":
                need_result = rv != result_version or status != "running"
                version = current
                if need_result:
                    delta_keys = job.delta_keys_since(result_version) if status == "running" and result_version >= 0 else None
                    result_version = rv
                    if delta_keys:
                        yield f"event: delta\ndata: {job.delta_json(delta_keys)}\n\n"
                    else:
                        yield f"data: {job.snapshot_json(full=True)}\n\n"
                else:
                    yield f"event: steps\ndata: {job.snapshot_json(full=False)}\n\n"
                if status != "running":
                    break
            else:
                yield ": ping\n\n"
            await asyncio.to_thread(job.wait_change, version, 10.0)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/research/{job_id}/docx")
def download(job_id: JobId) -> FileResponse:
    path = pipeline.docx_path(job_id)
    if not path:
        raise HTTPException(404, "Relatório ainda não gerado.")
    _docx_ready(job_id)  # se o Word ainda o tiver aberto, entrega a versão anterior
    from .megacons import file_name

    from .report_docx import caderno_megacons
    megacons = caderno_megacons(pipeline.load_saved(job_id) or {})
    return FileResponse(
        path,
        filename=file_name(path.name) if megacons else path.name,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


@app.post("/api/research/{job_id}/docx/rebuild")
def rebuild(job_id: JobId) -> dict[str, Any]:
    """Regera o .docx a partir do resultado salvo (útil após ajustar o template)."""
    data = pipeline.load_saved(job_id)
    if not data or data.get("status") != "done" or not (data.get("result") or {}).get("docx"):
        raise HTTPException(404, "Pesquisa concluída não encontrada.")
    if not _refresh_outputs(job_id, data, reload=True):
        raise HTTPException(409, DOCX_LOCKED)
    return {"ok": True, "docx": data["result"]["docx"]}


class BlocosRequest(BaseModel):
    term: str = Field(min_length=1, max_length=200)
    blocos: list[str] = Field(min_length=1, max_length=40)


@app.post("/api/research/{job_id}/blocos")
def blocos_gerar(job_id: JobId, payload: BlocosRequest) -> dict[str, Any]:
    """ADR 0004, fase 6c: redige sob demanda os blocos pedidos de um conceito, com a ficha do trecho guardada na
    pesquisa, e refaz a síntese dos cards que os usam. Grava na pesquisa e devolve os blocos e as sínteses dele."""
    from . import arranjos
    from .catalogo import POR_ID

    ids = [b for b in dict.fromkeys(payload.blocos) if b in POR_ID]
    if not ids:
        raise HTTPException(400, "Nenhum bloco do catálogo.")
    with generation_lock(job_id):
        with _lock(job_id):
            data = _saved_for_update(job_id)
            revision = int(data.get("revision") or 0)
        st = data.get("settings") or {}
        try:
            with _decisions_cache(st.get("llmCache", True)), ms.attempt_scope(lambda row: pipeline.record_attempt(job_id, row)):
                reg = arranjos.gerar(data, payload.term, ids)
        except arranjos.SemFicha:
            raise HTTPException(409, "Esta pesquisa não guardou a ficha do trecho deste conceito: refaça a pesquisa.") from None
        res = data["result"]
        novos = arranjos.citacoes_novas(res, payload.term)
        res.setdefault("citations", []).extend(novos)
        with _lock(job_id):
            _save_revision(job_id, data, expected=revision)
            if res.get("docx"):
                (REPORTS_DIR / job_id / DOCX_STALE).touch()
    if BOT_ENABLED:
        try:
            _ingest_ontology(job_id)
        except Exception:  # noqa: BLE001
            log.warning("Ontologia Viva: falha ao reindexar após gerar blocos em %s", job_id, exc_info=True)
    if TEC_ENABLED:
        _ingest_tec(job_id)
    if res.get("docx"):
        try:
            _refresh_outputs(job_id, data, reload=True)
        except Exception:  # noqa: BLE001 — o resultado já foi salvo; o próximo download tenta de novo
            log.warning("Falha ao atualizar o Caderno após gerar blocos", exc_info=True)
    return {"term": payload.term, "blocos": res["blocos"][payload.term],
            "sinteses": (res.get("sinteses") or {}).get(payload.term) or {}, "registro": reg, "citations": novos,
            "llm": res.get("llm"), **({"focus": res["focus"]} if res.get("focus") else {})}


from .routes_caderno import CadernoRequest, InventarioRequest, build_router as _build_caderno_router  # noqa: E402, F401

app.include_router(_build_caderno_router(
    generation_lock=generation_lock,
    file_lock=_lock,
    saved_for_update=_saved_for_update,
    save_revision=_save_revision,
    refresh_outputs=_refresh_outputs,
    docx_stale_name=DOCX_STALE,
))


from .routes_template import (  # noqa: E402, F401
    TEMPLATE_MAX,
    TEMPLATE_STYLES,
    TemplateKind,
    _custom_template,
    _publish_template,
    _template_info,
    _template_lock,
    _template_name,
    build_router as _build_template_router,
)

app.include_router(_build_template_router(docx_ready=_docx_ready))

from .routes_graph import (  # noqa: E402, F401
    ExpandRequest,
    GraphSaveRequest,
    _NODE_KEYS,
    _graph_file,
    build_router as _build_graph_router,
)

_graph_router, _prefetch_graph, _graph_saver = _build_graph_router(
    file_lock=_lock,
    saved_for_update=_saved_for_update,
    save_revision=_save_revision,
    refresh_outputs=_refresh_outputs,
    decisions_cache=_decisions_cache,
    docx_stale_name=DOCX_STALE,
)
app.include_router(_graph_router)
pipeline.AFTER_DONE.append(_prefetch_graph)

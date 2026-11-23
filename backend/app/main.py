"""API do DeepResearch (porta 8020). Orquestra o MainServer (porta 8000)."""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import logging
import re
import threading
from collections.abc import Iterable
from typing import Annotated, Any, Literal

from fastapi import FastAPI, HTTPException, Path, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from pydantic import AfterValidator, BaseModel, Field, create_model
from starlette.concurrency import run_in_threadpool

from . import __version__, mainserver as ms
from . import cards as cards_mod, pipeline, schema, speller
from .casing import normalize_term
from .config import (AI_ROLES, BOT_ENABLED, DEFAULTS, PAPEIS, TABS_PADRAO, EFFORTS, MAINSERVER_URL, MAX_QUERY_LENGTH,
                     MODEL_EFFORTS, MODELS, PRICES, PRICES_CHECKED, REPORTS_DIR, USD_BRL, effort_ok, role_model)
from .interpret import MAX_CONCEPTS, MAX_QUESTION_CONCEPTS
from .research_store import MissingResearch, RevisionConflict, generation_lock, lock as _lock
from .storage import replace_atomic, temp_beside, write_json_atomic

# o termo de cada pedido: todo em maiúsculas, a sigla fica e o resto vai para minúsculas (casing.py)
Term = Annotated[str, AfterValidator(normalize_term)]
# as abas que o Ajuste «Abas» marca (cards.ABAS_ESCOLHA)
Aba = Literal["mapa", "caderno", "neo", "terminologia", "verbetes", "pensatas", "grafo"]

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
    acepcao: str = Field(default="", max_length=300)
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
    cardsBlocos: list[str] = Field(default_factory=list, max_length=20)
    thesaurusRelated: int = Field(default=DEFAULTS["thesaurusRelated"], ge=10, le=200)
    # a acepção do termo confirmada na porteira (acepcao.py; 1.4.211) e as outras, que os cards deixam de fora
    acepcao: str = Field(default="", max_length=300)
    acepcaoOutras: list[str] = Field(default_factory=list, max_length=4)
    multiMode: Literal["single", "each", "relation"] = "single"  # consulta com vários conceitos: ver pipeline
    porteiraMode: Literal["grafia", "variantes", "auto"] = DEFAULTS["porteiraMode"]  # «auto» (antigo) = variantes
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
            "features": {"bot": BOT_ENABLED},
            "settingsKeys": sorted(ResearchRequest.model_fields)}  # o que a pesquisa aceita (scripts/benchmark.py)


def _form_display(data: Any) -> dict[str, str]:
    """{forma: grafia exibida} das formas que o vocabulário do MainServer colou (thesaurus/hyphen.py)."""
    from .thesaurus import hyphen

    try:
        return hyphen.display_map(data)
    except Exception:  # noqa: BLE001  (sem a tabela, as formas aparecem como vieram)
        log.warning("Grafias de exibição indisponíveis", exc_info=True)
        return {}


def _spelled(data: Any) -> Any:
    if isinstance(data, dict):  # as grafias que a resposta já trouxe (a porteira: os acentos) ficam, somadas às da tabela
        data["formDisplay"] = {**(data.get("formDisplay") or {}), **_form_display(data)}
    return data


@app.get("/api/thesaurus")
def thesaurus_lookup(term: str, sources: str = "") -> dict[str, Any]:
    """Formas do tesauro para um termo (agrupadas por tipo), geradas por scripts/build_thesaurus.py.
    `sources`: obras (indexId separados por vírgula); só valem as formas que ocorrem nelas."""
    from .thesaurus import service

    try:
        return _spelled(service.lookup(term[:300], [s for s in sources.split(",")[:40] if s.strip()]))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Contagem por obra indisponível: {exc}") from exc


@app.get("/api/family")
def lexical_family(term: str, sources: str = "") -> dict[str, Any]:
    """Família léxica do termo (aba Família Léxica): radical, prefixos, sufixos, linhagem, locuções e o mapa por obra."""
    from . import family

    try:
        return family.build(term[:300], [s for s in sources.split(",")[:40] if s.strip()])
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Família léxica indisponível: {exc}") from exc


class ThesaurusParagraphs(BaseModel):
    forms: list[str] = Field(min_length=1, max_length=80)
    withForms: list[str] = Field(default_factory=list, max_length=80)
    alsoForms: list[str] = Field(default_factory=list, max_length=80)  # e também alguma destas (o par de uma relação)
    limit: int = Field(default=30, ge=1, le=100)
    sourceIds: list[str] = Field(default_factory=list, max_length=40)  # vazio = corpus inteiro


@app.post("/api/thesaurus/paragraphs")
def thesaurus_paragraphs(payload: ThesaurusParagraphs) -> dict[str, Any]:
    """Parágrafos do corpus com as formas escolhidas (e, opcionalmente, também com as formas de outro termo)."""
    from .thesaurus import service

    try:
        return service.paragraphs([f[:100] for f in payload.forms], [f[:100] for f in payload.withForms], payload.limit,
                                   [s[:40] for s in payload.sourceIds], [f[:100] for f in payload.alsoForms])
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Busca indisponível: {exc}") from exc


@app.get("/api/thesaurus/expand")
def thesaurus_expand(q: str, related: bool = False, sources: str = "", limit: int = DEFAULTS["thesaurusRelated"]) -> dict[str, Any]:
    """Expansão de uma consulta: conceitos, tipo e formas por camada (com peso); `related` calcula o mapa de relações."""
    from .thesaurus import service

    try:
        return _spelled(service.expand(q[:300], related, [s for s in sources.split(",")[:40] if s.strip()],
                                       max(10, min(limit, 200))))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Mapa de relações indisponível: {exc}") from exc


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


def _decisions_cache(on: bool) -> None:
    """O Ajuste «Respostas em cache» também nas perguntas à Decisions deste pedido (fora de uma pesquisa)."""
    ms.cache_decisions("use" if on else "refresh")


@app.post("/api/check-term")
def check_term(payload: CheckTermRequest) -> dict[str, Any]:
    """Porteira ortográfica: devolve o termo corrigido (ou o mesmo, se já estava certo) e, em `glossary`,
    as opções quando o glossário conhece o termo sob outra forma (o usuário escolhe)."""
    settings = payload.model_dump()
    roles = ("corretor",) if payload.porteiraMode == "grafia" else ("leitura", "leitura_pergunta", "corretor")
    _check_roles(settings, roles)
    _decisions_cache(payload.llmCache)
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
    """400 se algum modelo não existe ou não aceita o esforço pedido (o gpt-6.1-sol não aceita "none")."""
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


@app.get("/api/corpus-context")
def corpus_context(source: str, row: str, n: int = 5, extra: str = "") -> dict[str, Any]:
    """Painel de citações: o parágrafo citado e os vizinhos dele na obra (até 5 de cada lado, mais `extra` unidos)."""
    from . import corpus_context as cc

    extra_rows = [int(x) for x in extra.split(",") if x.strip().isdigit()] if extra else None
    try:
        return cc.context(source, row, n, extra=extra_rows)
    except ms.MainServerError as e:
        raise HTTPException(502, str(e)) from e


@app.get("/api/corpus/integridade")
def corpus_integridade(
    source: str, afterId: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=500)] = 200, researchId: str | None = None,
) -> dict[str, Any]:
    from . import corpus_context as cc
    from . import corpus_integrity
    from .config import SOURCE_EDITIONS

    try:
        lexical = next((r for r in ms.lexical_sources() if r.get("indexId") == source), None)
        if lexical is None:
            raise HTTPException(404, "Obra não encontrada no catálogo léxico.")
        vector = next((r for r in ms.semantic_indexes() if r.get("id") == source), None)
        rows = cc.integrity_sample(source, afterId, limit)
    except ms.MainServerError as exc:
        raise HTTPException(502, str(exc)) from exc
    snapshot = pipeline.load_saved(researchId) if researchId else None
    if researchId and not snapshot:
        raise HTTPException(404, "Pesquisa salva não encontrada.")
    saved = [c for c in ((snapshot or {}).get("result") or {}).get("citations") or [] if c.get("indexId") == source]
    edition = SOURCE_EDITIONS.get(source)
    return {
        **corpus_integrity.diagnosis({**lexical, "edition": edition[2] if edition else None}, vector, rows, saved),
        "nextAfterId": rows[-1].get("id") if len(rows) == limit else None,
    }


class ClusterConfigRequest(BaseModel):
    enabled: bool | None = None
    sources: list[str] | None = None
    useAi: bool | None = None
    aiMode: Literal["all", "hybrid", "heuristic"] | None = None
    prevMin: float | None = Field(default=None, ge=0.30, le=0.95)
    nextMin: float | None = Field(default=None, ge=0.30, le=0.95)
    maxPrevSteps: int | None = Field(default=None, ge=0, le=4)
    maxNextSteps: int | None = Field(default=None, ge=0, le=4)
    maxMergedChars: int | None = Field(default=None, ge=600, le=4000)
    listMaxItems: int | None = Field(default=None, ge=1, le=10)
    consolidateOverlaps: bool | None = None
    heuristicFallback: bool | None = None


class ClusterBuildRequest(BaseModel):
    sources: list[str] = Field(default_factory=list, max_length=30)
    rebuild: bool = True


@app.get("/api/clusters/status")
def clusters_status() -> dict[str, Any]:
    """Estado do mapa de continuidade entre parágrafos (aba Corpus)."""
    from . import clusters

    return clusters.builder.status()


@app.put("/api/clusters/config")
def clusters_config(payload: ClusterConfigRequest) -> dict[str, Any]:
    """Salva parâmetros e limites do construtor e da expansão de continuidade."""
    from . import clusters

    patch = {k: v for k, v in payload.model_dump().items() if v is not None}
    cfg = clusters.update_config(patch)
    return {"config": cfg}


@app.post("/api/clusters/build")
def clusters_build(payload: ClusterBuildRequest | None = None) -> dict[str, Any]:
    """Inicia em segundo plano a construção/reconstrução do mapa de continuidade a partir do MainServer."""
    from . import clusters

    req = payload or ClusterBuildRequest()
    return clusters.builder.start(req.sources or None, rebuild=req.rebuild)


@app.post("/api/clusters/cancel")
def clusters_cancel() -> dict[str, Any]:
    """Solicita cancelamento da construção do mapa em andamento (preserva obras já concluídas)."""
    from . import clusters

    return clusters.builder.cancel()


@app.get("/api/glossary/review")
def glossary_review() -> dict[str, Any]:
    """Definições do glossário que o corpus não sustentou nas pesquisas (para a curadoria)."""
    from . import glossary

    return {"items": glossary.review_list()}


@app.get("/api/glossary/review.csv")
def glossary_review_csv() -> Response:
    from . import glossary

    return Response(glossary.review_csv(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="revisao_glossario.csv"'})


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
    sense: str = Field(default="", max_length=300)
    model: str = DEFAULTS["model"]  # o nível «rápido» (os sinônimos do conceito)
    effort: str = DEFAULTS["effort"]


@app.post("/api/term-field")
def term_field(payload: FieldRequest) -> dict[str, Any]:
    """Porteira, «a ideia»: o campo semântico do termo, para marcar e desmarcar antes da pesquisa: as formas do
    Thesaurus (núcleo, família, vizinhança) e os sinônimos de mesmo sentido que a IA sugere, cada um contado nas
    obras. Os sinônimos vêm de uma chamada à LLM (gpt-6-luna com a busca nos arquivos)."""
    from . import rare

    _check_roles(payload.model_dump(), ("raro",))
    _decisions_cache(payload.llmCache)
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
                need_full = rv != result_version or status != "running"
                version = current
                if need_full:
                    result_version = rv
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
        _decisions_cache(st.get("llmCache", True))
        try:
            with ms.attempt_scope(lambda row: pipeline.record_attempt(job_id, row)):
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
    if res.get("docx"):
        try:
            _refresh_outputs(job_id, data, reload=True)
        except Exception:  # noqa: BLE001 — o resultado já foi salvo; o próximo download tenta de novo
            log.warning("Falha ao atualizar o Caderno após gerar blocos", exc_info=True)
    return {"term": payload.term, "blocos": res["blocos"][payload.term],
            "sinteses": (res.get("sinteses") or {}).get(payload.term) or {}, "registro": reg, "citations": novos,
            "llm": res.get("llm")}


class CadernoRequest(BaseModel):
    sections: list[str] = Field(max_length=400)
    # quantidade por seção no .docx («all» = todos); ausente = o padrão da seção
    counts: dict[str, Annotated[int, Field(ge=1, le=10000)] | Literal["all"]] = Field(default_factory=dict, max_length=400)
    # botão Megacons: o .docx sai no template MEGACONS, com as quantidades dele (megacons.py)
    megacons: bool = False


class InventarioRequest(BaseModel):
    term: str = Field(min_length=1, max_length=200)
    tec: bool = False


@app.post("/api/research/{job_id}/inventario/tecnicas")
def avancar_inventario(job_id: JobId, payload: InventarioRequest) -> dict[str, Any]:
    from .inventario import advance

    with generation_lock(job_id):
        with _lock(job_id):
            data = _saved_for_update(job_id)
            revision = int(data.get("revision") or 0)
        terms = {term for term, _ in schema.conceitos(data["result"], data["term"])}
        if payload.term not in terms:
            raise HTTPException(400, "Conceito ausente desta pesquisa.")
        st = data.get("settings") or {}
        _decisions_cache(st.get("llmCache", True))
        first = payload.term not in (data["result"].get("inventarios") or {})
        with ms.attempt_scope(lambda row: pipeline.record_attempt(job_id, row)):
            inventory, citations = advance(data, payload.term, tec=payload.tec)
        sections = (data.get("caderno") or {}).get("sections")
        if first and isinstance(sections, list) and not (data.get("caderno") or {}).get("megacons"):
            sections.append(f"inventario:tecnicas@{payload.term}")
        with _lock(job_id):
            _save_revision(job_id, data, expected=revision)
            if data["result"].get("docx"):
                (REPORTS_DIR / job_id / DOCX_STALE).touch()
    return {"inventory": inventory, "citations": citations}


@app.get("/api/research/{job_id}/comparar/{other_id}")
def comparar_pesquisas(job_id: JobId, other_id: JobId) -> dict[str, Any]:
    from .research_compare import compare

    before, after = pipeline.load_saved(job_id), pipeline.load_saved(other_id)
    if not before or not after or before.get("status") != "done" or after.get("status") != "done":
        raise HTTPException(404, "Duas pesquisas concluídas são necessárias.")
    try:
        return compare(before, after)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


@app.get("/api/research/{job_id}/caderno")
def caderno_get(job_id: JobId) -> dict[str, Any]:
    """Aba Caderno: as seções que esta pesquisa tem (na ordem padrão) e a escolha salva (ou o padrão)."""
    from .report_docx import caderno_megacons, catalog, initial_plan

    data = pipeline.load_saved(job_id)
    if not data or data.get("status") != "done":
        raise HTTPException(404, "Pesquisa concluída não encontrada.")
    items = catalog(data, REPORTS_DIR / job_id)
    saved = (data.get("caderno") or {}).get("sections")
    defaults = initial_plan(data, items)
    return {"catalog": items, "sections": saved if saved is not None else defaults, "defaultSections": defaults, "saved": saved is not None,
            "counts": (data.get("caderno") or {}).get("counts") or {},
            "megacons": caderno_megacons(data)}


@app.put("/api/research/{job_id}/caderno")
def caderno_put(job_id: JobId, payload: CadernoRequest) -> dict[str, Any]:
    """Grava a escolha e a ordem das seções e regera o .docx com elas."""
    data = pipeline.load_saved(job_id)
    if not data or data.get("status") != "done" or job_id in pipeline.JOBS:
        raise HTTPException(404, "Pesquisa concluída não encontrada.")
    with _lock(job_id):
        data = _saved_for_update(job_id)
        data["caderno"] = {"sections": list(dict.fromkeys(payload.sections)), "counts": payload.counts,
                           **({"megacons": True} if payload.megacons else {})}
        # aba Caderno desligada nos Ajustes: o .docx não saiu no fim da pesquisa e nasce aqui, sob demanda
        res = data.setdefault("result", {})
        if not res.get("docx"):
            res["docx"] = pipeline.docx_name(str(data.get("term") or job_id))
        _save_revision(job_id, data)
    fresh = _refresh_outputs(job_id, data, reload=True)
    return {"ok": True, "docxStale": not fresh}


# -- template do Word -----------------------------------------------------------------------------------
TEMPLATE_MAX = 15 * 1024 * 1024
TEMPLATE_STYLES = ("Heading 1", "Heading 2")


TemplateKind = Literal["caderno", "megacons"]
_template_lock = threading.RLock()


def _custom_template(kind: str) -> Any:  # pathlib.Path (o `Path` daqui é o do FastAPI)
    from .config import CUSTOM_MEGACONS_TEMPLATE, CUSTOM_TEMPLATE

    return CUSTOM_MEGACONS_TEMPLATE if kind == "megacons" else CUSTOM_TEMPLATE


def _template_name(custom, digest: str) -> str | None:
    try:
        meta = json.loads(custom.with_suffix(".json").read_text(encoding="utf-8"))
        if isinstance(meta, dict):
            names = meta.get("names")
            name = names.get(digest) if isinstance(names, dict) else meta.get("name")
            return name if isinstance(name, str) else None
    except FileNotFoundError:
        pass
    except (OSError, ValueError):
        log.warning("Metadados do template indisponíveis: %s", custom.name, exc_info=True)
    return None


def _template_info(kind: str = "caderno") -> dict[str, Any]:
    import datetime as dt

    from .config import active_template

    with _template_lock:
        custom = _custom_template(kind)
        path = active_template(kind)
        st = path.stat()
        name = _template_name(custom, hashlib.sha256(path.read_bytes()).hexdigest()) if path == custom else None
    return {"kind": kind, "custom": path == custom, "name": name or path.name, "size": st.st_size,
            "updatedAt": dt.datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds")}


@app.get("/api/template")
def template_get(kind: TemplateKind = "caderno") -> dict[str, Any]:
    return _template_info(kind)


@app.post("/api/template")
async def template_upload(file: UploadFile, kind: TemplateKind = "caderno") -> dict[str, Any]:
    """Troca o template do caderno (ou o do MEGACONS). Do arquivo valem os estilos, a página, o cabeçalho e o rodapé;
    o conteúdo dele não entra. O padrão do projeto não é tocado: o enviado fica em templates/custom."""
    raw = await file.read(TEMPLATE_MAX + 1)
    if len(raw) > TEMPLATE_MAX:
        raise HTTPException(413, "Template grande demais (máx. 15 MB).")
    return await run_in_threadpool(_publish_template, kind, raw, file.filename)


def _publish_template(kind: str, raw: bytes, filename: str | None) -> dict[str, Any]:
    import io

    import docx

    try:
        doc = docx.Document(io.BytesIO(raw))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, "O arquivo não é um .docx válido.") from exc
    names = {s.name for s in doc.styles}
    missing = [s for s in TEMPLATE_STYLES if s not in names]
    if missing:
        raise HTTPException(400, "O template precisa dos estilos de título " + ", ".join(missing)
                            + " (Título 1 e 2 no Word em português).")
    with _template_lock:
        custom = _custom_template(kind)
        custom.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(raw).hexdigest()
        old = hashlib.sha256(custom.read_bytes()).hexdigest() if custom.is_file() else None
        names = {old: _template_name(custom, old) or custom.name} if old else {}
        names[digest] = filename or custom.name
        tmp = temp_beside(custom)
        try:
            tmp.write_bytes(raw)
            # As duas versões identificam o arquivo ativo mesmo se a última troca falhar.
            write_json_atomic(custom.with_suffix(".json"), {"names": names})
            if old != digest:
                replace_atomic(tmp, custom)
        finally:
            tmp.unlink(missing_ok=True)
        return _template_info(kind)


@app.delete("/api/template")
def template_reset(kind: TemplateKind = "caderno") -> dict[str, Any]:
    """Volta ao template padrão do projeto."""
    with _template_lock:
        custom = _custom_template(kind)
        custom.unlink(missing_ok=True)
        custom.with_suffix(".json").unlink(missing_ok=True)
        return _template_info(kind)


@app.post("/api/research/{job_id}/open")
def open_local(job_id: JobId) -> dict[str, Any]:
    """Abre o .docx no Word local (servidor roda na máquina do usuário)."""
    import os

    path = pipeline.docx_path(job_id)
    if not path:
        raise HTTPException(404, "Relatório ainda não gerado.")
    fresh = _docx_ready(job_id)
    os.startfile(str(path))  # type: ignore[attr-defined]
    return {"ok": True, "docxStale": not fresh}


# ---------------------------------------------------------------------------
# Grafos
# ---------------------------------------------------------------------------
class ExpandRequest(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    existing: list[str] = []
    existingLabels: dict[str, str] = {}  # id → rótulo, para detectar sinônimos dos termos já no grafo
    researchId: str | None = None  # para usar o modelo/esforço escolhidos na pesquisa
    sources: list[str] | None = None  # obras do grafo (meta.sourceIds); vazio ou ausente = corpus inteiro


class GraphSaveRequest(BaseModel):
    """Grafo editado na interface (ex.: após expansões) para gravar junto com a pesquisa."""
    term: str
    nodes: list[dict[str, Any]]
    links: list[dict[str, Any]]
    clusters: list[dict[str, Any]] = []
    meta: dict[str, Any] = {}


def _graph_file(job_id: str):
    return REPORTS_DIR / job_id / "graph.json"


@app.get("/api/research/{job_id}/graph")
def graph_get(job_id: JobId) -> dict[str, Any]:
    from . import graph as graph_mod

    # uma (re)construção em andamento tem prioridade sobre o grafo salvo, que ainda é o antigo
    state = graph_mod.graph_job_status(job_id)
    if state and state["status"] in ("running", "error"):
        return state
    path = _graph_file(job_id)
    if path.is_file():
        return {"status": "done", "graph": json.loads(path.read_text(encoding="utf-8")),
                "docxStale": (path.parent / DOCX_STALE).exists()}
    return state if state else {"status": "none"}


@app.post("/api/research/{job_id}/graph")
def graph_build(job_id: JobId, rebuild: bool = False, wide: bool = False) -> dict[str, Any]:
    """O grafo da pesquisa, a partir da base canônica gravada. `wide` é ignorado (1.4.198: sem o «corpus inteiro»;
    o parâmetro fica para a interface antiga)."""
    wide = False
    from . import graph as graph_mod

    data = pipeline.load_saved(job_id)
    if not data or data.get("status") != "done":
        raise HTTPException(404, "Pesquisa concluída não encontrada.")
    path = _graph_file(job_id)
    if path.is_file() and not rebuild:
        return {"status": "done", "graph": json.loads(path.read_text(encoding="utf-8"))}

    with ms.attempt_scope(lambda row: pipeline.record_attempt(job_id, row)):
        return graph_mod.start_graph_job(job_id, data, _graph_saver(job_id, data), wide)


def _mark_graph_step(result_file, n_nodes: int, usage: dict[str, Any] | None = None) -> None:
    """A pesquisa pode ter terminado com o grafo ainda em construção: ao gravá-lo, a etapa fecha e o que ele gastou
    entra no custo da pesquisa (Relatório)."""
    try:
        data = json.loads(result_file.read_text(encoding="utf-8"))
        changed = False
        for s in data.get("steps") or []:
            if s.get("id") == "grafo" and s.get("status") != "done":
                s.update(status="done", detail=f"{n_nodes} termos")
                changed = True
        llm = (data.get("result") or {}).get("llm")
        if usage and isinstance(llm, dict) and "cost" in llm:  # pesquisas anteriores ao custo completo ficam como estão
            pipeline.add_graph_usage(llm, usage)
            changed = True
        if changed:
            _save_revision(result_file.parent.name, data)
    except Exception:  # noqa: BLE001  (só o rótulo da etapa; o grafo já está salvo)
        log.warning("Não foi possível atualizar a etapa do grafo", exc_info=True)


def _graph_saver(job_id: str, data: dict[str, Any]):
    path = _graph_file(job_id)

    def stamp() -> tuple[int, int] | None:
        try:
            info = path.stat()
            return info.st_mtime_ns, info.st_size
        except FileNotFoundError:
            return None

    expected = stamp()

    def save(graph: dict[str, Any]) -> None:
        """Salva o grafo, renova a imagem e regera o .docx para incluí-lo. Word aberto não é
        erro do grafo: a atualização do .docx fica pendente (ver _refresh_outputs)."""
        with _lock(job_id):
            if stamp() != expected or not (path.parent / "result.json").is_file():
                return  # a pesquisa foi apagada durante a construção: não recria a pasta
            write_json_atomic(path, graph)
            _mark_graph_step(path.parent / "result.json", len(graph.get("nodes") or []), graph.get("usage"))
        try:  # o grafo já está salvo: falha no Word/imagem não pode marcá-lo como erro
            _refresh_outputs(job_id, data, graph, reload=True)
        except Exception:  # noqa: BLE001
            log.warning("Falha ao atualizar imagem/relatório do grafo %s", job_id, exc_info=True)
            with _lock(job_id):
                if (path.parent / "result.json").is_file():
                    (path.parent / DOCX_STALE).touch()

    return save


def _prefetch_graph(job_id: str) -> None:
    """Ao terminar a pesquisa, constrói o grafo em segundo plano: quando o usuário abrir a aba, já está pronto."""
    from . import graph as graph_mod

    early = pipeline.EARLY_GRAPHS.pop(job_id, None)
    data = pipeline.load_saved(job_id)
    if not data or data.get("status") != "done" or _graph_file(job_id).is_file():
        return
    if not (data.get("settings") or {}).get("graphPrefetch", DEFAULTS["graphPrefetch"]) or not cards_mod.tab_on("grafo", data.get("settings") or {}):
        return
    with ms.attempt_scope(lambda row: pipeline.record_attempt(job_id, row)):
        if early is not None:  # já em construção desde a pesquisa: só recolher e gravar
            graph_mod.adopt_graph_job(job_id, early, _graph_saver(job_id, data),
                                      lambda: graph_mod.start_graph_job(job_id, data, _graph_saver(job_id, data)))
            return
        graph_mod.start_graph_job(job_id, data, _graph_saver(job_id, data))


pipeline.AFTER_DONE.append(_prefetch_graph)


@app.post("/api/graph/expand")
def graph_expand(payload: ExpandRequest) -> dict[str, Any]:
    from .graph import canon_paras, expand_node

    saved = pipeline.load_saved(payload.researchId) if payload.researchId else None
    st = (saved or {}).get("settings") or {}
    model, effort = role_model(st, "grafo")
    _decisions_cache(st.get("llmCache", True))
    # 1.4.198 (ADR 0001): a expansão lê a base canônica gravada da pesquisa (sem ela, nada)
    action = (ms.attempt_scope(lambda row: pipeline.record_attempt(payload.researchId, row))
              if saved and payload.researchId else contextlib.nullcontext())
    with action:
        return expand_node(payload.label.strip(), payload.existing, payload.sources,
                           model=model, effort=effort, existing_labels=payload.existingLabels,
                           canon=canon_paras(saved) if saved else [])


_NODE_KEYS = ("id", "label", "level", "kind", "cluster", "corpusTotal", "cooccurrences", "degree",
              "snippet", "ref", "description", "parent", "expandedFrom", "poolCount", "aliases")


@app.post("/api/research/{job_id}/associated")
def associated_rescope(job_id: JobId) -> dict[str, Any]:
    """Refaz Termos Associados sobre a base canônica gravada, grava na pesquisa e regera o .docx (1.4.198: sem o
    «corpus inteiro», ADR 0001)."""
    import time

    from .associations import associated_terms
    from .rerank import Warnings

    data = pipeline.load_saved(job_id)
    if not data or data.get("status") != "done" or job_id in pipeline.JOBS:
        raise HTTPException(404, "Pesquisa concluída não encontrada.")
    st = data.get("settings") or {}
    all_ids = [s["indexId"] for s in ms.lexical_sources()]
    warnings = Warnings()
    t0 = time.perf_counter()
    model, effort = role_model(st, "secoes")
    _decisions_cache(st.get("llmCache", True))
    result = data.get("result") or {}
    canon = [(x["id"], str(x.get("text") or "")) for x in (result.get("canon") or {}).get("items") or [] if x.get("id")]
    with ms.attempt_scope(lambda row: pipeline.record_attempt(job_id, row)):
        res = associated_terms(data["term"], st.get("sources") or all_ids, all_ids, model=model, effort=effort,
                               warn=warnings.add, found=canon or None)
    old = ((data.get("result") or {}).get("modules") or {}).get("termos_associados") or {}
    module = {"label": old.get("label") or "Termos Associados",
              "error": None, "ms": round((time.perf_counter() - t0) * 1000), **res}
    # 1.5.030: relê a pesquisa dentro do lock e troca só este card; gravar o `data` lido antes da chamada à IA apagava
    # o que outra rota gravou nesse intervalo (o grafo em segundo plano: etapa e custo; a escolha do Caderno)
    with _lock(job_id):
        data = _saved_for_update(job_id)
        data.setdefault("result", {}).setdefault("modules", {})["termos_associados"] = module
        _save_revision(job_id, data)
    try:
        fresh = _refresh_outputs(job_id, data, reload=True)
    except Exception:  # noqa: BLE001 — a seção já está salva; só o relatório falhou
        log.warning("Falha ao regerar o relatório após Termos Associados", exc_info=True)
        fresh = False
    return {"module": module, "warnings": warnings.list(), "docxStale": not fresh}


@app.put("/api/research/{job_id}/graph")
def graph_save(job_id: JobId, payload: GraphSaveRequest) -> dict[str, Any]:
    """Grava o grafo editado e regera imagem e .docx (uma gravação por vez em cada pesquisa)."""
    data = pipeline.load_saved(job_id)
    if not data or data.get("status") != "done":
        raise HTTPException(404, "Pesquisa concluída não encontrada.")
    nodes = [{k: n.get(k) for k in _NODE_KEYS if k in n} for n in payload.nodes if n.get("id")]
    ids = {n["id"] for n in nodes}
    links = [
        {"source": str(l.get("source")), "target": str(l.get("target")),
         "weight": float(l.get("weight") or 0.5), "type": l.get("type") or "árvore"}
        for l in payload.links if str(l.get("source")) in ids and str(l.get("target")) in ids
    ]
    path = _graph_file(job_id)
    graph = {"term": payload.term, "nodes": nodes, "links": links, "clusters": payload.clusters, "meta": payload.meta}
    with _lock(job_id):
        _saved_for_update(job_id)
        write_json_atomic(path, graph)
    try:
        fresh = _refresh_outputs(job_id, data, graph, reload=True)  # 1.5.030: o Caderno atual, não o lido antes
    except Exception:  # noqa: BLE001 — o grafo já está salvo; só a imagem/relatório falharam
        log.warning("Falha ao atualizar imagem/relatório do grafo", exc_info=True)
        fresh = False
    return {"ok": True, "nodes": len(nodes), "links": len(links), "docxStale": not fresh}

"""Rotas de Corpus (thesaurus, família léxica, contexto/integridade, clusters e revisão de glossário)."""
from __future__ import annotations

import logging
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from . import corpus_gate, mainserver as ms, pipeline
from .config import DEFAULTS

log = logging.getLogger("deepresearch.api")


def form_display(data: Any) -> dict[str, str]:
    """{forma: grafia exibida} das formas que o vocabulário do MainServer colou (thesaurus/hyphen.py)."""
    from .thesaurus import hyphen

    try:
        return hyphen.display_map(data)
    except Exception:  # noqa: BLE001
        log.warning("Grafias de exibição indisponíveis", exc_info=True)
        return {}


def spelled(data: Any) -> Any:
    if isinstance(data, dict):
        data["formDisplay"] = {**(data.get("formDisplay") or {}), **form_display(data)}
    return data


class ThesaurusParagraphs(BaseModel):
    forms: list[str] = Field(min_length=1, max_length=80)
    withForms: list[str] = Field(default_factory=list, max_length=80)
    alsoForms: list[str] = Field(default_factory=list, max_length=80)
    limit: int = Field(default=30, ge=1, le=100)
    sourceIds: list[str] = Field(default_factory=list, max_length=80)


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
    sources: list[str] = Field(default_factory=list, max_length=80)
    rebuild: bool = True


class CorpusLexicalMoreRequest(BaseModel):
    indexId: str = Field(min_length=1, max_length=40)
    query: str = Field(min_length=1, max_length=4000)  # a consulta da busca, com as formas (a locução as junta por «|»)
    term: str = Field(default="", max_length=300)
    ordering: Literal["bm25", "explain", "source_order"] = "bm25"
    offset: int = Field(default=0, ge=0, le=5000)
    limit: int = Field(default=20, ge=1, le=200)
    excludeRows: list[int] = Field(default_factory=list, max_length=5000)


class CorpusRefineRequest(BaseModel):
    searchType: Literal["lexical", "semantic", "hybrid"] | None = None
    lexicalMatch: Literal["auto", "all", "any", "phrase"] | None = None
    lexicalStem: bool | None = None
    ordering: Literal["bm25", "explain", "source_order"] | None = None
    corpusExpandView: Literal["unified", "separated"] | None = None


def selecao(ids: list[str]) -> list[str]:
    """As fontes do pedido conferidas no catálogo (vazia = corpus inteiro); 422 com o motivo se alguma não vale,
    502 se o catálogo não responde."""
    from . import fontes

    try:
        return fontes.conferir(ids)
    except fontes.SelecaoFontes as exc:
        raise HTTPException(422, exc.detalhe()) from exc
    except ms.SERVICE_ERRORS as exc:
        raise HTTPException(502, f"Catálogo do corpus indisponível: {exc}") from exc


def _csv(sources: str) -> list[str]:
    return selecao([s.strip() for s in sources.split(",")[:80] if s.strip()])


def build_router() -> APIRouter:
    router = APIRouter()

    @router.get("/api/thesaurus")
    def thesaurus_lookup(term: str, sources: str = "") -> dict[str, Any]:
        from .thesaurus import service

        ids = _csv(sources)
        try:
            return spelled(service.lookup(term[:300], ids))
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Contagem por obra indisponível: {exc}") from exc

    @router.get("/api/family")
    def lexical_family(term: str, sources: str = "") -> dict[str, Any]:
        from . import family

        ids = _csv(sources)
        try:
            return family.build(term[:300], ids)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Família léxica indisponível: {exc}") from exc

    @router.post("/api/thesaurus/paragraphs")
    def thesaurus_paragraphs(payload: ThesaurusParagraphs) -> dict[str, Any]:
        from .thesaurus import service

        ids = selecao([s[:40] for s in payload.sourceIds])
        try:
            return service.paragraphs([f[:100] for f in payload.forms], [f[:100] for f in payload.withForms], payload.limit,
                                       ids, [f[:100] for f in payload.alsoForms])
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Busca indisponível: {exc}") from exc

    @router.get("/api/thesaurus/expand")
    def thesaurus_expand(q: str, related: bool = False, sources: str = "", limit: int = DEFAULTS["thesaurusRelated"]) -> dict[str, Any]:
        from .thesaurus import service

        ids = _csv(sources)
        try:
            return spelled(service.expand(q[:300], related, ids,
                                           max(10, min(limit, 200))))
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Mapa de relações indisponível: {exc}") from exc

    @router.get("/api/corpus-context")
    def corpus_context(source: str, row: str, n: int = 5, extra: str = "", revision: str = "",
                       recordId: str = "") -> dict[str, Any]:
        from . import corpus_context as cc

        extra_rows = [int(x) for x in extra.split(",") if x.strip().isdigit()] if extra else None
        try:
            return cc.context(source, row, n, extra=extra_rows, revision=revision or None, record_id=recordId or None)
        except ms.MainServerError as e:
            raise HTTPException(502, str(e)) from e

    @router.get("/api/corpus/integridade")
    def corpus_integridade(
        source: str, afterId: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int, Query(ge=1, le=500)] = 200, researchId: str | None = None,
    ) -> dict[str, Any]:
        from . import corpus_context as cc
        from . import corpus_integrity, fontes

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
        try:
            edition = fontes.descricao(source).get("edition")
        except ms.SERVICE_ERRORS:
            edition = None
        return {
            **corpus_integrity.diagnosis({**lexical, "edition": edition}, vector, rows, saved),
            "nextAfterId": rows[-1].get("id") if len(rows) == limit else None,
        }

    @router.get("/api/clusters/status")
    def clusters_status() -> dict[str, Any]:
        from . import clusters

        return clusters.builder.status()

    @router.put("/api/clusters/config")
    def clusters_config(payload: ClusterConfigRequest) -> dict[str, Any]:
        from . import clusters

        patch = {k: v for k, v in payload.model_dump().items() if v is not None}
        cfg = clusters.update_config(patch)
        return {"config": cfg}

    @router.post("/api/clusters/build")
    def clusters_build(payload: ClusterBuildRequest | None = None) -> dict[str, Any]:
        from . import clusters

        req = payload or ClusterBuildRequest()
        return clusters.builder.start(selecao(req.sources) or None, rebuild=req.rebuild)

    @router.post("/api/clusters/cancel")
    def clusters_cancel() -> dict[str, Any]:
        from . import clusters

        return clusters.builder.cancel()

    @router.post("/api/corpus/lexical-more")
    def corpus_lexical_more(payload: CorpusLexicalMoreRequest) -> dict[str, Any]:
        """Paginação real sob demanda da Busca Corpus numa obra: busca além da reserva inicial (3×N)."""
        from . import clusters, steps
        from .textutil import is_boolean, term_regexes, to_engine_syntax

        selecao([payload.indexId])
        q = to_engine_syntax(payload.query.strip())
        want = min(5000, payload.offset + payload.limit + 40)
        try:
            if is_boolean(q):
                data = corpus_gate.consulta_livre.boolean_search(q, payload.indexId, want)
            else:
                ord_key = "bm25" if payload.ordering == "explain" else payload.ordering
                data = corpus_gate.consulta_livre.occurrences(q, payload.indexId, want, ord_key)
        except ms.MainServerError as exc:
            raise HTTPException(502, str(exc)) from exc
        total = int(data.get("totalFound") or 0)
        seen = set(payload.excludeRows)
        q_pats = term_regexes(q)
        label = (payload.term or payload.query).strip()
        items: list[dict[str, Any]] = []
        for rank, row in enumerate(data.get("results") or [], start=1):
            it = steps.lexical_item(row, rank, q_pats)
            if it["row"] in seen:
                continue
            seen.add(it["row"])
            it["form"] = label
            items.append(it)
            if len(items) >= payload.limit:
                break
        if items:
            clusters.enrich_items(payload.indexId, items)
        loaded = len(payload.excludeRows) + len(items)
        return {"items": items, "total": total, "hasMore": loaded < total and len(items) > 0}

    @router.post("/api/research/{job_id}/corpus-refine")
    def corpus_refine(job_id: str, payload: CorpusRefineRequest) -> dict[str, Any]:
        """Refina filtros da Busca Corpus in-place: só executa léxica ou semântica quando o resultado ainda não existe
        ou quando um parâmetro léxico mudou, reaproveitando intacto o que já foi buscado."""
        from .research import ResearchRun

        snapshot = pipeline.load_saved(job_id)
        if not snapshot:
            raise HTTPException(404, "Pesquisa não encontrada.")
        old_st = dict(snapshot.get("settings") or {})
        if old_st.get("researchMode") != "corpus":
            raise HTTPException(400, "Refinamento incremental disponível apenas no modo Busca Corpus.")
        if snapshot.get("status") == "running":
            raise HTTPException(409, "Aguarde a busca atual terminar.")

        patch = {k: v for k, v in payload.model_dump().items() if v is not None}
        new_st = {**old_st, **patch}
        res = dict(snapshot.get("result") or {})
        lex_existing = res.get("lexical") or {}
        sem_existing = res.get("semantic") or {}
        has_lex = bool(lex_existing) and not lex_existing.get("skipped")
        has_sem = bool(sem_existing) and not sem_existing.get("skipped") and not sem_existing.get("error")

        want_lex = new_st.get("searchType") != "semantic"
        want_sem = new_st.get("searchType") != "lexical"
        lex_params_changed = any(new_st.get(k) != old_st.get(k) for k in ("lexicalMatch", "lexicalStem", "ordering", "corpusExpandView"))
        need_lex = want_lex and (not has_lex or lex_params_changed)
        # na híbrida a semântica tira o que a léxica trouxe: com a léxica nova ou com a troca de tipo (híbrida ↔ só
        # semântica), ela se refaz
        type_changed = new_st.get("searchType") != old_st.get("searchType")
        need_sem = want_sem and (not has_sem or need_lex or type_changed)

        if need_lex or need_sem:
            temp_job = pipeline.Job(snapshot["term"], new_st)
            run = ResearchRun(temp_job)
            keep_lex = need_sem and not need_lex and want_lex and has_lex
            run.rebuscar(need_lex, need_sem, list(lex_existing.get("sources") or []) if keep_lex else None)
            if need_lex:
                res["lexical"] = run.r["lexical"]
                res["stats"] = run.r["stats"]
                snapshot["query"] = temp_job.query
            if need_sem:
                res["semantic"] = run.r["semantic"]
                if run.r.get("glossary") and not (res.get("glossary") or {}).get("found"):
                    res["glossary"] = run.r["glossary"]

            step_by_id = {s["id"]: s for s in temp_job.steps}
            etapas = list(snapshot.get("steps") or [])
            for sid, updated in (("lexica", need_lex), ("semantica", need_sem)):
                if updated and sid in step_by_id:
                    replaced = False
                    for idx, st_row in enumerate(etapas):
                        if st_row.get("id") == sid:
                            etapas[idx] = step_by_id[sid]
                            replaced = True
                            break
                    if not replaced:
                        etapas.append(step_by_id[sid])
            snapshot["steps"] = etapas

        snapshot["settings"] = new_st
        snapshot["result"] = res
        with pipeline.research_lock(job_id):
            pipeline.research_store().save(job_id, snapshot)
        return snapshot

    @router.get("/api/glossary/review")
    def glossary_review() -> dict[str, Any]:
        from . import glossary

        return {"items": glossary.review_list()}

    @router.get("/api/glossary/review.csv")
    def glossary_review_csv() -> Response:
        from . import glossary

        return Response(glossary.review_csv(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="revisao_glossario.csv"'})

    return router

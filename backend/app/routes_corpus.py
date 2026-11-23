"""Rotas de Corpus (thesaurus, família léxica, contexto/integridade, clusters e revisão de glossário)."""
from __future__ import annotations

import logging
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from . import mainserver as ms, pipeline
from .config import DEFAULTS

log = logging.getLogger("deepresearch.api")


def _form_display(data: Any) -> dict[str, str]:
    """{forma: grafia exibida} das formas que o vocabulário do MainServer colou (thesaurus/hyphen.py)."""
    from .thesaurus import hyphen

    try:
        return hyphen.display_map(data)
    except Exception:  # noqa: BLE001
        log.warning("Grafias de exibição indisponíveis", exc_info=True)
        return {}


def _spelled(data: Any) -> Any:
    if isinstance(data, dict):
        data["formDisplay"] = {**(data.get("formDisplay") or {}), **_form_display(data)}
    return data


class ThesaurusParagraphs(BaseModel):
    forms: list[str] = Field(min_length=1, max_length=80)
    withForms: list[str] = Field(default_factory=list, max_length=80)
    alsoForms: list[str] = Field(default_factory=list, max_length=80)
    limit: int = Field(default=30, ge=1, le=100)
    sourceIds: list[str] = Field(default_factory=list, max_length=40)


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


def build_router() -> APIRouter:
    router = APIRouter()

    @router.get("/api/thesaurus")
    def thesaurus_lookup(term: str, sources: str = "") -> dict[str, Any]:
        from .thesaurus import service

        try:
            return _spelled(service.lookup(term[:300], [s for s in sources.split(",")[:40] if s.strip()]))
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=502, detail=f"Contagem por obra indisponível: {exc}") from exc

    @router.get("/api/family")
    def lexical_family(term: str, sources: str = "") -> dict[str, Any]:
        from . import family

        try:
            return family.build(term[:300], [s for s in sources.split(",")[:40] if s.strip()])
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=502, detail=f"Família léxica indisponível: {exc}") from exc

    @router.post("/api/thesaurus/paragraphs")
    def thesaurus_paragraphs(payload: ThesaurusParagraphs) -> dict[str, Any]:
        from .thesaurus import service

        try:
            return service.paragraphs([f[:100] for f in payload.forms], [f[:100] for f in payload.withForms], payload.limit,
                                       [s[:40] for s in payload.sourceIds], [f[:100] for f in payload.alsoForms])
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=502, detail=f"Busca indisponível: {exc}") from exc

    @router.get("/api/thesaurus/expand")
    def thesaurus_expand(q: str, related: bool = False, sources: str = "", limit: int = DEFAULTS["thesaurusRelated"]) -> dict[str, Any]:
        from .thesaurus import service

        try:
            return _spelled(service.expand(q[:300], related, [s for s in sources.split(",")[:40] if s.strip()],
                                           max(10, min(limit, 200))))
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=502, detail=f"Mapa de relações indisponível: {exc}") from exc

    @router.get("/api/corpus-context")
    def corpus_context(source: str, row: str, n: int = 5, extra: str = "") -> dict[str, Any]:
        from . import corpus_context as cc

        extra_rows = [int(x) for x in extra.split(",") if x.strip().isdigit()] if extra else None
        try:
            return cc.context(source, row, n, extra=extra_rows)
        except ms.MainServerError as e:
            raise HTTPException(502, str(e)) from e

    @router.get("/api/corpus/integridade")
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
        return clusters.builder.start(req.sources or None, rebuild=req.rebuild)

    @router.post("/api/clusters/cancel")
    def clusters_cancel() -> dict[str, Any]:
        from . import clusters

        return clusters.builder.cancel()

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

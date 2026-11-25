"""Rotas FastAPI isoladas do Catálogo Global TEC (`/api/tec/...`)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from ..inventario import FUNCTIONS as TEC_FUNCTIONS
from . import catalog

router = APIRouter(prefix="/api/tec", tags=["tec"])


@router.get("/stats")
def tec_stats() -> dict[str, Any]:
    catalog.ensure_initialized()
    return {**catalog.stats(), "functions": list(TEC_FUNCTIONS)}


@router.post("/rebuild")
def tec_rebuild() -> dict[str, Any]:
    return {"ok": True, "stats": catalog.rebuild_all(), "functions": list(TEC_FUNCTIONS)}


@router.get("/techniques")
def tec_techniques(
    q: str = Query(default="", max_length=200),
    funcao: str = Query(default="", max_length=40),
) -> dict[str, Any]:
    catalog.ensure_initialized()
    return {"items": catalog.list_techniques(q=q, funcao=funcao), "functions": list(TEC_FUNCTIONS)}


@router.get("/techniques/{tech_key}")
def tec_technique_detail(tech_key: str) -> dict[str, Any]:
    catalog.ensure_initialized()
    detail = catalog.get_technique(tech_key)
    if detail is None:
        raise HTTPException(404, "Técnica não encontrada no Catálogo TEC.")
    return detail


@router.get("/occurrences")
def tec_occurrences(
    funcao: str = Query(default="", max_length=40),
    q: str = Query(default="", max_length=200),
    estado: str = Query(default="", max_length=32),
    limit: int = Query(default=200, ge=1, le=500),
) -> dict[str, Any]:
    catalog.ensure_initialized()
    return {"items": catalog.list_occurrences(funcao=funcao, q=q, estado=estado, limit=limit)}


@router.get("/coverage")
def tec_coverage() -> dict[str, Any]:
    catalog.ensure_initialized()
    return {"items": catalog.coverage()}

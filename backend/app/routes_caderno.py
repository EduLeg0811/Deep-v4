"""Rotas de inventário de técnicas, comparação de pesquisas e Caderno de Estudos (.docx),
extraídas de `main.py` preservando URLs, códigos HTTP, bloqueios e controle de revisão concorrente.
"""
from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Path
from pydantic import BaseModel, Field

from . import config, mainserver as ms, pipeline, schema
from .config import REPORTS_DIR
from .mainserver import cache_decisions as _decisions_cache

JobId = Annotated[str, Path(pattern=pipeline.JOB_ID_PATTERN)]


def _reports_dir():
    from . import main as _main

    return getattr(_main, "REPORTS_DIR", REPORTS_DIR)


class InventarioRequest(BaseModel):
    term: str = Field(min_length=1, max_length=200)
    tec: bool = False
    restart: bool = False
    scope: Literal["auto", "canon", "all"] = "auto"


class CadernoRequest(BaseModel):
    sections: list[str] = Field(max_length=400)
    counts: dict[str, Annotated[int, Field(ge=1, le=10000)] | Literal["all"]] = Field(default_factory=dict, max_length=400)
    megacons: bool = False


def build_router(*, generation_lock, file_lock, saved_for_update, save_revision, refresh_outputs, docx_stale_name: str) -> APIRouter:
    router = APIRouter()

    @router.post("/api/research/{job_id}/inventario/tecnicas")
    def avancar_inventario(job_id: JobId, payload: InventarioRequest) -> dict[str, Any]:
        from .inventario import InventoryIdentityConflict, advance

        with generation_lock(job_id):
            with file_lock(job_id):
                data = saved_for_update(job_id)
                revision = int(data.get("revision") or 0)
            terms = {term for term, _ in schema.conceitos(data["result"], data["term"])}
            if payload.term not in terms:
                raise HTTPException(400, "Conceito ausente desta pesquisa.")
            st = data.get("settings") or {}
            with _decisions_cache(st.get("llmCache", True)), ms.attempt_scope(lambda row: pipeline.record_attempt(job_id, row)):
                try:
                    inventory, citations = advance(
                        data, payload.term, tec=payload.tec, restart=payload.restart, scope=payload.scope,
                    )
                except InventoryIdentityConflict as exc:
                    raise HTTPException(409, detail={"message": str(exc), **exc.details}) from None
            sections = (data.get("caderno") or {}).get("sections")
            section_id = f"inventario:tecnicas@{payload.term}"
            if isinstance(sections, list) and section_id not in sections and not (data.get("caderno") or {}).get("megacons"):
                sections.append(section_id)
            with file_lock(job_id):
                save_revision(job_id, data, expected=revision)
                if data["result"].get("docx"):
                    (_reports_dir() / job_id / docx_stale_name).touch()
        if config.TEC_ENABLED:  # ADR 0007: o catálogo TEC é opcional
            from .tec import ingest_after_done as _ingest_tec

            _ingest_tec(job_id)
        return {"inventory": inventory, "citations": citations}

    @router.get("/api/research/{job_id}/comparar/{other_id}")
    def comparar_pesquisas(job_id: JobId, other_id: JobId) -> dict[str, Any]:
        from .research_compare import compare

        before, after = pipeline.load_saved(job_id), pipeline.load_saved(other_id)
        if not before or not after or before.get("status") != "done" or after.get("status") != "done":
            raise HTTPException(404, "Duas pesquisas concluídas são necessárias.")
        try:
            return compare(before, after)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @router.get("/api/research/{job_id}/caderno")
    def caderno_get(job_id: JobId) -> dict[str, Any]:
        """Aba Caderno: as seções que esta pesquisa tem (na ordem padrão) e a escolha salva (ou o padrão)."""
        from .report_docx import caderno_megacons, catalog, initial_plan

        data = pipeline.load_saved(job_id)
        if not data or data.get("status") != "done":
            raise HTTPException(404, "Pesquisa concluída não encontrada.")
        items = catalog(data, _reports_dir() / job_id)
        saved = (data.get("caderno") or {}).get("sections")
        defaults = initial_plan(data, items)
        return {"catalog": items, "sections": saved if saved is not None else defaults, "defaultSections": defaults,
                "saved": saved is not None, "counts": (data.get("caderno") or {}).get("counts") or {},
                "megacons": caderno_megacons(data)}

    @router.put("/api/research/{job_id}/caderno")
    def caderno_put(job_id: JobId, payload: CadernoRequest) -> dict[str, Any]:
        """Grava a escolha e a ordem das seções e regera o .docx com elas."""
        data = pipeline.load_saved(job_id)
        if not data or data.get("status") != "done" or job_id in pipeline.JOBS:
            raise HTTPException(404, "Pesquisa concluída não encontrada.")
        with file_lock(job_id):
            data = saved_for_update(job_id)
            data["caderno"] = {"sections": list(dict.fromkeys(payload.sections)), "counts": payload.counts,
                               **({"megacons": True} if payload.megacons else {})}
            res = data.setdefault("result", {})
            if not res.get("docx"):
                res["docx"] = pipeline.docx_name(str(data.get("term") or job_id))
            save_revision(job_id, data)
        fresh = refresh_outputs(job_id, data, reload=True)
        return {"ok": True, "docxStale": not fresh}

    return router

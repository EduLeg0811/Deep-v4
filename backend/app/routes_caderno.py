"""Rotas de inventário de técnicas, comparação de pesquisas e Caderno de Estudos (.docx),
extraídas de `main.py` preservando URLs, códigos HTTP, bloqueios e controle de revisão concorrente.
"""
from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import config, mainserver as ms, pipeline, schema
from .mainserver_cache import cache_decisions as _decisions_cache
from .routes_common import JobId



def _reports_dir():
    from . import routes_research

    return routes_research.REPORTS_DIR


class InventarioRequest(BaseModel):
    term: str = Field(min_length=1, max_length=200)
    tec: bool = False
    restart: bool = False
    scope: Literal["auto", "canon", "all"] = "auto"


class CadernoRequest(BaseModel):
    sections: list[str] = Field(max_length=400)
    counts: dict[str, Annotated[int, Field(ge=1, le=10000)] | Literal["all"]] = Field(default_factory=dict, max_length=400)
    megacons: bool = False


class ArtigoRequest(BaseModel):
    model: str = Field(default="", max_length=80)
    effort: Literal["low", "medium", "high"] = "medium"
    extensao: Literal["conciso", "padrao", "aprofundado"] = "padrao"
    enfoque: Literal["teatico", "teorico", "paratecnologico", "assistencial"] = "teatico"
    especialidade: str = Field(default="", max_length=80)
    direcionamento: str = Field(default="", max_length=240)
    regenerar: bool = False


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

    @router.post("/api/research/{job_id}/artigo")
    def artigo_gerar(job_id: JobId, payload: ArtigoRequest) -> dict[str, Any]:
        """Compila a pesquisa concluída num artigo conscienciológico conferido e grava o `.docx` próprio."""
        from . import artigo, artigo_docx
        from .routes_research import check_models

        if payload.model:
            check_models([(payload.model, payload.effort)])
        with generation_lock(job_id):
            with file_lock(job_id):
                data = saved_for_update(job_id)
                revision = int(data.get("revision") or 0)
            st = data.get("settings") or {}
            model = payload.model or st.get("reasoningModel") or config.DEFAULTS["reasoningModel"]
            check_models([(model, config.effort_for(model, payload.effort))])
            params = {**payload.model_dump(), "model": model}
            with _decisions_cache("use" if st.get("llmCache", True) else "refresh"), ms.attempt_scope(lambda row: pipeline.record_attempt(job_id, row)):
                try:
                    art_res, novas = artigo.gerar(data, params)
                except artigo.ArtigoIndisponivel as exc:
                    raise HTTPException(422, str(exc)) from None
                except ms.SERVICE_ERRORS as exc:
                    raise HTTPException(502, f"Serviço de IA indisponível ao redigir o artigo: {exc}") from None
            with file_lock(job_id):
                save_revision(job_id, data, expected=revision)
            try:
                artigo_docx.construir_docx(art_res, artigo_docx.caminho_artigo_docx(_reports_dir() / job_id))
            except PermissionError:
                pass  # arquivo aberto no Word local: o resultado JSON está salvo e o próximo download tenta regravar
        return {"artigo": art_res, "citations": novas, "llm": data["result"].get("llm")}

    @router.get("/api/research/{job_id}/artigo.docx")
    def artigo_download(job_id: JobId) -> FileResponse:
        """Baixa o documento Word (.docx) formatado do artigo conscienciológico."""
        from . import artigo_docx

        data = pipeline.load_saved(job_id)
        art = ((data or {}).get("result") or {}).get("artigo")
        if not data or data.get("status") != "done" or not isinstance(art, dict):
            raise HTTPException(404, "Artigo ainda não gerado para esta pesquisa.")
        path = artigo_docx.caminho_artigo_docx(_reports_dir() / job_id)
        try:
            artigo_docx.construir_docx(art, path)
        except PermissionError:
            if not path.is_file():
                raise HTTPException(409, "O arquivo do artigo está aberto no Word: feche-o e tente novamente.") from None
        return FileResponse(
            path,
            filename=artigo_docx.nome_arquivo_artigo(str(art.get("titulo") or data.get("term") or "Artigo")),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )

    @router.post("/api/research/{job_id}/artigo/open")
    def artigo_open_local(job_id: JobId) -> dict[str, Any]:
        """Abre o `.docx` do artigo conscienciológico diretamente no Word local."""
        import os as _os
        from . import artigo_docx

        data = pipeline.load_saved(job_id)
        art = ((data or {}).get("result") or {}).get("artigo")
        if not data or data.get("status") != "done" or not isinstance(art, dict):
            raise HTTPException(404, "Artigo ainda não gerado para esta pesquisa.")
        path = artigo_docx.caminho_artigo_docx(_reports_dir() / job_id)
        stale = False
        try:
            artigo_docx.construir_docx(art, path)
        except PermissionError:
            stale = True
            if not path.is_file():
                raise HTTPException(409, "O arquivo do artigo está aberto no Word: feche-o e tente novamente.") from None
        _os.startfile(str(path))  # type: ignore[attr-defined]
        return {"ok": True, "docxStale": stale}

    return router

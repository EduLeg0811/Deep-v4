"""Rotas de Grafos relacionais e Termos Associados, extraídas de `main.py`."""
from __future__ import annotations

import contextlib
import json
import logging
import time
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Path
from pydantic import BaseModel, Field

from . import cards as cards_mod, mainserver as ms, pipeline
from .config import DEFAULTS, REPORTS_DIR, role_model
from .storage import write_json_atomic

log = logging.getLogger("deepresearch.api")

JobId = Annotated[str, Path(pattern=pipeline.JOB_ID_PATTERN)]

_NODE_KEYS = ("id", "label", "level", "kind", "cluster", "corpusTotal", "cooccurrences", "degree",
              "snippet", "ref", "description", "parent", "expandedFrom", "poolCount", "aliases")


class ExpandRequest(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    existing: list[str] = []
    existingLabels: dict[str, str] = {}
    researchId: str | None = None
    sources: list[str] | None = None


class GraphSaveRequest(BaseModel):
    """Grafo editado na interface (ex.: após expansões) para gravar junto com a pesquisa."""
    term: str
    nodes: list[dict[str, Any]]
    links: list[dict[str, Any]]
    clusters: list[dict[str, Any]] = []
    meta: dict[str, Any] = {}


def _graph_file(job_id: str):
    from . import main as _main

    return getattr(_main, "REPORTS_DIR", REPORTS_DIR) / job_id / "graph.json"


def build_router(*, file_lock, saved_for_update, save_revision, refresh_outputs,
                 decisions_cache, docx_stale_name: str) -> tuple[APIRouter, Any, Any]:
    router = APIRouter()

    def _mark_graph_step(result_file, n_nodes: int, usage: dict[str, Any] | None = None) -> None:
        try:
            data = json.loads(result_file.read_text(encoding="utf-8"))
            changed = False
            for s in data.get("steps") or []:
                if s.get("id") == "grafo" and s.get("status") != "done":
                    s.update(status="done", detail=f"{n_nodes} termos")
                    changed = True
            llm = (data.get("result") or {}).get("llm")
            if usage and isinstance(llm, dict) and "cost" in llm:
                pipeline.add_graph_usage(llm, usage)
                changed = True
            if changed:
                save_revision(result_file.parent.name, data)
        except Exception:  # noqa: BLE001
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
            with file_lock(job_id):
                if stamp() != expected or not (path.parent / "result.json").is_file():
                    return
                write_json_atomic(path, graph)
                _mark_graph_step(path.parent / "result.json", len(graph.get("nodes") or []), graph.get("usage"))
            try:
                from . import main as _main

                getattr(_main, "_refresh_outputs", refresh_outputs)(job_id, data, graph, reload=True)
            except Exception:  # noqa: BLE001
                log.warning("Falha ao atualizar imagem/relatório do grafo %s", job_id, exc_info=True)
                with file_lock(job_id):
                    if (path.parent / "result.json").is_file():
                        (path.parent / docx_stale_name).touch()

        return save

    def _prefetch_graph(job_id: str) -> None:
        from . import graph as graph_mod

        early = pipeline.EARLY_GRAPHS.pop(job_id, None)
        data = pipeline.load_saved(job_id)
        if not data or data.get("status") != "done" or _graph_file(job_id).is_file():
            return
        if not (data.get("settings") or {}).get("graphPrefetch", DEFAULTS["graphPrefetch"]) or not cards_mod.tab_on("grafo", data.get("settings") or {}):
            return
        with ms.attempt_scope(lambda row: pipeline.record_attempt(job_id, row)):
            if early is not None:
                graph_mod.adopt_graph_job(job_id, early, _graph_saver(job_id, data),
                                          lambda: graph_mod.start_graph_job(job_id, data, _graph_saver(job_id, data)))
                return
            graph_mod.start_graph_job(job_id, data, _graph_saver(job_id, data))

    @router.get("/api/research/{job_id}/graph")
    def graph_get(job_id: JobId) -> dict[str, Any]:
        from . import graph as graph_mod

        state = graph_mod.graph_job_status(job_id)
        if state and state["status"] in ("running", "error"):
            return state
        path = _graph_file(job_id)
        if path.is_file():
            return {"status": "done", "graph": json.loads(path.read_text(encoding="utf-8")),
                    "docxStale": (path.parent / docx_stale_name).exists()}
        return state if state else {"status": "none"}

    @router.post("/api/research/{job_id}/graph")
    def graph_build(job_id: JobId, rebuild: bool = False, wide: bool = False) -> dict[str, Any]:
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

    @router.post("/api/graph/expand")
    def graph_expand(payload: ExpandRequest) -> dict[str, Any]:
        from .graph import canon_paras, expand_node

        saved = pipeline.load_saved(payload.researchId) if payload.researchId else None
        st = (saved or {}).get("settings") or {}
        model, effort = role_model(st, "grafo")
        action = (ms.attempt_scope(lambda row: pipeline.record_attempt(payload.researchId, row))
                  if saved and payload.researchId else contextlib.nullcontext())
        with decisions_cache(st.get("llmCache", True)), action:
            return expand_node(payload.label.strip(), payload.existing, payload.sources,
                               model=model, effort=effort, existing_labels=payload.existingLabels,
                               canon=canon_paras(saved) if saved else [])

    @router.post("/api/research/{job_id}/associated")
    def associated_rescope(job_id: JobId) -> dict[str, Any]:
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
        result = data.get("result") or {}
        canon = [(x["id"], str(x.get("text") or "")) for x in (result.get("canon") or {}).get("items") or [] if x.get("id")]
        with decisions_cache(st.get("llmCache", True)), ms.attempt_scope(lambda row: pipeline.record_attempt(job_id, row)):
            res = associated_terms(data["term"], st.get("sources") or all_ids, all_ids, model=model, effort=effort,
                                   warn=warnings.add, found=canon or None)
        old = ((data.get("result") or {}).get("modules") or {}).get("termos_associados") or {}
        module = {"label": old.get("label") or "Termos Associados",
                  "error": None, "ms": round((time.perf_counter() - t0) * 1000), **res}
        with file_lock(job_id):
            data = saved_for_update(job_id)
            data.setdefault("result", {}).setdefault("modules", {})["termos_associados"] = module
            save_revision(job_id, data)
        try:
            fresh = refresh_outputs(job_id, data, reload=True)
        except Exception:  # noqa: BLE001
            log.warning("Falha ao regerar o relatório após Termos Associados", exc_info=True)
            fresh = False
        return {"module": module, "warnings": warnings.list(), "docxStale": not fresh}

    @router.put("/api/research/{job_id}/graph")
    def graph_save(job_id: JobId, payload: GraphSaveRequest) -> dict[str, Any]:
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
        with file_lock(job_id):
            saved_for_update(job_id)
            write_json_atomic(path, graph)
        try:
            fresh = refresh_outputs(job_id, data, graph, reload=True)
        except Exception:  # noqa: BLE001
            log.warning("Falha ao atualizar imagem/relatório do grafo", exc_info=True)
            fresh = False
        return {"ok": True, "nodes": len(nodes), "links": len(links), "docxStale": not fresh}

    return router, _prefetch_graph, _graph_saver

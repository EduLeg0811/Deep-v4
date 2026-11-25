"""Rotas de template Word (Caderno e MEGACONS) e abertura local do .docx."""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import logging
import os
import threading
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Path, UploadFile
from fastapi.concurrency import run_in_threadpool

from . import pipeline, storage
from .storage import temp_beside, write_json_atomic

log = logging.getLogger("deepresearch.api")

JobId = Annotated[str, Path(pattern=pipeline.JOB_ID_PATTERN)]
TEMPLATE_MAX = 15 * 1024 * 1024
TEMPLATE_STYLES = ("Heading 1", "Heading 2")
TemplateKind = Literal["caderno", "megacons"]
_template_lock = threading.RLock()


def _custom_template(kind: str) -> Any:
    from .config import CUSTOM_MEGACONS_TEMPLATE, CUSTOM_TEMPLATE

    return CUSTOM_MEGACONS_TEMPLATE if kind == "megacons" else CUSTOM_TEMPLATE


def _template_name(custom: Any, digest: str) -> str | None:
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
    from .config import active_template

    with _template_lock:
        custom = _custom_template(kind)
        path = active_template(kind)
        st = path.stat()
        name = _template_name(custom, hashlib.sha256(path.read_bytes()).hexdigest()) if path == custom else None
    return {"kind": kind, "custom": path == custom, "name": name or path.name, "size": st.st_size,
            "updatedAt": dt.datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds")}


def _publish_template(kind: str, raw: bytes, filename: str | None) -> dict[str, Any]:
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
        names_map = {old: _template_name(custom, old) or custom.name} if old else {}
        names_map[digest] = filename or custom.name
        tmp = temp_beside(custom)
        try:
            tmp.write_bytes(raw)
            write_json_atomic(custom.with_suffix(".json"), {"names": names_map})
            if old != digest:
                from . import main as _main

                getattr(_main, "replace_atomic", storage.replace_atomic)(tmp, custom)
        finally:
            tmp.unlink(missing_ok=True)
        return _template_info(kind)


def build_router(*, docx_ready) -> APIRouter:
    router = APIRouter()

    @router.get("/api/template")
    def template_get(kind: TemplateKind = "caderno") -> dict[str, Any]:
        return _template_info(kind)

    @router.post("/api/template")
    async def template_upload(file: UploadFile, kind: TemplateKind = "caderno") -> dict[str, Any]:
        """Troca o template do caderno (ou o do MEGACONS)."""
        raw = await file.read(TEMPLATE_MAX + 1)
        if len(raw) > TEMPLATE_MAX:
            raise HTTPException(413, "Template grande demais (máx. 15 MB).")
        return await run_in_threadpool(_publish_template, kind, raw, file.filename)

    @router.delete("/api/template")
    def template_reset(kind: TemplateKind = "caderno") -> dict[str, Any]:
        """Volta ao template padrão do projeto."""
        with _template_lock:
            custom = _custom_template(kind)
            custom.unlink(missing_ok=True)
            custom.with_suffix(".json").unlink(missing_ok=True)
            return _template_info(kind)

    @router.post("/api/research/{job_id}/open")
    def open_local(job_id: JobId) -> dict[str, Any]:
        """Abre o .docx no Word local (servidor roda na máquina do usuário)."""
        path = pipeline.docx_path(job_id)
        if not path:
            raise HTTPException(404, "Relatório ainda não gerado.")
        fresh = docx_ready(job_id)
        os.startfile(str(path))  # type: ignore[attr-defined]
        return {"ok": True, "docxStale": not fresh}

    return router

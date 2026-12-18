"""As rotas do sistema: a saúde do backend e do MainServer, a telemetria, as opções da tela e os arranjos."""
from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import APIRouter, Body, HTTPException

from . import __version__, config, mainserver as ms, mainserver_telemetria as telemetria
from . import fontes, pipeline, storage
from .config import (BOT_ENABLED, TEC_ENABLED, DEFAULTS, EFFORTS, MAINSERVER_URL, MODEL_EFFORTS, MODELS, PRICES, PRICES_CHECKED, USD_BRL)
from .steps import pretty_label

from .routes_research import ResearchRequest

log = logging.getLogger("deepresearch")
router = APIRouter()


@router.get("/api/health")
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
        "runtime": {"pipeline": pipeline.runtime_snapshot(), "mainserver": telemetria.snapshot()},
    }


@router.get("/api/arranjos")
def arranjos_decl() -> dict[str, Any]:
    """Os cards como receitas de blocos e os arranjos (ADR 0004, fase 5)."""
    from . import arranjos

    return arranjos.declaracao()


@router.get("/api/metrics")
def metrics() -> dict[str, Any]:
    """Telemetria operacional em tempo real (filas, semáforos, latências P50/P95, caches e hedges)."""
    return {
        "ok": True,
        "pipeline": pipeline.runtime_snapshot(),
        "mainserver": telemetria.snapshot(),
    }


@router.get("/api/options")
def options() -> dict[str, Any]:
    try:
        labels = fontes.rotulos()
        sources = [
            {"indexId": s["indexId"], "code": s["id"], "label": pretty_label(labels.get(s["indexId"], s["label"])),
             "records": s.get("recordCount"), **fontes.descricao(s["indexId"])}
            for s in ms.lexical_sources()
        ]
    except Exception:  # noqa: BLE001
        log.warning("Obras do MainServer indisponíveis", exc_info=True)
        sources = []
    return {"defaults": DEFAULTS, "models": MODELS, "efforts": EFFORTS, "modelEfforts": MODEL_EFFORTS, "sources": sources,
            "semanticAvailable": ms.semantic_available(),
            "legacySources": {"migrar": fontes.LEGADO, "retiradas": sorted(fontes.RETIRADAS)},
            "prices": {"models": PRICES, "checked": PRICES_CHECKED, "usdBrl": USD_BRL},
            "features": {"bot": BOT_ENABLED, "tec": TEC_ENABLED},
            "settingsKeys": sorted(ResearchRequest.model_fields)}  # o que a pesquisa aceita (scripts/benchmark.py)


_USER_DEFAULT_MODES = ("deep", "corpus", "bot")


def _load_user_defaults() -> dict[str, dict[str, Any]]:
    path = config.USER_DEFAULTS_PATH
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    return {k: v for k, v in raw.items() if k in _USER_DEFAULT_MODES and isinstance(v, dict)}


@router.get("/api/settings/defaults")
def get_user_defaults() -> dict[str, Any]:
    """Defaults fixados pelo usuário por modo (`deep`, `corpus`, `bot`), em `data/user_defaults.json`."""
    return {"defaults": _load_user_defaults()}


@router.put("/api/settings/defaults/{mode}")
def put_user_defaults(mode: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Fixa os parâmetros atuais de um modo como default do usuário em disco."""
    if mode not in _USER_DEFAULT_MODES:
        raise HTTPException(status_code=400, detail=f"Modo inválido: {mode}")
    data = _load_user_defaults()
    data[mode] = dict(payload)
    storage.write_json_atomic(config.USER_DEFAULTS_PATH, data)
    return {"ok": True, "mode": mode, "defaults": data}


@router.delete("/api/settings/defaults/{mode}")
def delete_user_defaults(mode: str) -> dict[str, Any]:
    """Remove o default fixado de um modo, voltando ao padrão de fábrica."""
    if mode not in _USER_DEFAULT_MODES:
        raise HTTPException(status_code=400, detail=f"Modo inválido: {mode}")
    data = _load_user_defaults()
    data.pop(mode, None)
    storage.write_json_atomic(config.USER_DEFAULTS_PATH, data)
    return {"ok": True, "mode": mode, "defaults": data}

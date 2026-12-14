"""As rotas do sistema: a saúde do backend e do MainServer, a telemetria, as opções da tela e os arranjos."""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter

from . import __version__, mainserver as ms, mainserver_telemetria as telemetria
from . import fontes, pipeline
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

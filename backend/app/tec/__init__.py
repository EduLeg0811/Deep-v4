"""Catálogo Global TEC — agregador sistêmico de técnicas das pesquisas concluídas."""
from __future__ import annotations

from .catalog import (
    clear_all,
    coverage,
    ensure_initialized,
    get_technique,
    ingest_after_done,
    ingest_research,
    list_occurrences,
    list_techniques,
    rebuild_all,
    remove_research,
    stats,
)
from .routes import router

__all__ = [
    "clear_all",
    "coverage",
    "ensure_initialized",
    "get_technique",
    "ingest_after_done",
    "ingest_research",
    "list_occurrences",
    "list_techniques",
    "rebuild_all",
    "remove_research",
    "router",
    "stats",
]

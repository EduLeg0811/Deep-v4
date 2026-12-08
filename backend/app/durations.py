"""Duração típica das partes do pipeline que não dão para medir por dentro (uma chamada à IA, a busca semântica):
média móvel das durações reais, por chave (etapa, modelo, esforço…), guardada junto às pesquisas. O Painel estima
o andamento delas pelo tempo com esse valor, que acompanha os Ajustes sem número fixo no código."""
from __future__ import annotations

import json
import logging
import threading

from .config import REPORTS_DIR
from .storage import write_text_atomic

log = logging.getLogger(__name__)

PATH = REPORTS_DIR / "durations.json"
ALPHA = 0.3  # peso da medição nova na média (as últimas ~5 pesquisas dominam)
_lock = threading.Lock()
_cache: dict[str, float] | None = None


def _load() -> dict[str, float]:
    global _cache
    if _cache is None:
        try:
            _cache = {k: float(v) for k, v in json.loads(PATH.read_text(encoding="utf-8")).items()}
        except (OSError, ValueError, AttributeError):
            _cache = {}
    return _cache


def typical(key: str, default: float) -> int:
    """Duração típica (ms) da chave; sem medição ainda, `default`."""
    with _lock:
        return round(_load().get(key, default))


def record(key: str, ms: float) -> None:
    """Soma uma duração real (ms) à média da chave."""
    if ms <= 0:
        return
    with _lock:
        data = _load()
        data[key] = ms if key not in data else (1 - ALPHA) * data[key] + ALPHA * ms
        try:
            PATH.parent.mkdir(parents=True, exist_ok=True)
            write_text_atomic(PATH, json.dumps({k: round(v) for k, v in sorted(data.items())}, indent=1))
        except OSError:
            log.warning("Durações típicas: não foi possível gravar %s", PATH, exc_info=True)

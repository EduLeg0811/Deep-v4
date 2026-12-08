"""O que as etapas depois da canônica (blocos, conferência, arranjos, captura dos cards) leem da pesquisa.

`ResearchRun` cumpre este protocolo (`tests/test_etapa.py`). Uma etapa dessas recebe `EtapaRun`, não a pesquisa
inteira: o que ela pode ler está aqui, e um teste monta só isto.
"""
from __future__ import annotations

import threading
from concurrent.futures import Future
from typing import Any, Protocol

from .citations import CitationBank
from .handoff import Handoffs


class EtapaRun(Protocol):
    term: str
    st: dict[str, Any]
    r: dict[str, Any]
    #: Os avisos do resultado (`Warnings`): `add(texto)`.
    warnings: Any
    bank: CitationBank | None
    #: Os conceitos de uma consulta com vários (vazio ou None no termo só).
    parts: list[str] | None
    pool: Any
    handoffs: Handoffs
    job: Any
    feed_lock: threading.Lock
    #: A ficha e os blocos de cada conceito, pedidos em `blocos_run.start` e esperados em `blocos_run.collect`.
    blocos_futures: list[tuple[str, Future]]

    def tab(self, name: str) -> dict[str, Any]: ...

    def sense_text(self) -> str: ...

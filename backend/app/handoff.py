"""Entregas entre as etapas de uma pesquisa (docs/historico/design_2026-11-08.md, item 1).

Uma etapa entrega um resultado com um nome e uma chave (`put("found", "Recin", trechos)`); outra espera por ele
(`get("found", "Recin")`). Quem espera nunca fica preso:
- a pesquisa cancelada ou encerrada com erro: `check` (dado na criação) levanta a exceção dela;
- ninguém mais vai entregar aquele nome (`close`): a espera devolve `default`;
- o prazo passou: `TimeoutError`.
Uma entrega vale uma vez: a primeira fica (a etapa que falha pode entregar o «nada» num `finally` sem apagar a boa).
"""
from __future__ import annotations

import threading
import time
from typing import Any, Callable

POLL = 0.5  # s: de quanto em quanto tempo quem espera confere se a pesquisa ainda está de pé


class Handoffs:
    def __init__(self, check: Callable[[], None] = lambda: None) -> None:
        self._check = check
        self._cond = threading.Condition()
        self._values: dict[tuple[str, str], Any] = {}
        self._closed: set[str] = set()

    def put(self, name: str, key: str, value: Any) -> None:
        """Entrega o resultado `name`/`key` (a primeira entrega vale; as seguintes são ignoradas)."""
        with self._cond:
            self._values.setdefault((name, key), value)
            self._cond.notify_all()

    def close(self, name: str) -> None:
        """Ninguém mais entrega `name`: quem espera uma chave que não veio recebe o `default` do seu `get`."""
        with self._cond:
            self._closed.add(name)
            self._cond.notify_all()

    def get(self, name: str, key: str, timeout: float | None = None, default: Any = None) -> Any:
        """O resultado entregue; `default` se o nome foi fechado sem ele. Levanta a exceção de `check` (pesquisa
        cancelada ou encerrada) e `TimeoutError` passado o prazo."""
        end = None if timeout is None else time.monotonic() + timeout
        with self._cond:
            while True:
                if (name, key) in self._values:
                    return self._values[(name, key)]
                if name in self._closed:
                    return default
                left = None if end is None else end - time.monotonic()
                if left is not None and left <= 0:
                    raise TimeoutError(f"{name}:{key} não chegou em {timeout} s")
                self._cond.wait(POLL if left is None else min(POLL, left))
                self._cond.release()  # confere a pesquisa sem segurar a trava (check pode demorar ou levantar)
                try:
                    self._check()
                finally:
                    self._cond.acquire()

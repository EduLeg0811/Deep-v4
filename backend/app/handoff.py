"""Entregas entre as etapas de uma pesquisa (docs/historico/design_2026-11-08.md, item 1).

Uma etapa entrega um resultado com um nome e uma chave (`put(CANONICA, "Recin", base)`); outra espera por ele
(`get(CANONICA, "Recin")`). Os nomes são os do catálogo `ENTREGAS`; outro nome é recusado. Quem espera nunca fica preso:
- a pesquisa cancelada ou encerrada com erro: `check` (dado na criação) levanta a exceção dela;
- ninguém mais vai entregar aquele nome (`close`): a espera devolve `default`;
- o prazo passou: `TimeoutError`.
Uma entrega vale uma vez: a primeira fica (a etapa que falha pode entregar o «nada» num `finally` sem apagar a boa).
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any, Callable

POLL = 0.5  # s: de quanto em quanto tempo quem espera confere se a pesquisa ainda está de pé

ENTRADA = "entrada"
CANONICA = "canonica"
LEXICA = "lexica"
LEXICA_CONCEITO = "lexica_conceito"
NOTAS = "notas"
NUMERADA = "numerada"
MOSTRADOS = "shown"
SEMANTICA = "semantica"
NUCLEO = "nucleo"


@dataclass(frozen=True)
class Entrega:
    """Uma entrega do catálogo: o que vale (por chave), quem entrega e quem fecha o nome (depois do fecho, quem espera
    uma chave que não veio recebe o `default`). Um `get` sem prazo só espera um nome que alguém fecha."""
    nome: str
    valor: str
    chave: str
    entrega: str
    fecha: str = ""


ENTREGAS: dict[str, Entrega] = {e.nome: e for e in (
    Entrega(ENTRADA, "bases.Entrada (a base de entrada avaliada)", "o conceito",
            "run_concept.canon; run_multi (cada conceito da relação)", "research.run, depois da canônica"),
    Entrega(CANONICA, "bases.Canonica, ou None sem canônica", "o conceito, ou bases.RELACAO",
            "run_concept.canon; run_multi (None no erro; a da relação)",
            "research.run, depois das vitrines; run_neology sem Neologia"),
    Entrega(LEXICA, "True: a busca léxica do termo terminou em todas as obras", '""', "run_lexical"),
    Entrega(LEXICA_CONCEITO, "True: a busca do conceito terminou em todas as obras", "o conceito", "run_lexical",
            "run_lexical, com as notas de todas as obras"),
    Entrega(NOTAS, "True: as notas da IA de todas as obras chegaram", '""', "run_lexical",
            "run_lexical, com as notas de todas as obras"),
    Entrega(NUMERADA, "True: a base numerada da Neologia está pronta", '""', "run_neology",
            "research.run, depois das vitrines"),
    Entrega(MOSTRADOS, "set das formas que a Neologia já mostra, ou None", "o conceito", "run_neology",
            "research.run, depois das vitrines"),
    Entrega(SEMANTICA, "Future da busca semântica", '""', "run_side", "run_side, sem semântica"),
    Entrega(NUCLEO, "os blocos do núcleo do conceito, ou None sem eles", "o conceito", "blocos_run",
            "blocos_run.collect"),
)}


def _no_catalogo(name: str) -> None:
    if name not in ENTREGAS:
        raise KeyError(f"entrega fora do catálogo (handoff.ENTREGAS): {name!r}")


class Handoffs:
    def __init__(self, check: Callable[[], None] = lambda: None) -> None:
        self._check = check
        self._cond = threading.Condition()
        self._values: dict[tuple[str, str], Any] = {}
        self._closed: set[str] = set()

    def put(self, name: str, key: str, value: Any) -> None:
        """Entrega o resultado `name`/`key` (a primeira entrega vale; as seguintes são ignoradas)."""
        _no_catalogo(name)
        with self._cond:
            self._values.setdefault((name, key), value)
            self._cond.notify_all()

    def close(self, name: str) -> None:
        """Ninguém mais entrega `name`: quem espera uma chave que não veio recebe o `default` do seu `get`."""
        _no_catalogo(name)
        with self._cond:
            self._closed.add(name)
            self._cond.notify_all()

    def get(self, name: str, key: str, timeout: float | None = None, default: Any = None) -> Any:
        """O resultado entregue; `default` se o nome foi fechado sem ele. Levanta a exceção de `check` (pesquisa
        cancelada ou encerrada) e `TimeoutError` passado o prazo."""
        _no_catalogo(name)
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

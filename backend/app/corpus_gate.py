"""A porta do corpus: toda leitura do corpus pelo MainServer passa por aqui, dizendo a sua categoria da ADR 0001.

Quem lê o corpus escreve a categoria na chamada: `corpus_gate.conteudo.occurrences(...)`,
`corpus_gate.lingua.term_context(...)`. Cada categoria só tem as leituras que a regra das bases lhe permite; pedir
outra é `AttributeError` (a leitura de apoio, por exemplo, não faz busca semântica).

1. `conteudo` — a formação da base de entrada (busca léxica e semântica, verbete e glossário como trechos fixos, a
   relação, o termo raro) e as vitrines independentes. É a única que traz trecho que um card lê, a tela mostra ou o
   texto cita.
2. `lingua` — o vocabulário: formas, contagens, posições, sinônimos. Devolve formas, números, posições e decisões;
   quando mostra um parágrafo a um modelo, é só para a decisão sobre o vocabulário.
3. `apoio` — o entorno ou o verbete inteiro de um trecho que já está na canônica; não cria trecho nem número [T#].
4. `consulta_livre` — a Busca Corpus, à parte da pesquisa (emenda de 06/12/2026).

Que módulo usa que categoria é decisão do usuário: `tests/test_arquitetura_bases.py` guarda a lista, e nenhum módulo
fora deste chama as leituras do corpus do cliente (`mainserver`).

A chamada vai ao cliente no momento de cada leitura (`getattr(ms, nome)`), então quem troca `ms.occurrences` num
teste continua trocando a leitura de todos.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from . import mainserver as ms

# as leituras do corpus do cliente do MainServer; `llm` só com `rag=True` (a IA consultando o corpus)
LEITURAS = frozenset({"occurrences", "occurrences_all", "occurrences_multi", "occurrences_ordered", "occurrences_forms",
                      "boolean_search", "semantic_overview", "term_context", "verbete_full", "paragraphs", "llm"})


class Categoria:
    """Uma categoria da ADR 0001 com as leituras que ela permite."""

    def __init__(self, nome: str, leituras: set[str]) -> None:
        assert leituras <= LEITURAS, sorted(leituras - LEITURAS)
        self.nome = nome
        self.leituras = frozenset(leituras)

    def __getattr__(self, leitura: str) -> Callable[..., Any]:
        if leitura not in self.__dict__.get("leituras", ()):
            raise AttributeError(f"a leitura «{leitura}» não é da categoria «{self.__dict__.get('nome')}» (ADR 0001)")
        if leitura == "llm":
            return lambda *a, **k: ms.llm(*a, **{**k, "rag": True})
        return lambda *a, **k: getattr(ms, leitura)(*a, **k)

    def __repr__(self) -> str:
        return f"Categoria({self.nome!r})"


conteudo = Categoria("conteúdo", {"occurrences", "occurrences_multi", "boolean_search", "semantic_overview",
                                  "term_context", "verbete_full"})
lingua = Categoria("língua", {"occurrences", "occurrences_multi", "occurrences_ordered", "occurrences_forms",
                              "boolean_search", "term_context", "verbete_full", "llm"})
apoio = Categoria("apoio", {"paragraphs", "verbete_full", "occurrences"})
consulta_livre = Categoria("consulta livre", {"boolean_search", "occurrences"})

CATEGORIAS = {c.nome: c for c in (conteudo, lingua, apoio, consulta_livre)}

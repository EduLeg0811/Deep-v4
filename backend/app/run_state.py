"""Containers tipados de estado e artefatos intermediários por estágio de `ResearchRun`.

Substitui os ~45 atributos soltos antes declarados no `__init__` por contêineres nomeados por domínio
(`context`, `lexical`, `multi`, `concept`, `side`), mantendo descritores explícitos em `ResearchRun` para que
todos os mixins (`run_*.py`) e testes continuem lendo e escrevendo os mesmos nomes sem duplicação de estado.
"""
from __future__ import annotations

from concurrent.futures import Future
from dataclasses import dataclass, field
from typing import Any

from . import funnel


@dataclass
class ContextState:
    """Artefatos das etapas de contexto, glossário, obras e verbetes."""

    sources: list[dict[str, Any]] = field(default_factory=list)
    label_by_index: dict[str, str] = field(default_factory=dict)
    selected: set[str] | list[str] = field(default_factory=list)
    scope_info: dict[str, Any] = field(default_factory=dict)
    gl_pinned: list[funnel.Entry] = field(default_factory=list)
    sense_future: Future[Any] | None = None
    ctx_future: Future[Any] | None = None
    def_future: Future[Any] | None = None
    part_ctx: dict[str, Future[Any]] = field(default_factory=dict)
    part_sense: dict[str, Future[Any]] = field(default_factory=dict)
    verbete_cache: dict[str, Future[Any]] = field(default_factory=dict)
    expansion_cache: dict[str, Future[Any]] = field(default_factory=dict)


@dataclass
class LexicalState:
    """Artefatos das buscas léxicas, camadas do Thesaurus e funil de entrada."""

    lex_sources: list[dict[str, Any]] = field(default_factory=list)
    lex_srcs: list[dict[str, Any]] = field(default_factory=list)
    entrada: list[funnel.Entry] = field(default_factory=list)
    entrada_raw: list[dict[str, Any]] = field(default_factory=list)
    forms_future: Future[Any] | None = None
    rare_future: Future[Any] | None = None
    layer_future: Future[Any] | None = None
    sister_future: Future[Any] | None = None
    lex_futures: list[Future[Any]] = field(default_factory=list)
    ai_pool_n: int = 0
    fetch_n: int = 0
    capped: list[str] = field(default_factory=list)
    corpus_expanded: Any = None
    forms_extra: int = 0
    lex_halves: int = 0
    lex_searched_ids: set[str] = field(default_factory=set)
    notes_n: int = 0
    writing: bool = False


@dataclass
class MultiState:
    """Artefatos exclusivos de consultas multiconceito (modo `each` e `relation`)."""

    part_futs: list[Future[Any]] = field(default_factory=list)
    rel_fut: Future[Any] | None = None
    rel_excerpts: str = ""
    part_rated: dict[str, list[funnel.Entry]] = field(default_factory=dict)
    part_raw: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    part_searched_ids: dict[str, set[str]] = field(default_factory=dict)
    part_syn: dict[str, Future[Any]] = field(default_factory=dict)
    entrada_cache: dict[str, Future[Any]] = field(default_factory=dict)
    search_ids: list[dict[str, Any]] = field(default_factory=list)
    part_field: dict[str, dict[str, Any]] = field(default_factory=dict)


@dataclass
class ConceptState:
    """Artefatos de síntese conceitual, revisão do Orquestrador e contagem neológica."""

    reading: dict[str, Any] = field(default_factory=dict)
    theme_raw: dict[str, dict[str, Any]] = field(default_factory=dict)
    card_redo: dict[str, dict[str, Any]] = field(default_factory=dict)
    reviews: list[dict[str, Any]] = field(default_factory=list)
    neo_canons: int = 0
    blocos_futures: list[tuple[str, Future[Any]]] = field(default_factory=list)


@dataclass
class SideState:
    """Artefatos paralelos: Orquestrador, Semântica, Grafo, Associados e Vitrines."""

    orch_future: Future[Any] | None = None
    orch_fallback: dict[str, Any] | None = None
    sem_future: Future[Any] | None = None
    sem_raw_future: Future[Any] | None = None
    sem_payload: dict[str, Any] | None = None
    prep_future: Future[Any] | None = None
    assoc_future: Future[Any] | None = None
    show_futures: dict[str, Future[Any]] | None = None
    show_closed: bool = False
    show_stored: bool = False
    th_future: Future[Any] | None = None
    tax_future: Future[Any] | None = None


@dataclass
class Tamanhos:
    """Os tamanhos que saem dos Ajustes, calculados uma vez no `__init__` da pesquisa (research._tamanhos)."""

    n: int  # trechos exibidos por obra (lexicalPerSource), na léxica e na semântica
    ordering: str
    explain: bool  # os N mais explicativos: a nota da IA sobre todos os avaliados
    pool_n: int  # os N exibidos e a reserva do «Mostrar mais» (3×N por obra)
    ai_pool_want: int  # aiPool: parágrafos avaliados por obra
    ai_total: int  # aiTotal: o teto somado das obras
    cand_factor: int  # candidatos da semântica por exibido (o excedente alimenta o «Mostrar mais»)
    sem_want: int  # candidatos da semântica
    dedupe: bool  # híbrida: a semântica tira o que a léxica já trouxe
    drop_literal: bool  # híbrida: a semântica fica só com os trechos sem o termo literal
    show_n: int  # showcaseTotal: o que cada vitrine mostra (0: desligadas)

    @property
    def m_total(self) -> int:
        return self.n


class RunStateField:
    """Descritor de dados que delega `self.<attr>` para `self.<bucket>.<attr>`."""

    def __init__(self, bucket: str, attr: str) -> None:
        self.bucket = bucket
        self.attr = attr

    def __get__(self, instance: Any, owner: Any = None) -> Any:
        if instance is None:
            return self
        return getattr(getattr(instance, self.bucket), self.attr)

    def __set__(self, instance: Any, value: Any) -> None:
        setattr(getattr(instance, self.bucket), self.attr, value)


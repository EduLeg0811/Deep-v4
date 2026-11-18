"""O registro dos cards (docs/adr/0002-cards-num-contrato-unico.md; CONTEXT.md, «Cards»).

Card é o que aparece na tela, numa aba, como resultado da pesquisa; etapa é o que alimenta os cards (Sentido pelo
corpus, ponte, notas, triagem) e não está aqui. Cada card declara o seu contrato: a aba, a categoria, o que lê, como
escolhe a sua base temática (com mínimo e máximo), quem o produz, os extras que recebe e as conferências que passa.

Categorias: conteúdo (redige a partir da base temática), língua (lê só a palavra ou o vocabulário), apoio (mostra o
verbete inteiro ou trechos da canônica sem redigir) e visualização (mostra as bases, os dados ou números).

Lote 1: o registro descreve o que cada card faz hoje (nada muda); `execute` roda os cards que o backend produz, com o
mesmo registro de tempo e de erro para todos (`r["cardRuns"]`). Os lotes seguintes passam a ler daqui o que hoje está
espalhado (tematica.CARDS, prompts.MODULE_ORDER).
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable, TypeVar

from . import tematica
from .config import DEFAULTS
from .textutil import norm

if TYPE_CHECKING:
    from .research import ResearchRun

T = TypeVar("T")

CATEGORIAS = ("conteudo", "lingua", "apoio", "visualizacao")
# o que o card lê: a palavra (sem o corpus), a sua base temática, a canônica inteira, a base de entrada, as contagens
# (leitura da língua), trechos de apoio (verbete inteiro, entorno) ou os dados da pesquisa (formas, orquestração)
LEITURAS = ("palavra", "tematica", "canonica", "entrada", "contagens", "apoio", "dados")
# como o card de conteúdo escolhe a base temática na canônica
SELECOES = ("triagem", "aspectos", "formas", "foco", "relacao", "nenhuma")  # triagem: tematica.py
CONFERENCIAS = ("citacoes", "tipo_de_item", "repetidos_no_grupo", "repetidos")


@dataclass(frozen=True)
class Card:
    key: str
    aba: str
    titulo: str
    categoria: str
    le: str
    produtor: str  # quem o produz hoje («tela»: a interface monta com os dados da pesquisa)
    selecao: str = "nenhuma"
    minimo: int = 0
    maximo: int = 0
    extras: tuple[str, ...] = ()
    conferencias: tuple[str, ...] = ()
    por_conceito: bool = True
    ajuste: str | None = None  # o Ajuste que liga e desliga o card
    grupo: str | None = None


RELACAO_DEFS = 10  # na Relação, trechos de definição e características de cada conceito, além do verbete dele


def _tematico(key: str, aba: str, titulo: str, conferencias: tuple[str, ...] = ("citacoes",),
              ajuste: str | None = None) -> Card:
    """Um card de conteúdo com base temática pela triagem (tematica.TEMATICAS dá o mínimo e o máximo; tematica.CARDS,
    os extras)."""
    b = tematica.TEMATICAS[key]
    bc = tematica.CARDS[key]
    return Card(key, aba, titulo, "conteudo", "tematica", "cards", "triagem", int(b["min"]), int(b["max"]),
                extras=tuple(bc.get("extras", ())), conferencias=conferencias, grupo=bc.get("group"), ajuste=ajuste)
_LIST: list[Card] = [
    # Visão geral
    Card("termos_da_pesquisa", "geral", "Termos da pesquisa", "visualizacao", "dados", "tela"),
    Card("foco", "geral", "Foco da pesquisa", "conteudo", "canonica", "run_focus", "foco",
         conferencias=("citacoes",)),
    Card("panoramas", "geral", "Panoramas", "visualizacao", "contagens", "tela"),
    Card("mapa", "mapa", "Mapa didático", "visualizacao", "dados", "tela", por_conceito=False),
    Card("orquestracao", "relatorio", "Orquestração", "visualizacao", "dados", "tela", por_conceito=False),
    # Compreensão (1.6.000, ADR 0005): o conteúdo sai dos blocos (bloco.py, arranjos.py), não de cards daqui; o antigo
    # Dossiê, as Analogias, Casuística, Autopesquisa, Desambiguação, Descritores e a Sistematização saíram do registro
    Card("definologia", "compreensao", "Definologia (verbete)", "apoio", "apoio", "concept_verbete"),
    # a base temática da Relação: até 60 parágrafos conjuntos (mínimo 4) e RELACAO_DEFS por conceito (ADR 0002, decisão 6)
    Card("relacao", "compreensao", "Relação entre os conceitos", "conteudo", "tematica", "relation_job", "relacao", 4, 60,
         conferencias=("citacoes",), por_conceito=False),
    Card("tabelas_comparativas", "compreensao", "Tabelas comparativas", "conteudo", "tematica", "_comparison_tables",
         "relacao", conferencias=("citacoes",), por_conceito=False, ajuste="comparisonTables"),
    # Interrelações: as Relações Interdisciplinares (busca na web; desligadas no padrão, Ajuste próprio)
    _tematico("especialidades", "interrelacoes", "Especialidades", (), ajuste="interdisciplinar"),
    Card("par_no_corpus", "interrelacoes", "O par no corpus", "visualizacao", "dados", "tela", por_conceito=False),
    # Terminologia (só a palavra)
    Card("definicao_lexicografica", "terminologia", "Definição lexicográfica", "lingua", "palavra", "cards"),
    Card("etimologia", "terminologia", "Etimologia", "lingua", "palavra", "cards"),
    Card("sinonimia", "terminologia", "Sinonímia", "lingua", "palavra", "cards"),
    Card("traducao", "terminologia", "Tradução", "lingua", "palavra", "cards"),
    Card("cognatos", "terminologia", "Cognatos", "lingua", "palavra", "cards"),
    # Neologia (a Neologia produz os cards de língua e de contagem de uma vez)
    Card("neo_definicoes", "neo", "Definologia conscienciológica", "apoio", "canonica", "neologia"),
    Card("neo_etimologia", "neo", "Etimologia conscienciológica", "lingua", "palavra", "neologia"),
    Card("neo_cronologia", "neo", "Cronologia do Termo", "visualizacao", "contagens", "neologia"),
    Card("neo_defcrono", "neo", "Cronologia das Definições", "visualizacao", "contagens", "neologia"),
    Card("neo_locucoes", "neo", "Locuções conscienciológicas", "lingua", "contagens", "neologia"),
    Card("neo_derivados", "neo", "Neologismos derivados", "lingua", "contagens", "neologia"),
    Card("neo_formas", "neo", "Formas, grafias e siglas", "lingua", "contagens", "neologia"),
    Card("sinonimologia", "neo", "Sinonimologia", "conteudo", "tematica", "cards", "formas", 0, 120,
         extras=tuple(tematica.CARDS["sinonimologia"].get("extras", ())), conferencias=("citacoes", "tipo_de_item")),
    Card("termos_associados", "neo", "Termos Associados", "conteudo", "canonica", "run_associated"),
    # as bases e os dados da pesquisa
    Card("busca_lexica", "lexica", "Busca léxica", "visualizacao", "entrada", "tela"),
    Card("busca_expandida", "expandida", "Busca expandida", "visualizacao", "entrada", "tela"),
    Card("busca_semantica", "semantica", "Busca semântica", "visualizacao", "entrada", "tela", por_conceito=False),
    Card("canonica", "base", "Base canônica", "visualizacao", "canonica", "tela"),
    Card("grafo", "grafo", "Grafo", "visualizacao", "canonica", "graph", por_conceito=False, ajuste="graphPrefetch"),
    Card("vitrine_verbetes", "verbetes", "Verbetes sugeridos", "apoio", "apoio", "showcase", por_conceito=False,
         ajuste="showcaseTotal"),
    Card("vitrine_pensatas", "pensatas", "Pensatas selecionadas", "apoio", "apoio", "showcase", por_conceito=False,
         ajuste="showcaseTotal"),
    Card("thesaurus", "thesaurus", "Thesaurus", "lingua", "contagens", "tela"),
    Card("familia", "familia", "Família Léxica", "lingua", "contagens", "tela"),
]
CARDS: dict[str, Card] = {c.key: c for c in _LIST}
# os cards que saíram na 1.6.000 (ADR 0005): o conteúdo deles sai dos blocos; ficam nomeados para ler as pesquisas antigas
SAIRAM = frozenset({"dossie", "analogias_atributos", "analogias_parafatos", "analogias_campos", "analogias_antagonicos",
                    "casuistica", "autopesquisa", "desambiguacao", "descritores", "sistematizacao"})


def card(key: str) -> Card:
    """O contrato do card (KeyError para um card fora do registro)."""
    return CARDS[key]


def card_units(order: list[str]) -> list[str]:
    """As unidades de trabalho na ordem dada: cada card sozinho, e cada grupo uma vez só (no lugar do primeiro)."""
    units: list[str] = []
    for k in order:
        c = CARDS.get(k)
        unit = (c.grupo if c and c.grupo else tematica.CARDS.get(k, {}).get("group")) or k
        if unit not in units:
            units.append(unit)
    return units


def group_members(group: str, order: list[str]) -> list[str]:
    return [k for k in order if (CARDS.get(k).grupo if k in CARDS else tematica.CARDS.get(k, {}).get("group")) == group]


def extras_of(key: str) -> tuple[str, ...]:
    return CARDS[key].extras if key in CARDS else tuple(tematica.CARDS.get(key, {}).get("extras", ()))


def reads_of(key: str, cite_fallback: bool = False) -> str:
    if key in tematica.CARDS:
        return tematica.CARDS[key]["reads"]
    c = CARDS.get(key)
    if c is not None:
        if c.le == "palavra":
            return "word"
        if c.le == "canonica":
            return "corpus"
        if c.le == "tematica":
            return "base" if c.selecao == "formas" else "thematic"
    return "thematic" if cite_fallback else "word"


# Ajuste «Abas» (tabs, 1.5.039; antes «Aba em foco», focusTab, 1.4.218): só as abas marcadas e as essenciais são
# produzidas; as outras nem carregam nem chamam a IA. As essenciais mostram o que a pesquisa calcula de qualquer jeito
# (ou de que as outras etapas dependem). A Relação e as Tabelas comparativas da consulta «A e B» seguem sempre.
# 1.6.000 (ADR 0005): a Compreensão (os blocos) sai sempre, e os cards dela se escolhem um a um (`cardsBlocos`); as
# Interrelações saem com o Ajuste `interdisciplinar` (desligado no padrão). As abas antigas (Dossiê, Sistematização,
# «Compreensão (blocos)») só existem nas pesquisas antigas.
# 1.6.003: os ids de aba ganharam o nome da aba (aprof → compreensao, inter → interrelacoes, cosmo → terminologia,
# lexexp → expandida); a API e as pesquisas antigas trazem os de antes (aba_id os traduz; schema.py migra o resultado).
# As Interrelações saem com as Relações Interdisciplinares ligadas ou na consulta «A e B» (o par no corpus).
ABAS_SEMPRE = ("geral", "lexica", "expandida", "semantica", "base", "thesaurus", "familia", "relatorio", "compreensao")
RELACAO_SEMPRE = ("relacao", "tabelas_comparativas")  # o eixo da consulta «A e B»
ABAS_ESCOLHA = ("mapa", "caderno", "neo", "terminologia", "verbetes", "pensatas", "grafo")
ABAS_ANTIGAS = {"aprof": "compreensao", "inter": "interrelacoes", "cosmo": "terminologia", "lexexp": "expandida"}


def aba_id(aba: str) -> str:
    """O id de hoje de uma aba (os de antes da 1.6.003 traduzidos)."""
    return ABAS_ANTIGAS.get(aba, aba)


def tab_on(aba: str, st: dict[str, Any]) -> bool:
    """A aba é produzida nesta pesquisa: as essenciais sempre; as Interrelações, com as Relações Interdisciplinares
    ligadas ou numa consulta de vários conceitos; as outras, se marcadas em `tabs`. Sem `tabs` (pesquisas e clientes
    antigos), vale o «Aba em foco»: vazio = todas; com uma aba, só ela."""
    aba = aba_id(aba)
    if aba in ABAS_SEMPRE:
        return True
    if aba == "interrelacoes":
        return bool(st.get("interdisciplinar", DEFAULTS["interdisciplinar"])) or st.get("multiMode") in ("each", "relation")
    tabs = st.get("tabs")
    if tabs is not None:
        return aba in {aba_id(t) for t in tabs}
    focus = aba_id(str(st.get("focusTab") or ""))
    return not focus or aba == focus


def active_order(order: list[str], st: dict[str, Any]) -> list[str]:
    """Os cards de `order` (prompts.MODULE_ORDER) que estão no registro, com a aba ativa e o Ajuste ligado (a ordem
    lista também os cards que saíram, para ler as pesquisas antigas)."""
    return [k for k in order if k in CARDS and enabled(k, st)]


def enabled(key: str, st: dict[str, Any]) -> bool:
    """O card é produzido: a aba dele está ativa e o Ajuste dele, ligado (sem Ajuste próprio, sempre)."""
    if key not in RELACAO_SEMPRE and not tab_on(card(key).aba, st):
        return False
    name = card(key).ajuste
    if name is None:
        return True
    value = st.get(name, DEFAULTS.get(name))
    return bool(value) and (not isinstance(value, (int, float)) or value > 0)


_CITE = re.compile(r"\bT\d+\b")


def alerts(key: str, payload: dict[str, Any]) -> list[str]:
    """As conferências fixas de um card (ADR 0002, decisão 7), sobre o que ele produziu: erro, vazio, sem citação
    (quem deve citar), citações removidas e base insuficiente (menos trechos que o mínimo, ou completada abaixo do
    corte). O tipo de item (só a Sinonimologia, por ora) é conferido pelo produtor, antes."""
    spec = card(key)
    out: list[str] = []
    content = str(payload.get("content") or "")
    if payload.get("error"):
        out.append("erro")
    elif not content.strip() and not payload.get("note"):
        out.append("vazio")
    if "citacoes" in spec.conferencias and content.strip() and not (payload.get("citations") or _CITE.search(content)):
        out.append("sem_citacao")
    if payload.get("citationsRemoved"):
        out.append("citacoes_removidas")
    focus = payload.get("focus")
    if payload.get("thematicWeak") or (spec.minimo and isinstance(focus, list) and len(focus) < spec.minimo):
        out.append("base_insuficiente")
    return out


_ITEM = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+(?:\*\*)?([^:*\[\n]{2,80})", re.M)


def _items(content: str) -> set[str]:
    return {norm(m.group(1)).strip(" .:-") for m in _ITEM.finditer(content or "")} - {""}


def repeated(modules: dict[str, dict[str, Any]]) -> dict[str, list[str]]:
    """Os cards de conteúdo que listam o mesmo item que outro card (ADR 0002, decisão 7: só sinalizado, para a
    revisão do Orquestrador). Dentro de um grupo (as analogias) os repetidos já saem, e não contam aqui."""
    group = {k: (CARDS[k].grupo if k in CARDS and CARDS[k].grupo else k) for k in modules}
    items = {k: _items(str(p.get("content") or "")) for k, p in modules.items()
             if k in CARDS and CARDS[k].categoria == "conteudo" and not p.get("error")}
    out: dict[str, list[str]] = {}
    for a, ia in items.items():
        for b, ib in items.items():
            if a != b and group[a] != group[b] and ia & ib:
                out.setdefault(a, []).append(b)
    return out


EMPTY_NOTE = ("A base não trouxe nenhum item que passe no critério deste card: ele ficou vazio para não ser completado "
              "com item fraco.")


def mark_empty(payload: Any) -> None:
    """O card de conteúdo que saiu vazio sem erro nem aviso diz que ficou vazio (1.4.217; antes, nada na tela)."""
    if (isinstance(payload, dict) and not payload.get("error") and not payload.get("note")
            and not str(payload.get("content") or "").strip()):
        payload["note"] = EMPTY_NOTE


def execute(run: "ResearchRun", key: str | list[str], produce: Callable[[], T], part: str = "",
            view: Callable[[Any], dict[str, Any] | None] | None = None) -> T:
    """Roda um card (ou um produtor de vários: a «neologia», os quatro blocos das analogias numa chamada) com o mesmo
    registro para todos: tempo, estado, erro e as conferências em `r["cardRuns"]`, um por card (por conceito,
    «conceito::card»). Os cards de conteúdo levam também `alerts` no próprio resultado. `view` mostra às conferências
    o que o produtor guardou em outro lugar (o dossiê, o Foco, a Sistematização). O erro segue para quem chamou,
    como antes (cada produtor já o trata)."""
    if isinstance(key, list):
        keys = key
    else:
        keys = [key] if key in CARDS else [c.key for c in _LIST if c.produtor == key]
    if not keys or any(k not in CARDS for k in keys):
        raise KeyError(f"card fora do registro: {key}")
    t0 = time.perf_counter()
    status, error = "done", None
    found: dict[str, list[str]] = {}
    try:
        out = produce()
        shown = view(out) if view else out
        if isinstance(shown, dict):
            for k in keys:
                payload = shown.get(k) if len(keys) > 1 else shown
                if isinstance(payload, dict) and CARDS[k].categoria == "conteudo":
                    found[k] = alerts(k, payload)  # antes do aviso: o vazio sem explicação fica no alerta
                    if found[k] and not view:
                        payload["alerts"] = found[k]
                    if not view:
                        mark_empty(payload)
        return out
    except Exception as exc:
        status, error = "error", str(exc)[:200]
        raise
    finally:
        ms = round(1000 * (time.perf_counter() - t0))
        with run.feed_lock:
            runs = run.r.setdefault("cardRuns", {})
            for k in keys:
                row: dict[str, Any] = {"categoria": CARDS[k].categoria, "status": status, "ms": ms}
                if error:
                    row["error"] = error
                if found.get(k):
                    row["alerts"] = found[k]
                runs[f"{part}::{k}" if part else k] = row


def flag_repeated(run: "ResearchRun", modules: dict[str, dict[str, Any]], part: str = "") -> None:
    """Sinaliza a repetição entre cards de conteúdo, no card e no registro da pesquisa."""
    rep = repeated(modules)
    with run.feed_lock:
        runs = run.r.setdefault("cardRuns", {})
        for k, others in rep.items():
            tags = [f"repete:{o}" for o in others]
            modules[k]["alerts"] = [*(modules[k].get("alerts") or []), *tags]
            row = runs.setdefault(f"{part}::{k}" if part else k, {"categoria": CARDS[k].categoria})
            row["alerts"] = [*(row.get("alerts") or []), *tags]

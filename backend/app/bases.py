"""As três bases de trechos (CONTEXT.md; docs/DECISOES.md, 0001).

base de entrada → base canônica → base temática de cada card.

- **Base de entrada** (`Entrada`): tudo o que a busca léxica e semântica trouxe do corpus com os termos de busca, mais
  os trechos fixos (verbete e glossário). Cada trecho tem uma nota (0–1, a mesma pergunta e escala para todos) e o
  seu aspecto, dados uma vez, ao entrar.
- **Base canônica** (`canonica`): o único lugar do corte, do teto e das cotas; numera os trechos [T#]. Depois
  de todas as canônicas da pesquisa, o banco de citações é selado (`CitationBank.seal`).
- **Base temática**: o que cada card escolhe dentro da canônica. A temática geral (`GERAL_MAX` trechos, com vagas
  por aspecto) é a da Compreensão, da Sinonimologia e dos cards sem triagem; os cards com triagem têm a sua (tematica.py).

Entregas (handoff.py, feitas por `run_concept.canon`): `ENTRADA` (a `Entrada` do conceito) e `CANONICA` (a canônica do
conceito, como dict).
"""
from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, TypedDict

from . import clusters, funnel
from .citations import CitationBank, entries_text
from .config import DEFAULTS
from .handoff import CANONICA, ENTRADA
from .rerank import sense_input
from .textutil import plain

if TYPE_CHECKING:
    from .research import ResearchRun

# As cotas da canônica
LAYER_SHARE = {"familia": 0.25, "vizinhanca": 0.15, "sinonimos": 0.25}  # parte de cada camada (sinonimos: termo raro)
CANON_FOCUS = 20  # teto de trechos da base apontados a cada card como os mais pertinentes ao seu aspecto
CANON_FOCUS_SHARE = 0.4  # parte da base apontada a cada card (base pequena: cards com trechos diferentes)
CANON_FOCUS_MIN = 6
CANON_TEXT = 2200  # texto de cada trecho guardado na pesquisa (aba Canônica): o mesmo que o modelo lê
RATED_TEXT = 700  # texto de cada parágrafo avaliado que não entrou na base (aba Canônica, painel lateral)

RELACAO = "__relacao__"  # a chave da base da relação na entrega CANONICA
# temática geral: a Compreensão e a Sinonimologia leem até tantos trechos da canônica, com vagas por aspecto (08/11:
# a canônica cresceu a 800; 200 era o tamanho dela validado pelos benchmarks de 26/10)
# 1.4.219: o aforismo curto de nota baixa só entra se faltar trecho (em «Paracérebro», 60 dos 212 trechos tinham menos
# de 160 caracteres). O teto caiu a 120 na 1.4.219 e voltou a 200 na 1.4.220: com 120, o dossiê de «Paracérebro» passou
# de 28 a 17 trechos citados e as Características de 8 a 3 itens (docs/historico/piloto_compreensao_2026-11-10.md, seção 7)
GERAL_MAX = 200
SHORT_CHARS = 160  # o trecho curto (em geral uma ortopensata de uma frase)
SHORT_KEEP = 7.0  # nota (0–10) a partir da qual o trecho curto concorre como os demais
STRONG_QUORUM = 40  # a partir de tantos trechos densos, fragmentos curtos limítrofes (< 3,0) não entram no dossiê
BORDERLINE_CUT = 3.0


def cut(st: dict[str, Any]) -> int:
    """O corte da nota (0–10) dos Ajustes."""
    return int(st.get("aiCanonCut", DEFAULTS["aiCanonCut"]))


def size(st: dict[str, Any]) -> int:
    """O teto da base canônica dos Ajustes."""
    return int(st.get("aiCanon", DEFAULTS["aiCanon"]))


def floor(st: dict[str, Any]) -> float:
    """A nota mínima (0–10) para entrar na canônica: o corte, nunca abaixo de quem só menciona o termo."""
    return max(cut(st), funnel.MENTION_FLOOR)


@dataclass
class Entrada:
    """A base de entrada de um conceito."""
    term: str
    entries: list[funnel.Entry]  # os avaliados (léxica, camadas do Thesaurus, semântica)
    fixos: list[funnel.Entry] = field(default_factory=list)  # verbete e glossário: sempre passam à canônica


class Canonica(TypedDict):
    entries: list[funnel.Entry]
    ids: list[str]
    text_ids: list[str]
    text: str
    read: int
    found: int
    focus: Callable[[str], list[str] | None]
    below: list[funnel.Entry]
    public: dict[str, Any]
    keyed: list[tuple[str, str]]


def geral(found: list[funnel.Entry], term: str) -> list[funnel.Entry]:
    """A temática geral: até `GERAL_MAX` trechos da canônica (sem os fixos), com vagas por aspecto, na ordem dela. O
    trecho curto de nota abaixo de `SHORT_KEEP` só preenche as vagas que os demais não ocupam; fragmentos curtos
    limítrofes (< 3,0) também saem quando já há quórum forte (`STRONG_QUORUM`)."""
    def short(e: funnel.Entry) -> bool:
        s = funnel.score10(e)
        return len(clusters.item_text(e["item"])) < SHORT_CHARS and (s is None or s < SHORT_KEEP)

    def weak_short(e: funnel.Entry) -> bool:
        s = funnel.score10(e)
        return short(e) and s is not None and s < BORDERLINE_CUT

    full = [e for e in found if not short(e)]
    if len(found) <= GERAL_MAX:
        if len(full) >= STRONG_QUORUM:
            return [e for e in found if not weak_short(e)]
        return list(found)

    if len(full) >= GERAL_MAX:
        keep = {id(e) for e in funnel.pick_balanced(full, GERAL_MAX, term)}
    else:
        pool_short = [e for e in found if short(e) and (len(full) < STRONG_QUORUM or not weak_short(e))]
        rest = funnel._order(pool_short)
        keep = {id(e) for e in full} | {id(e) for e in rest[:GERAL_MAX - len(full)]}
    return [e for e in found if id(e) in keep]


def title_floor(entries: list[funnel.Entry], term: str, low: float) -> None:
    """1.5.006: o parágrafo que tem por título o próprio termo («Depuração. A segunda dessoma…») sobe ao corte; a nota
    da IA fica em `relevanceRaw`. O autor diz que o parágrafo trata do termo, mesmo quando o aplica a outro assunto
    (memorial seção 7.33). 1.5.007: também o título flexionado e a lista «Sinonímia:»/«Antonímia:» de um verbete com o
    termo (seção 7.35). Também garante piso para cabeçalhos estruturados (Taxologia, Escala, Critérios…) sobre o termo."""
    from .run_common import listed_in_synonymy, structured_about, titled_by

    for e in entries:
        it, s = e["item"], funnel.score10(e)
        if s is not None and s < low and (titled_by(it, term) or listed_in_synonymy(it, term) or structured_about(it, term)):
            it["relevanceRaw"] = it["relevance"]
            it["relevance"] = round(low / 10, 3)


def canonica(entrada: Entrada, st: dict[str, Any], bank: CitationBank, sense: str = "") -> Canonica:
    """A base canônica de um conceito: os fixos e os melhores avaliados acima do corte (funnel.build_canon),
    numerados [T#] em `bank` na ordem em que os cards os leem. `sense`: o sentido do termo pesquisado (vazio para os
    outros conceitos). Só calcula: as entregas e o resto ficam com quem chama (`run_concept.canon`).

    Devolve {entries, ids, text (a temática geral, numerada), read (quantos ela tem), found, focus, below, public,
    keyed}."""
    term = entrada.term
    entries, pinned = entrada.entries, entrada.fixos
    fate: dict[int, tuple[str, funnel.Entry | None]] = {}
    k, low = size(st), floor(st)
    title_floor(entries, term, low)
    usable = funnel.available_candidates(entries)
    eligible = pinned + [e for e in usable if (funnel.score10(e) if funnel.score10(e) is not None else low) >= low]
    # mesma ideia com outra redação: os pares saem só dos que podem entrar (comparar milhares, dois a dois, pesa)
    eligible = eligible[:len(pinned)] + funnel._head(funnel._order(eligible[len(pinned):]), k)
    sense_in = sense_input(term, sense)
    forms = [e for e in usable if term and funnel.is_formula(e["item"].get("text") or "", term)][:funnel.FORMULA_MAX]
    funnel.tag_aspects(sense_in, eligible[len(pinned):] + forms)
    same = funnel.same_idea(sense_in, term, funnel.idea_pairs(eligible, term))
    caps = {x: max(1, round(LAYER_SHARE[x] * k)) for x in LAYER_SHARE}
    chosen, stats = funnel.build_canon(entries, k, cut(st), pinned, term, fate, same, caps)
    n_fixed = min(stats["pinned"], len(chosen))
    formula_ids = {id(e) for e in chosen[n_fixed:n_fixed + stats["formulas"]]}
    chosen = chosen[:n_fixed] + clusters.consolidate_entries(chosen[n_fixed:], st=st, fate=fate)
    funnel.join_technique_steps(chosen[n_fixed:], entries, term, low)
    ids: list[str] = []
    entries_text(chosen, bank, ids_out=ids)  # numera a canônica inteira, na ordem dela
    cid = {id(e): c for e, c in zip(chosen, ids)}
    fixed = {id(e) for e in chosen[:n_fixed]}
    found = [e for e in chosen if id(e) not in fixed]
    general = geral(found, term)
    shown_entries = chosen[:n_fixed] + general
    text = entries_text(shown_entries, bank)  # os mesmos números: o banco reconhece cada trecho
    text_ids = [cid[id(e)] for e in shown_entries if id(e) in cid]
    # a Neologia e os Termos Associados: ([T#], texto) de cada trecho da canônica (1.4.197: só dela, ADR 0001)
    keyed = [(c, clusters.item_text(e["item"])) for e, c in zip(chosen, ids)]
    formulas = {id(e) for e in chosen if id(e) in formula_ids}
    stats = {**stats, "canon": len(chosen), "formulas": len(formulas)}

    def focus(key: str) -> list[str] | None:
        """Os trechos da temática geral que mais servem à seção `key` (pelo aspecto)."""
        if not general:
            return None
        n = min(CANON_FOCUS, max(CANON_FOCUS_MIN, math.ceil(CANON_FOCUS_SHARE * len(general))))
        return [cid[id(e)] for e in funnel.pick_for_section(general, key, n)]

    public = public_base(term, chosen, ids, entries, fate, fixed, formulas, stats, k, True, cut(st),
                         **({"geral": len(general)} if len(general) < len(found) else {}))
    below = [e for e in entries if fate.get(id(e), ("fora", None))[0] in ("abaixo", "fora")]
    out: Canonica = {"entries": chosen, "ids": ids, "text_ids": text_ids, "text": text, "read": n_fixed + len(general),
                     "found": len(found), "focus": focus, "below": below, "public": public, "keyed": keyed}
    return out



def public_base(term: str, chosen: list[funnel.Entry], ids: list[str], entries: list[funnel.Entry],
                fate: dict[int, tuple[str, funnel.Entry | None]], fixed: set[int], formulas: set[int],
                stats: dict[str, int], max_n: int, numbered: bool, cut: int | None = None,
                **extra: Any) -> dict[str, Any]:
    """A base como a aba Canônica a mostra: os trechos dela (com o número [T#]) e todos os avaliados, com o destino
    de cada um. `cut` None: a base não tem corte de nota (a da relação). `extra`: campos a mais (kind…)."""
    cid = {id(e): c for e, c in zip(chosen, ids)}

    def public(e: funnel.Entry, chars: int) -> dict[str, Any]:
        it = e["item"]
        meta = {m.get("label"): m.get("value") for m in it.get("meta") or []}
        raw = str(it.get("text") or "")
        crows = it.get("contextRows")
        return {"source": e["source"], "indexId": e.get("indexId") or "", "row": it.get("row"),
                "title": plain(str(it.get("title") or "")), "page": meta.get("Pág.") or "",
                "number": meta.get("Nº") or "", "text": raw[:chars], "trimmed": len(raw) > chars,
                "level": funnel.level(e), "aspect": funnel.main_aspect(e),
                **({"ratingStatus": it["ratingStatus"]} if it.get("ratingStatus") else {}),
                "via": it.get("via") or ("semantic" if e.get("via") == "semantic" else "lexical"),
                **({"contextRows": [int(x) for x in crows]} if isinstance(crows, list) and len(crows) > 1 else {}),
                **({"leadRow": int(it["leadRow"])} if it.get("leadRow") is not None else {}),
                **({"layer": it["layer"]} if it.get("layer") else {}),
                **({"form": it["form"]} if it.get("form") else {}),
                **({"concept": it["concept"]} if it.get("concept") else {}),
                **({"pair": True} if it.get("pair") else {}),
                **({"deep": True} if it.get("beyondTop") else {}),
                # a nota contínua da Decisions (média dos 5 níveis pela probabilidade), de 0 a 10
                **({"score": round(float(rel) * 10, 1)} if isinstance(rel := it.get("relevance"), (int, float)) else {})}

    items = []
    for e, c in zip(chosen, ids):
        it = e["item"]
        items.append({"id": c, **public(e, CANON_TEXT),
                      **({"pinned": True} if id(e) in fixed else {}),
                      **({"formula": True} if id(e) in formulas else {}),
                      **({"link": it["link"]} if it.get("link") else {})})
    # todos os parágrafos avaliados, com o destino de cada um (aba Canônica, painel lateral): os da base só
    # apontam o trecho; os demais levam o texto encurtado (a pesquisa salva não cresce demais)
    rated = []
    for e in entries:
        status, twin = fate.get(id(e), ("fora", None))
        if status == "base":
            rated.append({"status": status, "ref": cid[id(e)]})
        else:
            # o trecho que ficou no lugar: o número, se está na base; senão (ficou fora do teto), obra e título
            rated.append({"status": status, **public(e, RATED_TEXT),
                          **({} if twin is None else {"twin": cid[id(twin)]} if id(twin) in cid else
                             {"twinOut": {"source": twin["source"],
                                          "title": plain(str(twin["item"].get("title") or ""))}})})
    return {"term": term, "items": items, "rated": rated, "stats": stats, "max": max_n,
            **({"cut": cut} if cut is not None else {}), "numbered": numbered, **extra}


def keyed_of(run: "ResearchRun", term: str) -> list[tuple[str, str]] | None:
    """([T#], texto) da base canônica do conceito, como a Neologia e os Termos Associados a leem; espera a
    canônica dele. None sem canônica (relação, erro)."""
    base = run.handoffs.get(CANONICA, term)
    return None if base is None else base["keyed"]


def entrada_of(run: "ResearchRun", term: str) -> list[funnel.Entry]:
    """Os avaliados da base de entrada do conceito (espera; vazio se não houver)."""
    got = run.handoffs.get(ENTRADA, term)
    return list(got.entries) if got is not None else []

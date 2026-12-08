"""Sentido pelo corpus: os parágrafos das próprias obras que definem o termo, escolhidos pela Decisions API.

Substitui o glossário como sentido de referência (ou o confere, quando ele entra): a IA não escreve a
definição, só julga quais parágrafos a dão. O texto fica literal e citável (obra e página).

1. Candidatos: até `POOL` parágrafos com o termo, os de maior BM25. Desde a 1.4.145 vêm dos Encontrados (a busca
   léxica da pesquisa em cada obra, antes da nota da IA, que depende deste sentido); sem eles (busca só semântica,
   obras que não responderam a tempo) ou sem nota BM25 (a busca booleana do núcleo em várias formas, 1.4.147), uma
   busca léxica própria do termo, como antes. Se forem poucos (termo raro), a busca
   semântica completa até `POOL`.
2. Para cada um, duas perguntas fechadas: «é uma definição canônica do conceito?» (probabilidade; só atribuir um
   traço, como «X é a essência de Y», não basta) e quão explícita é a definição (escala 1–5). Os `TAKE`
   melhores, primeiro os que abrem com «Definição.»/«Definologia.», viram o sentido de referência; o card mostra
   só o primeiro.
3. Com o glossário em uso, uma terceira pergunta por parágrafo, em lote paralelo: «este trecho confirma a
   definição do glossário?». Só há conferência se o próprio corpus definir o termo (`CHECK_MIN` parágrafos):
   então, sem apoio, a definição é recusada (e vai para a lista de revisão). Parágrafos que só tratam do tema
   (a semântica, num termo que as obras não definem) não bastam para recusar.

Tudo é refinamento: se a busca ou a API falharem, devolve vazio e a pesquisa segue como antes.
"""
from __future__ import annotations

import logging
import re
from concurrent.futures import Future
from typing import Any, Callable

from . import mainserver as ms
from .rerank import passage_excerpt
from .textutil import is_inflection, norm, plain

log = logging.getLogger("deepresearch.corpus_sense")

POOL = 200  # parágrafos avaliados (o Decisions responde centenas de perguntas em ~1–2 s)
SEM_FILL_BELOW = 50  # léxica com menos que isto: a semântica completa o lote (ela leva ~20 s)
TAKE = 3  # parágrafos que formam o sentido de referência
MORE_MAX = 24  # parágrafos que definem o termo guardados ao todo (a aba Neologia lista todos)
SENSE_CHARS = 450  # de cada um, no texto-base das perguntas (o total cabe no limite de `sense_input`)
DEF_MIN = 0.6  # probabilidade mínima de «define o conceito»
LEVEL_MIN = 3  # explicitude mínima (índice 0–4 da escala: 3 = «4 · explica o essencial»)
SUPPORT_MIN = 0.7  # probabilidade de «confirma a definição» para o parágrafo contar como apoio
CHECK_MIN = 2  # parágrafos que definem o termo para haver com o que comparar (menos: «não conferida»)

DEF_LEVELS = [
    {"label": "1", "description": "só menciona ou usa o termo"},
    {"label": "2", "description": "dá um traço solto do conceito"},
    {"label": "3", "description": "descreve parte do conceito"},
    {"label": "4", "description": "explica o essencial do conceito"},
    {"label": "5", "description": "é uma definição explícita (o que o conceito é)"},
]


def _def_q(term: str) -> str:
    """Definição canônica, não associação: «X é a essência de Y» atribui um traço a X, não diz o que X é;
    «o vácuo/ausência/contrário de X é…» define a privação ou oposto de X, não o próprio conceito."""
    return (f"Este parágrafo é uma DEFINIÇÃO CANÔNICA e completa de «{term}» — diz o que o próprio conceito É (a sua "
            "natureza, o gênero a que pertence e o que o distingue), como a abertura de um verbete? FALSO se o "
            "parágrafo só atribui ao conceito uma característica, função, valor, efeito ou relação com outro "
            f"conceito, mesmo na forma «{term} é…» ou «{term} significa…» (ex., com outro termo: «a Cosmoética é a "
            "essência da Higiene Consciencial»; «a Cosmoética é a unidade de medida do autodiscernimento»; «a "
            "Cosmoética significa o mesmo código moral para todas as consciências»); FALSO ainda se define ou descreve "
            f"o VÁCUO, a AUSÊNCIA, a FALTA, a CARÊNCIA, a NEGAÇÃO, o ABUSO ou o OPOSTO de «{term}» (ex.: «o vácuo de "
            f"{term} é a ausência de…»), pois isso caracteriza a privação ou o contrário do conceito, e não o que "
            f"«{term}» é; FALSO também se define outro conceito, uma locução composta mais restrita («{term} de …») ou "
            "só usa o termo.")


_DEF_HEAD = re.compile(r"^\s*(defini[cç][aã]o|definologia)\s*[.:]", re.I)


def _def_head(text: str, title: str = "", term: str = "") -> bool:
    """Abre com «Definição.» ou «Definologia.»: a forma canônica das obras (só vale como prioridade se o título do
    verbete, quando informado, for o próprio termo ou flexão dele, e não um verbete composto/derivado)."""
    if not _DEF_HEAD.match(plain(text)):
        return False
    t_title, t_term = plain(title).strip(), plain(term).strip()
    if t_title and t_term and norm(t_title) != norm(t_term) and not is_inflection(t_term, t_title):
        return False
    return True


def _support_q(term: str) -> str:
    return (f"Este trecho CONFIRMA a definição de «{term}» dada acima (diz a mesma coisa, ou algo compatível e "
            "específico sobre o que o conceito é)? FALSO se o trecho contradiz a definição, usa o termo em outro "
            "sentido ou não diz nada sobre o que o conceito é.")


def _item(raw: dict[str, Any], label_by_index: dict[str, str], via: str) -> dict[str, Any] | None:
    md = raw.get("metadata") if isinstance(raw.get("metadata"), dict) else {}
    text = str(raw.get("text") or md.get("text") or "").strip()
    if len(plain(text)) < 40:
        return None
    idx = str(raw.get("sourceId") or raw.get("index_id") or "").lower()
    return {"indexId": idx, "source": label_by_index.get(idx) or raw.get("sourceLabel") or idx.upper(),
            "title": str(raw.get("title") or md.get("title") or ""),
            "page": str(raw.get("page") or md.get("page") or md.get("pagina") or ""),
            "row": raw.get("row"), "text": text, "via": via,
            **({"date": str(md["date"])} if md.get("date") else {}),
            **({"number": str(md.get("numverb") or md.get("number"))} if md.get("numverb") or md.get("number") else {})}


def candidates(term: str, source_ids: list[str], label_by_index: dict[str, str],
               semantic: Callable[[], dict[str, Any] | None] | None = None,
               found: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Até `POOL` parágrafos do termo, sem repetidos: a léxica primeiro; a semântica só completa o termo raro.
    `found`: os parágrafos da base de entrada (a busca léxica da pesquisa, ainda sem nota), com `sourceId`.
    1.4.197 (ADR 0001): sem busca própria no corpus; sem `found`, só a semântica da pesquisa, se houver."""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(raw: dict[str, Any], via: str) -> None:
        it = _item(raw, label_by_index, via)
        key = norm(plain(it["text"]))[:300] if it else ""
        if it and key not in seen and len(out) < POOL:
            seen.add(key)
            out.append(it)

    # a ordem das obras, não a de chegada das buscas (paralelas): empates de nota e o revezamento das obras dão sempre
    # os mesmos candidatos, ao termo sozinho e ao mesmo termo como conceito de vários
    order = {s: i for i, s in enumerate(source_ids)}
    found = sorted(found or [], key=lambda r: order.get(str(r.get("sourceId") or ""), len(order)))
    if found and not any(float(r.get("score") or 0) > 0 for r in found):
        # a busca booleana (o núcleo em várias formas, «a | b | c») devolve nota 0 e a ordem do livro: as obras se
        # alternam, para os primeiros não serem só o começo das primeiras obras (antes, uma busca própria)
        by: dict[str, list[dict[str, Any]]] = {}
        for raw in found:
            by.setdefault(str(raw.get("sourceId") or ""), []).append(raw)
        lists = list(by.values())
        found = [x for k in range(max(map(len, lists), default=0)) for x in (lst[k] for lst in lists if k < len(lst))]
    for raw in sorted(found or [], key=lambda r: -float(r.get("score") or 0)):  # os de maior BM25, de todas as obras
        add(raw, "lexical")
    if len(out) < SEM_FILL_BELOW and semantic is not None:
        try:
            sem = semantic() or {}
            for m in sorted((m for g in sem.get("groups") or [] for m in (g.get("matches") or g.get("results") or [])),
                            key=lambda m: -float(m.get("score") or 0)):
                add(m, "semantic")
        except Exception:  # noqa: BLE001
            log.warning("Sentido pelo corpus: busca semântica indisponível para %r", term, exc_info=True)
    return out


@ms.decision_stage("sentido")
def _decide(input_text: str, questions: list[dict[str, Any]]) -> dict[str, dict[str, Any]] | None:
    try:
        return {a.get("name"): a for a in ms.decide(input_text, questions, timeout=ms.DECISIONS_FAST)
                if isinstance(a, dict)}
    except Exception:  # noqa: BLE001
        log.warning("Sentido pelo corpus: Decisions API indisponível", exc_info=True)
        return None


def _prob(a: dict[str, Any] | None) -> float | None:
    p = (a or {}).get("probability")
    return float(p) if isinstance(p, (int, float)) else None


def build(term: str, items: list[dict[str, Any]], glossary_text: str = "") -> dict[str, Any]:
    """{"items": os que definem (melhores primeiro), "evaluated", "definers", "glossaryCheck"?}. Vazio sem API."""
    if not items:
        return {"items": [], "evaluated": 0, "definers": 0,
                **({"glossaryCheck": {"status": "unchecked", "checked": 0, "support": 0}} if glossary_text else {})}
    head = f"Pesquisa terminológica no corpus da Conscienciologia, com todos os seus autores. Termo pesquisado: «{term}»."
    rate_qs: list[dict[str, Any]] = []
    for i, it in enumerate(items):
        ex = passage_excerpt(it["text"])
        rate_qs.append({"type": "predicate", "name": f"d{i}", "instructions": f"{_def_q(term)}\nParágrafo: «{ex}»"})
        rate_qs.append({"type": "score", "name": f"e{i}", "levels": DEF_LEVELS,
                        "instructions": f"Quão explícita é a definição ou caracterização positiva de «{term}» neste parágrafo? Se o trecho define apenas o VÁCUO, a AUSÊNCIA, a FALTA, a CARÊNCIA, a NEGAÇÃO ou o OPOSTO de «{term}» (ex.: «o vácuo de {term} é…»), ou apenas outro conceito, atribua nível 1.\nParágrafo: «{ex}»"})
    sup_qs = [{"type": "predicate", "name": f"g{i}", "instructions": f"{_support_q(term)}\nTrecho: «{passage_excerpt(it['text'])}»"}
              for i, it in enumerate(items)] if glossary_text else []
    # as duas rodadas em paralelo: a da conferência leva a definição do glossário no texto comum
    with ms.ContextPool(max_workers=2, thread_name_prefix="sense") as ex:
        f_rate: Future = ex.submit(_decide, head, rate_qs)
        f_sup: Future | None = (ex.submit(_decide, f"{head}\nDefinição do glossário a conferir: «{plain(glossary_text)[:1500]}»",
                                          sup_qs) if sup_qs else None)
        rated, sup = f_rate.result(), (f_sup.result() if f_sup else None)
    out: dict[str, Any] = {"items": [], "evaluated": len(items), "definers": 0}
    if rated is not None:
        scored = []
        traits = []  # explicam o essencial (escala), mas a pergunta da definição canônica os recusa: pensatas, traços
        for i, it in enumerate(items):
            p, lv = _prob(rated.get(f"d{i}")), (rated.get(f"e{i}") or {}).get("score")
            lv = int(lv) if isinstance(lv, (int, float)) else None
            if lv is None or lv < LEVEL_MIN:
                continue
            if p is not None and p >= DEF_MIN:
                # a abertura «Definição.»/«Definologia.» vem primeiro (a IA já disse que o parágrafo define o termo)
                scored.append((_def_head(it["text"], it.get("title") or "", term), lv, p, -i, {**it, "defines": round(p, 3), "level": lv + 1}))
            else:
                traits.append((False, lv, p or 0.0, -i, {**it, "defines": round(p or 0.0, 3), "level": lv + 1, "trait": True}))
        scored.sort(key=lambda x: x[:4], reverse=True)
        traits.sort(key=lambda x: x[:4], reverse=True)
        out["definers"] = len(scored)
        # só as definições canônicas viram o sentido de referência (o texto-base das notas de toda a pesquisa)
        out["items"] = [x[4] for x in scored[:TAKE]]
        # as listas da aba Neologia (Definologia, Cronologia das Definições): as demais canônicas e, depois, as
        # definições por traço (1.4.146), marcadas
        rest = [x[4] for x in scored[TAKE:]] + [x[4] for x in traits]
        if rest:
            out["more"] = rest[:MORE_MAX]
        if traits:
            out["traits"] = len(traits)
    else:
        out["error"] = "Decisions API indisponível"
    if glossary_text:
        if sup is None:
            out["glossaryCheck"] = {"status": "unchecked", "checked": 0, "support": 0}
        else:
            n = sum(1 for p in (_prob(sup.get(f"g{i}")) for i in range(len(items))) if p is not None and p >= SUPPORT_MIN)
            if n >= CHECK_MIN:
                status = "confirmed"
            elif rated is None or out["definers"] < CHECK_MIN:
                status = "unchecked"  # o corpus não define o termo: não há com o que comparar
            else:
                status = "rejected"
            out["glossaryCheck"] = {"status": status, "checked": len(items), "support": n}
    return out


def sense_text(cs: dict[str, Any] | None, *, has_glossary: bool = False) -> str:
    """Os parágrafos escolhidos no formato do texto-base das perguntas: «[Obra, p. N] texto».
    1.5.014: quando nenhum parágrafo define o termo isolado (`items` vazio), usa até 2 parágrafos de `more` (definições
    por traço ou de aplicações/locuções, aprovadas em explicitude >= 4) para que os leitores de base não fiquem sem sentido."""
    items = (cs or {}).get("items") or []
    fallback = False
    if not items and (cs or {}).get("more"):
        items = [it for it in (cs or {})["more"] if it.get("trait")][:2]
        fallback = bool(items)
    parts = []
    for it in items:
        where = it["source"] + (f", p. {it['page']}" if it.get("page") else "")
        t = plain(it["text"])
        parts.append(f"[{where}] " + (t if len(t) <= SENSE_CHARS else t[:SENSE_CHARS].rsplit(" ", 1)[0] + " […]"))
    if not parts:
        return ""
    if fallback:
        prefix = ("(Traços ou aplicações complementares do termo no corpus)\n" if has_glossary
                  else "(Traços ou aplicações do termo no corpus — sem definição do termo isolado)\n")
    else:
        prefix = ""
    return prefix + "\n".join(parts)

"""O planejador dos blocos (ADR 0004, fase 6): dos arranjos ativos aos cards, dos cards aos blocos e lotes.

- Os cards da Compreensão: os escolhidos nos Ajustes (`cardsBlocos`, com o Dossiê sempre) ou, vazio, todos.
- Os blocos do plano dizem o que a 2ª etapa da ficha classifica (o catálogo dela fica só com eles) e o que os lotes
  redigem. O núcleo (Definologia, Caracterologia, Relações) roda antes: a definição nuclear vai como lente aos outros.
- Pertinência (ADR 0004, seção 8c): antes de redigir, uma pergunta `predicate` na Decisions por bloco com base — o
  sentido e os primeiros trechos da base —; o reprovado não é redigido e fica com o motivo (pode ser gerado depois,
  sob demanda). A Definologia nunca é pulada.
"""
from __future__ import annotations

import logging
from typing import Any

from . import mainserver as ms
from .receitas import POR_ARRANJO, POR_CARD
from .catalogo import POR_ID
from .rerank import passage_excerpt

log = logging.getLogger("deepresearch.planejador")

NUCLEO = "nucleo"
PERT_MIN = 0.25  # probabilidade mínima de pertinência para redigir o bloco
PERT_TRECHOS = 3  # trechos da base que a pergunta mostra
PERT_TRUST_STRONG = 3  # nº mínimo de trechos fortes (rel ≥ 3.0) já classificados na Etapa 2 para dispensar reconsulta
PERT_CHARS = 500
NUNCA_PULA = frozenset({"definologia"})


NENHUM = "nenhum"  # 1.6.014: `cardsBlocos` = ["nenhum"] desliga os blocos (sem ficha, sem lotes, sem sínteses)


def nenhum(st: dict[str, Any]) -> bool:
    """Os blocos desligados nos Ajustes (Blocos › Nenhum)."""
    return st.get("cardsBlocos") == [NENHUM]


def cards_do_plano(st: dict[str, Any]) -> list[str]:
    """Os cards da Compreensão nesta pesquisa: os escolhidos em `cardsBlocos` (com a Síntese sempre, porque a definição
    nuclear é a lente dos outros) ou, vazio, o arranjo inteiro. Com «nenhum», nada; na relação «A e B», a Síntese de
    cada conceito mesmo assim (a Relação e as Tabelas leem o núcleo dela)."""
    explicit = st.get("cardsBlocos")
    if nenhum(st):
        return ["sintese"] if st.get("multiMode") == "relation" else []
    if isinstance(explicit, list) and explicit:
        return list(dict.fromkeys(["sintese", *(c for c in explicit if c in POR_CARD)]))
    return list(POR_ARRANJO["compreensao_blocos"].cards)


def plano(st: dict[str, Any]) -> dict[str, Any]:
    """{"cards": [...], "blocos": [...]} na ordem dos cards (sem repetir)."""
    cs = cards_do_plano(st)
    blocos = list(dict.fromkeys(b for c in cs for b in POR_CARD[c].blocos if b in POR_ID))  # língua e apoio: sem plano
    return {"cards": cs, "blocos": blocos}


def lotes(ids: list[str]) -> list[tuple[str, tuple[str, ...]]]:
    """Os lotes do catálogo restritos a `ids` (o núcleo primeiro); um bloco fora dos lotes (os que vêm dos cards de
    hoje, gerados sob demanda) vai sozinho."""
    from .bloco import LOTES

    want = list(dict.fromkeys(ids))
    out: list[tuple[str, tuple[str, ...]]] = []
    seen: set[str] = set()
    for nome, bs in LOTES:
        got = tuple(b for b in bs if b in want)
        if got:
            out.append((nome, got))
            seen.update(got)
    out += [(f"avulso:{b}", (b,)) for b in want if b not in seen]
    return out


PERT_INPUT = """Você julga se um ASPECTO (um bloco de uma pesquisa) cabe ao CONCEITO «{termo}» da Conscienciologia,
pelo que os trechos do corpus dizem. Seja estrito: o aspecto cabe se os trechos dizem algo PRÓPRIO dele sobre o
conceito, não só se o tocam de passagem.

SENTIDO DE REFERÊNCIA:
{sentido}"""


@ms.decision_stage("blocos.pertinencia")
def pertinencia(term: str, sense: str, bases: dict[str, list[str]], texts: dict[str, str],
                *, rows: list[dict[str, Any]] | None = None) -> dict[str, float]:
    """{bloco: probabilidade} para os blocos com base (os de NUNCA_PULA ficam de fora: valem sempre).
    Blocos que já acumulam ≥ `PERT_TRUST_STRONG` trechos fortes (rel ≥ 3.0 na Etapa 2 ou relac ≥ 3.0 na Etapa 1)
    recebem pertinência 1.0 direta sem nova rodada da Decisions (E4). Sem a Decisions, devolve {} (nada é pulado)."""
    ids = [b for b, base in bases.items() if base and b not in NUNCA_PULA and b in POR_ID]
    if not ids:
        return {}
    out: dict[str, float] = {}
    to_ask: list[str] = []
    if rows is not None:
        for b in ids:
            base_set = set(bases[b])
            strong = sum(
                1 for r in rows
                if r.get("T") in base_set and (
                    (b in (r.get("blocos") or []) and (r.get("rel") or 0) >= 3.0)
                    or ((r.get("relac") or {}).get(b) or 0) >= 3.0
                )
            )
            if strong >= PERT_TRUST_STRONG:
                out[b] = 1.0
            else:
                to_ask.append(b)
    else:
        to_ask = ids
    if not to_ask:
        return out
    qs = []
    for i, b in enumerate(to_ask):
        bl = POR_ID[b]
        ex = "\n".join(f"- «{passage_excerpt(texts.get(t, ''), term)[:PERT_CHARS]}»" for t in bases[b][:PERT_TRECHOS])
        qs.append({"type": "predicate", "name": f"p{i}",
                   "instructions": (f"Aspecto «{bl.nome}»: {bl.responde} Fronteira: {bl.fronteira}\n"
                                    f"A base do aspecto tem {len(bases[b])} trechos; os primeiros:\n{ex}\n"
                                    "Estes trechos dizem algo próprio deste aspecto sobre o conceito?")})
    system = PERT_INPUT.replace("{termo}", term).replace("{sentido}", (sense or "(não informado)").strip()[:2500])
    try:
        ans = {a.get("name"): a for a in ms.decide(system, qs) if isinstance(a, dict)}
    except Exception:  # noqa: BLE001 — sem a pergunta, nada é pulado
        log.warning("Pertinência dos blocos de %s indisponível", term, exc_info=True)
        return out
    for i, b in enumerate(to_ask):
        p = (ans.get(f"p{i}") or {}).get("probability")
        if isinstance(p, (int, float)):
            out[b] = round(float(p), 3)
    return out

"""Conferência dos blocos e portão da revisão (ADR 0004, seção 8b; fase 7).

Roda no fim da pesquisa (e depois de cada produção sob demanda), sobre os blocos de conteúdo de cada conceito:

1. **Sustentação** — cada citação de cada item vai à Decisions como `predicate` (a pergunta da conferência de apoio das
   citações, `citations.SUPPORT_Q`): a citação que não sustenta o item sai; o item que fica sem citação sai.
2. **Fronteira** — cada item, uma `choice` entre os blocos do catálogo: o item cuja distribuição diz, com folga, que ele
   é de outro bloco fica marcado (`fronteira`), para a tela e a revisão (não é movido).
3. **Repetição** — os vetores dos itens (ms.embed) acham os pares próximos; só esses vão a um `predicate` («dizem a
   mesma coisa?»); o repetido sai do bloco que vem depois na ordem do catálogo (no mesmo bloco, o segundo). Substitui a
   remoção de repetidos por título dos cards de hoje.
4. **Portão da revisão** — um `score` por bloco (os itens respondem à pergunta do bloco, dentro da fronteira, fiéis?):
   o bloco de lote reprovado é refeito uma vez, com o motivo; o que veio dos cards de hoje só fica marcado.

Tudo numa só rodada de perguntas por etapa, com o custo em `result.conferencia[conceito]`.
"""
from __future__ import annotations

import logging
import time
from typing import Any

import numpy as np

from . import mainserver as ms
from .catalogo import BLOCOS, POR_ID
from .citations import SUPPORT_INPUT, SUPPORT_Q, WEAK_MAX, verify
from .rerank import _excerpt

log = logging.getLogger("deepresearch.conferencia")

FRONTEIRA_OUTRO = 0.6  # probabilidade do outro bloco para marcar o item
FRONTEIRA_PROPRIO = 0.2  # e a do próprio bloco abaixo disto
REPETIDO_COS = 0.86  # pares com cosseno acima disto vão à pergunta
REPETIDO_P = 0.6
PORTAO_MIN = 2.0  # nota (0–4) abaixo da qual o bloco é reprovado
ORDEM = {b.id: i for i, b in enumerate(BLOCOS)}

PORTAO_LEVELS = [
    {"label": "0", "description": "os itens não respondem à pergunta do bloco ou não são deste aspecto"},
    {"label": "1", "description": "a maior parte dos itens é de outro aspecto, vaga ou repetida"},
    {"label": "2", "description": "metade dos itens responde à pergunta, dentro da fronteira"},
    {"label": "3", "description": "quase todos os itens respondem à pergunta, dentro da fronteira, sem repetir"},
    {"label": "4", "description": "todos os itens respondem à pergunta, próprios do aspecto, claros e sem repetir"},
]
CONF_INPUT = ("Conferência dos blocos de uma pesquisa sobre o CONCEITO «{termo}» da Conscienciologia. Cada bloco é uma "
              "seção com fronteira própria. Catálogo (id: pergunta; fronteira):\n{catalogo}")


def _conteudo(store: dict[str, Any], ids: list[str] | None) -> list[str]:
    return [b for b in store if b in POR_ID and (ids is None or b in ids) and (store[b].get("itens"))]


def _ask(inp: str, qs: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    if not qs:
        return {}
    try:
        return {a.get("name"): a for a in ms.decide(inp, qs) if isinstance(a, dict)}
    except Exception:  # noqa: BLE001 — sem a Decisions, a etapa não muda nada
        log.warning("Conferência dos blocos: Decisions indisponível", exc_info=True)
        return {}


def sustentacao(store: dict[str, Any], ids: list[str], texts: dict[str, str]) -> dict[str, int]:
    qs, keys = [], []
    for b in ids:
        for k, it in enumerate(store[b]["itens"]):
            for t in it.get("citacoes") or []:
                if t in texts:
                    keys.append((b, k, t))
                    qs.append({"type": "predicate", "name": f"s{len(qs)}",
                               "instructions": f"{SUPPORT_Q}\nAfirmação: «{it['titulo']}: {it['texto']}»\n"
                                               f"Trecho: «{_excerpt(texts[t], it['texto'])}»"})
    ans = _ask(SUPPORT_INPUT, qs)
    fracas: set[tuple[str, int, str]] = set()
    for i, key in enumerate(keys):
        p = (ans.get(f"s{i}") or {}).get("probability")
        if isinstance(p, (int, float)) and p < WEAK_MAX:
            fracas.add(key)
    removidas = itens = 0
    for b in ids:
        keep = []
        for k, it in enumerate(store[b]["itens"]):
            drop = [t for t in it.get("citacoes") or [] if (b, k, t) in fracas]
            if drop:
                removidas += len(drop)
                it["citacoes"] = [t for t in it["citacoes"] if t not in drop]
                it["texto"] = verify(it["texto"], set(it["citacoes"]))[0]
            if it.get("citacoes"):
                keep.append(it)
            else:
                itens += 1
        store[b]["itens"] = keep
    return {"perguntas": len(qs), "citacoesRemovidas": removidas, "itensSemApoio": itens}


def fronteira(term: str, store: dict[str, Any], ids: list[str], inp: str) -> int:
    qs, keys = [], []
    for b in ids:
        for it in store[b]["itens"]:
            keys.append((b, it))
            qs.append({"type": "choice", "name": f"f{len(qs)}",
                       "instructions": f"A que bloco pertence este item sobre «{term}»? «{it['titulo']}: {it['texto']}»",
                       "choices": [{"value": x.id} for x in BLOCOS]})
    ans = _ask(inp, qs)
    marcados = 0
    for i, (b, it) in enumerate(keys):
        dist = {str(p["value"]): float(p["probability"]) for p in (ans.get(f"f{i}") or {}).get("probabilities") or []
                if isinstance(p.get("probability"), (int, float))}
        if not dist:
            continue
        top = max(dist, key=dist.get)
        if top != b and dist[top] >= FRONTEIRA_OUTRO and dist.get(b, 0) < FRONTEIRA_PROPRIO:
            it["fronteira"] = top
            marcados += 1
        else:
            it.pop("fronteira", None)
    return marcados


def _vecs(texts: list[str]) -> np.ndarray | None:
    try:
        vs = ms.embed(texts)
    except Exception:  # noqa: BLE001
        log.warning("Conferência dos blocos: vetores indisponíveis", exc_info=True)
        return None
    if len(vs) != len(texts):
        return None
    m = np.vstack([np.asarray(v, dtype=np.float32) for v in vs])
    n = np.linalg.norm(m, axis=1, keepdims=True)
    return m / np.where(n == 0, 1, n)


def repeticao(store: dict[str, Any], ids: list[str], inp: str) -> dict[str, int]:
    flat = [(b, it) for b in sorted(ids, key=lambda x: ORDEM.get(x, 99)) for it in store[b]["itens"]]
    if len(flat) < 2:
        return {"pares": 0, "removidos": 0}
    m = _vecs([f"{it['titulo']}: {it['texto']}" for _, it in flat])
    if m is None:
        return {"pares": 0, "removidos": 0}
    sims = m @ m.T
    pairs = [(i, j) for i in range(len(flat)) for j in range(i + 1, len(flat)) if sims[i, j] >= REPETIDO_COS]
    qs = [{"type": "predicate", "name": f"r{k}",
           "instructions": "As duas afirmações dizem a mesma coisa sobre o conceito (a mesma ideia, ainda que com "
                           f"outras palavras)?\nA: «{flat[i][1]['texto']}»\nB: «{flat[j][1]['texto']}»"}
          for k, (i, j) in enumerate(pairs)]
    ans = _ask(inp, qs)
    sai: set[int] = set()
    for k, (i, j) in enumerate(pairs):
        p = (ans.get(f"r{k}") or {}).get("probability")
        if isinstance(p, (int, float)) and p >= REPETIDO_P and i not in sai:
            sai.add(j)  # fica o primeiro na ordem do catálogo (no mesmo bloco, o que veio antes)
    for j in sai:
        b, it = flat[j]
        store[b]["itens"] = [x for x in store[b]["itens"] if x is not it]
        store[b].setdefault("meta", {})["repetidosRemovidos"] = store[b]["meta"].get("repetidosRemovidos", 0) + 1
    return {"pares": len(pairs), "removidos": len(sai)}


def portao(term: str, store: dict[str, Any], ids: list[str], inp: str) -> dict[str, float]:
    qs = []
    for i, b in enumerate(ids):
        bl = POR_ID[b]
        its = "\n".join(f"- {it['titulo']}: {it['texto']}" for it in store[b]["itens"])
        qs.append({"type": "score", "name": f"g{i}", "levels": PORTAO_LEVELS,
                   "instructions": f"Bloco {bl.nome} — {bl.responde} Fronteira: {bl.fronteira}\nItens:\n{its}\n"
                                   f"Os itens respondem à pergunta do bloco sobre «{term}», dentro da fronteira, "
                                   "fiéis e sem repetir?"})
    ans = _ask(inp, qs)
    out = {}
    for i, b in enumerate(ids):
        s = (ans.get(f"g{i}") or {}).get("score")
        if isinstance(s, (int, float)):
            out[b] = float(s)
            store[b].setdefault("meta", {})["portao"] = float(s)
    return out


def conferir(term: str, sense: str, store: dict[str, Any], texts: dict[str, str], st: dict[str, Any], *,
             rows: list[dict[str, Any]] | None = None, ids: list[str] | None = None, refazer: bool = True) -> dict[str, Any]:
    """As quatro etapas sobre os blocos de conteúdo de `store` (só `ids`, se dados). `rows`: a ficha (para refazer o
    bloco reprovado com a mesma base). Muda `store` no lugar; devolve o registro."""
    t0 = time.perf_counter()
    alvo = _conteudo(store, ids)
    if not alvo:
        return {}
    cat = "\n".join(f"- {b.id}: {b.responde} {b.fronteira}" for b in BLOCOS)
    inp = CONF_INPUT.replace("{termo}", term).replace("{catalogo}", cat)
    reg: dict[str, Any] = {"blocos": len(alvo)}
    reg["sustentacao"] = sustentacao(store, alvo, texts)
    alvo = _conteudo(store, alvo)
    reg["repeticao"] = repeticao(store, alvo, inp)
    alvo = _conteudo(store, alvo)
    reg["fronteira"] = fronteira(term, store, alvo, inp)
    notas = portao(term, store, alvo, inp)
    reprovados = [b for b, s in notas.items() if s < PORTAO_MIN]
    reg["portao"] = notas
    reg["reprovados"] = reprovados
    refeitos = []
    lote = [b for b in reprovados if "novo" in (store[b].get("origens") or []) and rows]
    if refazer and lote:
        from . import bloco
        from .arranjos import merge_bloco

        nota = ("A versão anterior destes blocos foi reprovada na conferência (itens fora da fronteira, vagos ou "
                "repetidos): refaça só com o que é próprio de cada bloco; vazio é melhor que fraco.")
        lente = str((store.get("definologia") or {}).get("sintese") or "")
        try:
            out = bloco.produce_new(term, sense, rows or [], texts, st, ids=lote, pertinente=False, lente=lente,
                                    nota=nota)
            for b, novo in out["blocos"].items():
                merge_bloco(store, b, novo)
                store[b].setdefault("meta", {})["refeito"] = "portão"
                refeitos.append(b)
            reg["refazerCustoUsd"] = out["stats"].get("custoUsd")
        except Exception:  # noqa: BLE001
            log.warning("Conferência: refazer %s indisponível", lote, exc_info=True)
    for b in reprovados:
        if b not in refeitos:
            store[b].setdefault("meta", {})["reprovado"] = True
    reg["refeitos"] = refeitos
    reg["ms"] = round((time.perf_counter() - t0) * 1000)
    return reg


def textos(run: Any) -> dict[str, str]:
    """[T#] → texto, do banco de citações da pesquisa."""
    bank = getattr(run, "bank", None)
    if bank is None:
        return {}
    out = {}
    for t in bank.ids():
        got = bank.get(t)
        if got:
            out[t] = str(got.get("text") or "")
    return out


def rodar(run: Any) -> None:
    """No fim da pesquisa (com os blocos novos): a conferência de cada conceito em `result.conferencia`."""
    from . import bloco

    if not bloco.on(run.st) or not run.st.get("blocosConferencia", True):  # Ajustes › Redação › Conferência
        return
    todos = run.r.get("blocos") or {}
    texts = textos(run)
    ficha = (run.r.get("ficha") or {}).get("conceitos") or {}
    out = {}
    for term, store in todos.items():
        sense = run.sense_text() if term == run.term else ""
        try:  # no fim da pesquisa: os cards já gravaram os seus blocos
            out[term] = conferir(term, sense, store, texts, run.st, rows=(ficha.get(term) or {}).get("trechos"))
        except Exception:  # noqa: BLE001 — a conferência nunca derruba a pesquisa
            log.warning("Conferência dos blocos de %s indisponível", term, exc_info=True)
    if out:
        run.r["conferencia"] = out

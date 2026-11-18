"""Modo sombra da ficha do trecho (ADR 0004, fase 3): roda ao lado da triagem atual e só registra.

Com o Ajuste `fichaSombra`, cada base canônica que fecha (`bases.build_canonica`) dispara, em segundo plano, a ficha
em duas etapas sobre os candidatos da base de entrada: (1) a Decisions dá relevância e definição a todos
(`ficha.ficha(blocos=False)`); (2) um LLM dá os blocos aos de relevância ≥ `REL_MIN` (`ficha.blocos_llm`). No fim da
pesquisa, `collect` grava `result["sombra"]["ficha"][conceito]`: os trechos (com a nota e o destino de hoje), o resumo
e o custo — à parte do custo da pesquisa. Nada aqui muda a base, os cards ou a tela.
"""
from __future__ import annotations

import logging
import time
from concurrent.futures import Future
from typing import TYPE_CHECKING, Any

from . import bloco, funnel, planejador
from . import ficha as fc
from .catalogo import BLOCOS
from .clusters import item_text

if TYPE_CHECKING:
    from .research import ResearchRun

log = logging.getLogger("deepresearch.sombra")

SOMBRA_MAX = 300  # candidatos lidos pela 1ª etapa (a canônica inteira e os mais bem avaliados do resto)
ETAPA2_MAX = 150  # trechos que vão à 2ª etapa
REL_MIN = 2.0  # relevância mínima (0–4) para ir à 2ª etapa (a base do bloco: bloco.REL_BASE, completada a partir daqui)
SOMBRA_WAIT = 240.0  # espera máxima no fim da pesquisa (s)


def on(st: dict[str, Any]) -> bool:
    """A sombra roda com o seu Ajuste ou com os blocos novos (fase 4b), que leem a base que ela dá a cada bloco."""
    return bool(st.get("fichaSombra") or bloco.on(st))


def _ranks(xs: list[float]) -> list[float]:
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2
        i = j + 1
    return r


def spearman(a: list[float], b: list[float]) -> float | None:
    if len(a) < 3:
        return None
    ra, rb = _ranks(a), _ranks(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    den = (sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb)) ** 0.5
    return round(num / den, 3) if den else None


def candidates(entries: list[funnel.Entry], chosen: list[funnel.Entry], ids: list[str],
               fate: dict[int, tuple[str, Any]], limit: int = SOMBRA_MAX) -> list[dict[str, Any]]:
    """A canônica (com o [T#]) e, depois dela, os mais bem avaliados do resto da base de entrada, sem repetir."""
    tid = {id(e): t for e, t in zip(chosen, ids)}
    seen: set[int] = set()
    out: list[dict[str, Any]] = []
    for e in list(chosen) + funnel._order(list(entries)):
        if id(e) in seen or len(out) >= limit:
            continue
        seen.add(id(e))
        text = item_text(e["item"]).strip()
        if not text:
            continue
        it = e["item"]
        out.append({"n": len(out) + 1, "text": text, "source": e.get("source"), "title": it.get("title"),
                    "_ref": {"indexId": e.get("indexId"), "row": it.get("row"), "T": tid.get(id(e)),
                             "nota": funnel.score10(e), "via": it.get("via"), "pinned": bool(it.get("pinned")),
                             "destino": "canonica" if id(e) in tid else fate.get(id(e), ("fora", None))[0]}})
    return out


def run_shadow(term: str, sense: str, trechos: list[dict[str, Any]], ids: list[str] | None = None) -> dict[str, Any]:
    """As duas etapas e o resumo. Os trechos saem com a referência de hoje (`_ref`) e as respostas da ficha."""
    t0 = time.perf_counter()
    plain = [{k: v for k, v in t.items() if k != "_ref"} for t in trechos]
    s1 = fc.ficha(term, sense, plain, por_req=5, blocos=False)
    rel = {n: f.get("rel") for n, f in s1["fichas"].items()}
    vai = [t for t in plain if (rel.get(t["n"]) or 0) >= REL_MIN]
    vai.sort(key=lambda t: -(rel.get(t["n"]) or 0))
    s2 = fc.blocos_llm(term, sense, vai[:ETAPA2_MAX], ids=ids) if vai else {"blocos": {}, "stats": {"trechos": 0, "custoUsd": 0}}
    rows = []
    for t in trechos:
        f = s1["fichas"].get(t["n"]) or {}
        b = s2["blocos"].get(t["n"]) or {}
        rows.append({**t["_ref"], "n": t["n"], "rel": f.get("rel"), "def": f.get("def"),
                     "blocos": b.get("blocos"), "tipo": b.get("tipo")})
    return {"trechos": rows, "resumo": summarize(rows), "etapa1": s1["stats"], "etapa2": s2["stats"],
            "custoUsd": round(float(s1["stats"].get("custoUsd") or 0) + float(s2["stats"].get("custoUsd") or 0), 5),
            "ms": round((time.perf_counter() - t0) * 1000)}


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    rated = [r for r in rows if r.get("rel") is not None]
    canon = [r for r in rated if r["destino"] == "canonica" and not r.get("pinned")]
    fora = [r for r in rated if r["destino"] != "canonica"]
    com_nota = [r for r in rated if isinstance(r.get("nota"), (int, float))]
    bases = {b.id: 0 for b in BLOCOS}
    for r in rated:
        if r["rel"] >= bloco.REL_BASE:
            for b in r.get("blocos") or []:
                if b in bases:
                    bases[b] += 1
    return {"lidos": len(rated), "canonica": len(canon),
            "canonicaRelMenor2": sum(r["rel"] < 2 for r in canon),
            "foraRel3": sum(r["rel"] >= 3 for r in fora),
            "rel3": sum(r["rel"] >= 3 for r in rated), "definicoes": sum((r.get("def") or 0) > 0.5 for r in rated),
            "spearmanNotaRel": spearman([float(r["nota"]) for r in com_nota], [float(r["rel"]) for r in com_nota]),
            "bases": bases, "blocosVazios": sorted(b for b, n in bases.items() if n == 0)}


def start(run: "ResearchRun", term: str, entries: list[funnel.Entry], chosen: list[funnel.Entry], ids: list[str],
          fate: dict[int, tuple[str, Any]]) -> None:
    """Dispara a sombra do conceito (em segundo plano, no pool da pesquisa), se o Ajuste estiver ligado."""
    if not on(run.st) or run.pool is None:
        return
    try:
        trechos = candidates(entries, chosen, ids, fate)
        sense = run.sense_text() if term == run.term else ""
    except Exception:  # noqa: BLE001 — a sombra nunca derruba a pesquisa
        log.warning("Sombra da ficha: candidatos indisponíveis", exc_info=True)
        return
    texts = {t["_ref"]["T"]: t["text"] for t in trechos if t["_ref"].get("T")}
    st = dict(run.st)
    # fase 6: com os blocos novos, o planejador diz que blocos a 2ª etapa classifica (só a sombra: o catálogo inteiro)
    plano = planejador.plano(st) if bloco.on(st) else None

    def job() -> dict[str, Any]:
        out = run_shadow(term, sense, trechos, plano["blocos"] if plano else None)
        if plano:
            out["plano"] = plano
        if bloco.on(st):  # fase 4b: os blocos novos, com a base que a ficha deu a cada bloco
            try:
                out["blocosNovos"] = bloco.produce_new(term, sense, out["trechos"], texts, st)
            except Exception as exc:  # noqa: BLE001
                log.warning("Blocos novos de %s indisponíveis", term, exc_info=True)
                out["blocosNovos"] = {"erro": str(exc)[:300]}
        return out

    futs: list[tuple[str, Future]] = run.__dict__.setdefault("sombra_futures", [])
    futs.append((term, run.pool.submit(job)))


def collect(run: "ResearchRun") -> None:
    """Espera as sombras (até SOMBRA_WAIT) e grava `result["sombra"]`."""
    futs: list[tuple[str, Future]] = run.__dict__.get("sombra_futures") or []
    if not futs:
        return
    out: dict[str, Any] = {}
    deadline = time.perf_counter() + SOMBRA_WAIT
    for term, fut in futs:
        try:
            out[term] = fut.result(timeout=max(1.0, deadline - time.perf_counter()))
            novos = out[term].pop("blocosNovos", None)
            if isinstance(novos, dict) and "blocos" in novos:
                _merge(run, term, novos)
            elif novos:
                out[term]["blocosNovosErro"] = novos.get("erro")
        except Exception as exc:  # noqa: BLE001
            log.warning("Sombra da ficha de %s indisponível", term, exc_info=True)
            out[term] = {"erro": str(exc)[:300]}
    run.r["sombra"] = {"ficha": out, "versao": fc.VERSAO}


def _merge(run: "ResearchRun", term: str, novos: dict[str, Any]) -> None:
    """Os blocos novos em `result.blocos[conceito]`, ao lado dos que vieram dos cards (os itens ficam com a origem);
    o custo e o tempo em `result.blocosNovos[conceito]`."""
    store = run.r.setdefault("blocos", {}).setdefault(term, {})
    for bid, b in novos["blocos"].items():
        cur = store.get(bid)
        if cur is None:
            store[bid] = b
            continue
        cur["itens"] = [*cur["itens"], *b.get("itens", [])]
        cur["origens"] = list(dict.fromkeys([*cur.get("origens", []), "novo"]))
        cur["baseNova"], cur["fraca"] = b.get("base", []), b.get("fraca", False)
        cur["meta"] = {**cur.get("meta", {}), **b.get("meta", {})}
        if b.get("sintese"):
            cur["sintese"] = b["sintese"]
    run.r.setdefault("blocosNovos", {})[term] = novos["stats"]

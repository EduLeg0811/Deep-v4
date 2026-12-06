"""A produção dos blocos de cada conceito (ADR 0004 e 0005; até a 1.5.052, `sombra.py`).

Cada base canônica que fecha (`bases.build_canonica`) dispara, em segundo plano: a ficha do trecho em duas etapas
sobre os trechos da canônica (1.6.001: só eles podem entrar na base de um bloco; 1: a Decisions pontua os blocos
relacionais `ficha.RELACIONAIS` e a relevância quando ainda não avaliada na Entrada; 2: um LLM diz a que blocos servem
os de relevância ≥ `REL_MIN`) e os lotes (`bloco.produce_new`). No fim da pesquisa, `collect` grava
`result["ficha"]["conceitos"][conceito]` (os trechos, o resumo e o custo) e os blocos em `result.blocos`, com o custo
dos lotes em `result.blocosProducao`.
"""
from __future__ import annotations

import logging
import re
import threading
import time
from concurrent.futures import CancelledError, Future
from typing import TYPE_CHECKING, Any

from . import bloco, funnel, mainserver as ms, planejador, schema
from . import ficha as fc
from .catalogo import BLOCOS
from .clusters import item_text
from .textutil import plain

if TYPE_CHECKING:
    from .research import ResearchRun

log = logging.getLogger("deepresearch.blocos")

ETAPA2_MAX = 150  # piso mínimo de trechos que vão à 2ª etapa
ETAPA2_CAP_MAX = 400  # teto elástico máximo quando a canônica excede ETAPA2_MAX
REL_MIN = 2.0  # relevância mínima (0–4) para ir à 2ª etapa (a base do bloco: bloco.REL_BASE, completada a partir daqui)
BLOCOS_WAIT = 240.0  # espera máxima no fim da pesquisa (s)
NUCLEO_WAIT = 120.0  # espera máxima pelo núcleo (Definologia, Caracterologia, Relações) de um conceito (s)
NUCLEO = ("definologia", "caracterologia", "relacoes")
_LOCK = threading.Lock()
_CITE = re.compile(r"\s*\[T\d+\](?:\s*\[T\d+\])*")
# o tipo da relação (rótulo do item do bloco Relações) → o tipo que o Grafo entende (graph_ai._DOSSIE_TO_GRAPH_REL)
_REL_TIPOS = (("parte de", "parte de"), ("inclui", "inclui"), ("hiperônimo", "hiperônimo"), ("gênero", "hiperônimo"),
              ("hipônimo", "hipônimo"), ("espécie", "hipônimo"), ("pré-requisito", "pré-requisito"),
              ("requisito", "pré-requisito"), ("condição", "condição"), ("instrumento", "veículo/instrumento"),
              ("veículo", "veículo/instrumento"), ("aplicação", "aplicação"), ("derivad", "derivado conceitual"),
              ("causa", "causa"), ("efeito", "efeito"))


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


def candidates(chosen: list[funnel.Entry], ids: list[str], limit: int | None = None) -> list[dict[str, Any]]:
    """Os trechos da canônica (com o [T#]), na ordem dela, sem repetir. Até a 1.6.000 iam também os mais bem
    avaliados do resto da base de entrada: pagos na 1ª etapa, disputavam as vagas da 2ª e nunca entravam numa base."""
    tid = {id(e): t for e, t in zip(chosen, ids)}
    seen: set[int] = set()
    out: list[dict[str, Any]] = []
    for e in chosen:
        if id(e) in seen or (limit is not None and len(out) >= limit):
            continue
        seen.add(id(e))
        text = item_text(e["item"]).strip()
        if not text:
            continue
        it = e["item"]
        out.append({"n": len(out) + 1, "text": text, "source": e.get("source"), "title": it.get("title"),
                    "_ref": {"indexId": e.get("indexId"), "row": it.get("row"), "T": tid.get(id(e)),
                             "nota": funnel.score10(e), "via": it.get("via"), "pinned": bool(it.get("pinned")),
                             "layer": it.get("layer"), "ratingStatus": it.get("ratingStatus"),
                             "hasRaw": "relevanceRaw" in it, "aspect": funnel.main_aspect(e)}})
    return out


def _interleave_by_source(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Intercala candidatos por obra mantendo a ordem interna de nota/relevância em cada obra."""
    by_src: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        src = str(item.get("source") or item.get("_ref", {}).get("indexId") or "")
        by_src.setdefault(src, []).append(item)
    lists = list(by_src.values())
    out: list[dict[str, Any]] = []
    max_len = max((len(lst) for lst in lists), default=0)
    for idx in range(max_len):
        for lst in lists:
            if idx < len(lst):
                out.append(lst[idx])
    return out


def _select_etapa2(vai: list[dict[str, Any]], direct: dict[Any, Any], trechos: list[dict[str, Any]],
                   *, cap: int | None = None) -> list[dict[str, Any]]:
    """Seleciona até `cap` trechos para a Etapa 2 com cota elástica e estratificação por aspecto preliminar e obra."""
    pool = [t for t in vai if t["n"] not in direct]
    effective_cap = cap if cap is not None else min(ETAPA2_CAP_MAX, max(ETAPA2_MAX, len(trechos)))
    if len(pool) <= effective_cap:
        return pool
    ref_by_n = {t["n"]: (t.get("_ref") or {}) for t in trechos}
    by_aspect: dict[str, list[dict[str, Any]]] = {}
    for t in pool:
        asp = str(ref_by_n.get(t["n"], {}).get("aspect") or "_geral")
        by_aspect.setdefault(asp, []).append(t)
    buckets = [_interleave_by_source(items) for items in by_aspect.values()]
    selected: list[dict[str, Any]] = []
    idx = 0
    while len(selected) < effective_cap:
        added = False
        for bucket in buckets:
            if idx < len(bucket):
                selected.append(bucket[idx])
                added = True
                if len(selected) >= effective_cap:
                    break
        if not added:
            break
        idx += 1
    return selected


def run_ficha(term: str, sense: str, trechos: list[dict[str, Any]], ids: list[str] | None = None,
              relacionais: list[str] | None = None, lentes: dict[str, str] | None = None,
              *, cache: str = "use", etapa2_cap: int | None = None) -> dict[str, Any]:
    """As duas etapas e o resumo. Os trechos saem com a referência de hoje (`_ref`) e as respostas da ficha. A 1ª etapa
    avalia relevância na régua própria (`REL_LEVELS`, 0–4) e pontua os blocos `relacionais` pedidos (a base deles;
    1.6.003); a 2ª classifica os demais blocos do plano (`ids`) com seleção estratificada (E1)."""
    t0 = time.perf_counter()
    plain_rows = [{k: v for k, v in t.items() if k != "_ref"} for t in trechos]
    relac = {t["n"]: rs for t in trechos if (rs := fc.relacionais_do_trecho(t["_ref"].get("layer"), relacionais or []))}
    s1 = fc.ficha(term, sense, plain_rows, por_req=16, blocos=False, relac=relac, lentes=lentes,
                  definicao=False, entrada_estavel=True)
    rel = {n: f.get("rel") for n, f in s1["fichas"].items()}
    nota_by_n = {t["n"]: float((t.get("_ref") or {}).get("nota") or 0.0) for t in trechos}
    vai = [t for t in plain_rows if (rel.get(t["n"]) or 0) >= REL_MIN]
    vai.sort(key=lambda t: (-(rel.get(t["n"]) or 0), -nota_by_n.get(t["n"], 0.0)))
    direct = {t["n"]: {"blocos": ["definologia"], "tipo": "definicao"}
              for t in vai if "definologia" in (ids or ()) and (rel[t["n"]] or 0) >= 3
              and funnel.is_formula(t["text"], term)}
    ambiguous = _select_etapa2(vai, direct, trechos, cap=etapa2_cap)
    s2 = (fc.blocos_llm(term, sense, ambiguous, ids=ids, cache=cache) if ambiguous and ids != []
          else {"blocos": {}, "stats": {"trechos": 0, "custoUsd": 0}})
    s2["blocos"].update(direct)
    s2["stats"]["classificadosPorRegra"] = len(direct)
    rows = []
    for t in trechos:
        f = s1["fichas"].get(t["n"]) or {}
        b = s2["blocos"].get(t["n"]) or {}
        rows.append({**t["_ref"], "n": t["n"], "rel": f.get("rel"), "def": f.get("def"),
                     "blocos": b.get("blocos"), "tipo": b.get("tipo"), **({"relac": f["relac"]} if f.get("relac") else {})})
    return {"trechos": rows, "resumo": summarize(rows), "etapa1": s1["stats"], "etapa2": s2["stats"],
            "custoUsd": round(float(s1["stats"].get("custoUsd") or 0) + float(s2["stats"].get("custoUsd") or 0), 5),
            "ms": round((time.perf_counter() - t0) * 1000)}


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    rated = [r for r in rows if r.get("rel") is not None]
    canon = [r for r in rated if not r.get("pinned")]
    com_nota = [r for r in rated if isinstance(r.get("nota"), (int, float))]
    bases = {b.id: 0 for b in BLOCOS}
    for r in rated:
        if r["rel"] >= bloco.REL_BASE:
            for b in r.get("blocos") or []:
                if b in bases:
                    bases[b] += 1
    return {"lidos": len(rated), "canonica": len(canon),
            "canonicaRelMenor2": sum(r["rel"] < 2 for r in canon),
            "rel3": sum(r["rel"] >= 3 for r in rated), "definicoes": sum((r.get("def") or 0) > 0.5 for r in rated),
            "spearmanNotaRel": spearman([float(r["nota"]) for r in com_nota], [float(r["rel"]) for r in com_nota]),
            "bases": bases, "blocosVazios": sorted(b for b, n in bases.items() if n == 0)}


# -- o núcleo de cada conceito, para quem o lê durante a pesquisa (a Relação, as Tabelas e o Grafo; 1.6.002) ---------
def _nucleo_slot(run: Any, term: str) -> dict[str, Any]:
    with _LOCK:
        store = getattr(run, "nucleos", None)
        if not isinstance(store, dict):
            store = run.__dict__.setdefault("nucleos", {})
        return store.setdefault(term, {"evento": threading.Event(), "blocos": None})


def _publica(run: Any, term: str, blocos: dict[str, Any] | None) -> None:
    s = _nucleo_slot(run, term)
    if not s["evento"].is_set():
        s["blocos"] = blocos
        s["evento"].set()


def nucleo(run: Any, term: str, timeout: float = NUCLEO_WAIT) -> dict[str, Any] | None:
    """Os blocos do núcleo do conceito, assim que o lote do núcleo volta (espera até `timeout`); None sem eles.
    Sem a canônica do conceito (erro, relação), não espera os blocos: eles não vêm."""
    s = _nucleo_slot(run, term)
    if not s["evento"].is_set():
        h = getattr(run, "handoffs", None)
        if h is not None:
            from .bases import CANONICA
            try:
                if h.get(CANONICA, term, timeout=timeout) is None:
                    return None
            except TimeoutError:
                return None
        s["evento"].wait(timeout)
    return s["blocos"]


def _sem_citacao(text: str) -> str:
    return _CITE.sub("", str(text or "")).strip()


def nucleo_texto(blocos: dict[str, Any] | None, completo: bool = False) -> str:
    """A definição nuclear (a síntese da Definologia, ou os itens dela); com `completo`, também as características e as
    relações. Sem os [T#] (cada leitor cita a sua própria base)."""
    b = blocos or {}
    d = b.get("definologia") or {}
    out = [_sem_citacao(d.get("sintese") or "")]
    if not out[0]:
        out = [_sem_citacao(i.get("texto")) for i in (d.get("itens") or [])[:3]]
    if completo:
        for bid, nome in (("caracterologia", "Características"), ("relacoes", "Relações")):
            its = [f"- {i.get('titulo')}: {_sem_citacao(i.get('texto'))}" for i in (b.get(bid) or {}).get("itens") or []]
            if its:
                out.append(f"{nome}:\n" + "\n".join(its[:10]))
    return "\n\n".join(x for x in out if x).strip()


def relacoes_md(blocos: dict[str, Any] | None) -> str:
    """Os itens do bloco Relações no formato que o Grafo lê (graph_ai.dossie_relations): só os de tipo conhecido."""
    linhas = []
    for i in ((blocos or {}).get("relacoes") or {}).get("itens") or []:
        rot = f"{i.get('rotulo') or ''} {i.get('titulo') or ''}".lower()
        tipo = next((t for k, t in _REL_TIPOS if k in rot), "")
        termo = re.split(r"\s+[·—–(]|:", str(i.get("titulo") or ""))[0].strip()
        if tipo and termo:
            linhas.append(f"- **{termo}:** **{tipo}** — {_sem_citacao(i.get('texto'))}")
    return "### Relações conceituais\n" + "\n".join(linhas) if linhas else ""


_LADO = (("definologia", "Definição"), ("caracterologia", "Características"), ("relacoes", "Relações"))


def _celula(bid: str, blk: dict[str, Any]) -> str:
    """A célula de um bloco do núcleo: a definição (a síntese da Definologia, ou o 1º item); nos outros, os títulos
    dos itens com as citações deles."""
    its = [it for it in blk.get("itens") or [] if str(it.get("titulo") or it.get("texto") or "").strip()]
    if bid == "definologia":
        return str(blk.get("sintese") or (its[0].get("texto") if its else "") or "").strip()
    return "; ".join(str(it.get("titulo") or "").strip() + "".join(f" [{c}]" for c in (it.get("citacoes") or [])[:2])
                     for it in its[:4] if str(it.get("titulo") or "").strip())


def lado_a_lado(parts: list[str], nucleos: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    """A tabela comparativa montada pelo código (1.6.003): uma linha por bloco do núcleo, uma célula por conceito,
    com as citações dos blocos. None se nenhum conceito tem núcleo."""
    linhas = []
    for bid, nome in _LADO:
        cells = [_celula(bid, (nucleos.get(p) or {}).get(bid) or {}) or "—" for p in parts]
        if any(c != "—" for c in cells):
            linhas.append({"criterio": nome, "celulas": cells})
    return {"titulo": "Os conceitos lado a lado", "linhas": linhas, "origem": "blocos"} if linhas else None


def nucleo_material(blocos: dict[str, Any]) -> str:
    """O núcleo do conceito com as citações [T#] (o material das tabelas de comparação)."""
    out = []
    for bid, nome in _LADO:
        blk = blocos.get(bid) or {}
        lines = ([f"Síntese: {blk['sintese']}"] if blk.get("sintese") else []) + [
            f"- {it.get('titulo') or ''}: {it.get('texto') or ''}" for it in (blk.get("itens") or [])[:10]]
        selected = []
        size = 0
        for line in lines:
            if size + len(line) <= 900:
                selected.append(line)
                size += len(line) + 1
        if selected:
            out.append(f"{nome}:\n" + "\n".join(selected))
    return "\n\n".join(out)


def start(run: "ResearchRun", term: str, chosen: list[funnel.Entry], ids: list[str]) -> None:
    """Dispara a ficha e os blocos do conceito (em segundo plano, no pool da pesquisa)."""
    _nucleo_slot(run, term)  # quem espera o núcleo deste conceito passa a ter onde esperar
    if run.pool is None:
        _publica(run, term, None)
        return
    try:
        trechos = candidates(chosen, ids)
        if term == run.term:
            sense = run.sense_text()
        else:
            concept = schema.conceito(run.r, term)
            sense = plain((concept.get("definologia") or {}).get("text") or "") or (concept.get("glossary") or {}).get("context") or ""
    except Exception:  # os blocos nunca derrubam a pesquisa: o defeito vai ao log como erro e ao resultado
        log.exception("Ficha do trecho de %s: falha ao preparar os candidatos", term)
        run.warnings.add(f"Blocos de «{term}»: falha interna ao preparar a ficha (ver o log do servidor).")
        _publica(run, term, None)
        return
    st = dict(run.st)
    plano = planejador.plano(st)
    if not plano["blocos"]:  # 1.6.014: blocos desligados (Ajustes › Nenhum): sem ficha; quem espera o núcleo segue já
        _publica(run, term, None)
        return
    texts = {t["_ref"]["T"]: t["text"] for t in trechos if t["_ref"].get("T")}
    texts.update({t: item_text(e["item"]).strip() for e, t in zip(chosen, ids) if t and t not in texts})
    # a 2ª etapa da ficha classifica os blocos do plano; os relacionais têm as perguntas deles na 1ª
    ficha_ids = [b for b in plano["blocos"] if b not in bloco.RELACIONAIS]
    relacionais = [b for b in plano["blocos"] if b in bloco.RELACIONAIS]
    is_part = term in (getattr(run, "parts", None) or ())
    lenses = (run.tab("blocos").get("lentes") or {}) if (term == run.term or is_part) and hasattr(run, "tab") else {}

    def publish_core(blocks: dict[str, Any]) -> None:
        _publica(run, term, blocks)
        if not st.get("earlyCore", True) or not st.get("blocosConferencia", True):
            return
        if not hasattr(getattr(run, "job", None), "publish_definition") or (run.r.get("definitionsPreview") or {}).get(term):
            return
        from copy import deepcopy
        from .conferencia import sustentacao

        definition = deepcopy(blocks.get("definologia") or {})
        if definition.get("itens"):
            sustentacao({"definologia": definition}, ["definologia"], texts)
            items = [it for it in definition["itens"]
                     if it.get("sustentacao") == "conferida"
                     and it.get("enquadramento") != "complementar"
                     and not it.get("fronteira")]
            if items and not (run.r.get("definitionsPreview") or {}).get(term):
                run.job.publish_definition(term, items[0]["texto"], "bloco", provisional=True)

    def job() -> dict[str, Any]:
        from .steps import _cache_mode

        try:
            out = run_ficha(term, sense, trechos, ficha_ids, relacionais, lenses, cache=_cache_mode(st))
            out["plano"] = plano
            try:
                out["blocosProducao"] = bloco.produce_new(term, sense, out["trechos"], texts, st,
                                                          lentes=lenses, principal=term == run.term,
                                                          main_term=run.term, on_nucleo=publish_core)
            except ms.SERVICE_ERRORS as exc:
                log.warning("Blocos de %s indisponíveis", term, exc_info=True)
                out["blocosProducao"] = {"erro": str(exc)[:300]}
            except Exception as exc:  # defeito: ao log como erro; `collect` o leva aos avisos
                log.exception("Blocos de %s: falha interna", term)
                out["blocosProducao"] = {"erro": f"falha interna: {str(exc)[:280]}"}
            return out
        finally:
            _publica(run, term, None)  # sem núcleo (falha): quem espera não fica preso

    futs = getattr(run, "blocos_futures", None)
    if not isinstance(futs, list):
        futs = run.__dict__.setdefault("blocos_futures", [])
    futs.append((term, run.pool.submit(job)))


def collect(run: "ResearchRun") -> None:
    """Espera a ficha e os blocos de cada conceito (até BLOCOS_WAIT) e grava `result["ficha"]`."""
    futs: list[tuple[str, Future]] = getattr(run, "blocos_futures", None) or run.__dict__.get("blocos_futures") or []
    if not futs:
        return
    out: dict[str, Any] = {}
    deadline = time.perf_counter() + BLOCOS_WAIT
    for term, fut in futs:
        try:
            out[term] = fut.result(timeout=max(1.0, deadline - time.perf_counter()))
            novos = out[term].pop("blocosProducao", None)
            if isinstance(novos, dict) and "blocos" in novos:
                _merge(run, term, novos)
            elif novos:
                out[term]["blocosErro"] = novos.get("erro")
        except (*ms.SERVICE_ERRORS, CancelledError) as exc:  # o prazo (TimeoutError) e a pesquisa cancelada também
            log.warning("Ficha e blocos de %s indisponíveis", term, exc_info=True)
            out[term] = {"erro": str(exc)[:300] or type(exc).__name__}
        except Exception as exc:  # defeito: ao log como erro; a pesquisa segue sem os blocos deste conceito
            log.exception("Ficha e blocos de %s: falha interna", term)
            out[term] = {"erro": f"falha interna: {str(exc)[:280]}"}
        erro = out[term].get("erro") or out[term].get("blocosErro")
        if erro:
            run.warnings.add(f"Blocos de «{term}» indisponíveis: {erro}")
    run.r["ficha"] = {"conceitos": out, "versao": fc.VERSAO}


def _merge(run: "ResearchRun", term: str, novos: dict[str, Any]) -> None:
    """Os blocos em `result.blocos[conceito]`, ao lado dos que vieram dos cards (os itens ficam com a origem); o custo
    e o tempo em `result.blocosProducao[conceito]`."""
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
    run.r.setdefault("blocosProducao", {})[term] = novos["stats"]

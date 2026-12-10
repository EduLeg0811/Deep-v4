"""Construção do Grafo Relacional para consultas com múltiplos conceitos e núcleo relacional."""
from __future__ import annotations

import logging
import math
import time
from collections import Counter
from typing import Any

from .associations import MIN_DF, inflection_key
from .config import role_model
from .graph_ai import themes_and_descriptions
from .graph_extract import (
    CROSS_MIN_COS,
    RELATION_CROSS_MIN_CO,
    RELATION_CROSS_PER_NODE,
    RELATION_NODES,
    Totals,
    keystr,
    graph_scope,
    rank,
)
from .rerank import TERM_MIN
from .textutil import contains_term, norm, plain, term_regexes

log = logging.getLogger("deepresearch.graph")


def joint_paragraphs(snapshot: dict[str, Any], parts: list[str], scope: list[str]) -> list[dict[str, Any]]:
    """Os trechos da base canônica em que TODOS os conceitos aparecem, nas obras dadas (1.4.198, ADR 0001)."""
    from . import graph as _g

    pats = [term_regexes(p) for p in parts]
    keep = set(scope or [])
    return [p for p in _g.CANON.get() or []
            if (not keep or (p.get("ref") or {}).get("sourceId") in keep)
            and all(contains_term(plain(p["text"]), pt) for pt in pats)]


def lift_terms(parts: list[str], paras: list[dict[str, Any]], part_keys: set[str]) -> list[dict[str, Any]]:
    """Termos-cabeça do tesauro que aparecem nos parágrafos conjuntos acima do esperado (como o Thesaurus faz por
    conceito, aqui sobre o recorte em que os conceitos estão juntos). Pontuação normalizada: o melhor vale 1."""
    from . import graph as _g
    from .thesaurus import service as th_service
    from .thesaurus.expand import active_forms, expand_query
    from .thesaurus.relations import relation_map

    th = th_service.current()
    if not len(th):
        return []
    forms = [f for f, _ in active_forms(expand_query(" e ".join(parts), th))] or list(parts)
    rows = relation_map(forms, [p["text"] for p in paras], th, _g._corpus_total_docs())["related"]
    top = max((r["score"] for r in rows), default=1) or 1
    out = []
    for r in rows[:40]:
        key = inflection_key(norm(r["display"]))
        if key in part_keys:
            continue
        out.append({"key": key, "term": r["display"], "score": round(r["score"] / top, 3), "cooccurrences": r["together"],
                    "corpusTotal": r["docs"], "kinds": ["relação"], "snippet": "", "by": list(parts)})
    return out


def relation_prepare(snapshot: dict[str, Any], parts: list[str], wide: bool, progress) -> dict[str, Any] | None:
    """Fase sem IA do núcleo relacional: parágrafos conjuntos e os termos que mais os caracterizam
    (família/locuções de cada conceito e destaques do autor, pontuados como no anel 1)."""
    from . import graph as _g

    st = snapshot.get("settings") or {}
    everything = [x["indexId"] for x in _g.ms.lexical_sources()]
    scope = graph_scope(st.get("sources") or [], wide) or everything
    progress("Lendo os parágrafos em que os conceitos aparecem juntos…")
    paras = joint_paragraphs(snapshot, parts, scope)
    widened = False  # 1.4.198: sem ampliar para o corpus inteiro (ADR 0001)
    if len(paras) < 2:
        return None
    totals = Totals()
    min_df = 1 if len(paras) < 15 else MIN_DF  # com poucos parágrafos, um destaque do autor já é sinal
    part_keys = {inflection_key(norm(p)) for p in parts}
    merged: dict[str, dict[str, Any]] = {}
    for p in parts:
        for c in rank(p, paras, totals, 70, min_df, concepts=False):  # os do tesauro vêm por lift_terms
            if c["key"] in part_keys:
                continue
            cur = merged.get(c["key"])
            if cur is None:
                merged[c["key"]] = {**c, "by": [p]}
            else:  # aparece no levantamento dos dois conceitos: é termo de ponte
                cur["score"] = round(cur["score"] + c["score"], 3)
                cur["by"].append(p)
                cur["cooccurrences"] = max(cur["cooccurrences"], c["cooccurrences"])
    top_mined = max((c["score"] for c in merged.values()), default=1) or 1
    for c in merged.values():
        c["score"] = round(c["score"] / top_mined, 3)
        if len(c["by"]) >= 2:
            c["score"] = round(c["score"] * 1.4, 3)
    # termos do tesauro que coocorrem nos parágrafos conjuntos acima do esperado (lift): são os de ponte
    try:
        for c in lift_terms(parts, paras, part_keys):
            cur = merged.get(c["key"])
            if cur is None:
                merged[c["key"]] = c
            else:
                cur["score"] = round(cur["score"] + c["score"], 3)
                cur["by"] = list(dict.fromkeys(cur["by"] + parts))
    except Exception:  # noqa: BLE001 — sem o tesauro, valem só os termos minerados
        log.warning("Termos de ponte pelo tesauro indisponíveis", exc_info=True)
    ranked = sorted(merged.values(), key=lambda c: -c["score"])
    return {"paras": paras, "ranked": ranked, "totals": totals, "widened": widened}


def relation_integrate(rel: dict[str, Any], snapshot: dict[str, Any], parts: list[str], nodes: dict[str, dict[str, Any]],
                        links: dict[tuple[str, str], dict[str, Any]], clusters: list[dict[str, Any]], progress) -> dict[str, Any]:
    """Junta ao grafo o polo da relação: termos de ponte ligados às duas raízes, ligações cruzadas entre as
    vizinhanças dos conceitos (pela coocorrência nos parágrafos conjuntos) e temas próprios da relação."""
    from . import graph as _g

    st = snapshot.get("settings") or {}
    res = snapshot.get("result") or {}
    model, effort = role_model(st, "grafo")
    paras, ranked = rel["paras"], rel["ranked"]
    roots = [inflection_key(norm(p)) for p in parts]
    label = " e ".join(parts)
    sense = "\n".join(f"{(x.get('glossary') or {}).get('context') or ''}" for x in res.get("parts") or []).strip()
    progress("Selecionando os termos de ponte entre os conceitos…")
    noise: set[str] = set()
    probs = _g.relevant_terms(label, [{"term": c["term"]} for c in ranked[:45]], sense=sense)
    if probs:
        noise = {t for t, p in probs.items() if p < TERM_MIN}
    pool_ranked = [c for c in ranked if c["term"] not in noise]

    def known(k: str) -> str | None:
        """Nó já existente (pelo id ou por algum apelido)."""
        if k in nodes:
            return k
        for nid, n in nodes.items():
            if any(inflection_key(norm(a)) == k for a in n.get("aliases") or []):
                return nid
        return None

    top = pool_ranked[:RELATION_NODES * 2]
    max_score = max((c["score"] for c in top), default=1) or 1
    new_nodes: list[dict[str, Any]] = []
    for c in top:
        weight = 0.4 + 0.6 * c["score"] / max_score
        existing = known(c["key"])
        if existing:  # já está numa vizinhança individual: passa a ser ponte (ligado às duas raízes)
            nodes[existing]["bridge"] = True
            target = existing
        elif len(new_nodes) < RELATION_NODES:
            node = {"id": c["key"], "label": c["term"], "level": 1, "kind": "relação", "corpusTotal": c["corpusTotal"],
                    "cooccurrences": c["cooccurrences"], "snippet": c["snippet"], "ref": c.get("ref"),
                    "aliases": [], "origins": list(c["by"]), "bridge": True}
            nodes[c["key"]] = node
            new_nodes.append(node)
            target = c["key"]
        else:
            continue
        for r in roots:
            if r != target:
                pair = tuple(sorted((r, target)))
                if pair not in links or links[pair]["weight"] < weight:
                    links[pair] = {"source": r, "target": target, "weight": round(weight, 3), "type": "relação"}

    # ligações cruzadas pela coocorrência nos parágrafos conjuntos (entre todos os nós, de qualquer vizinhança)
    pool = [keystr(p["text"]) for p in paras]
    forms = {k: [k] + [inflection_key(norm(a)) for a in n.get("aliases") or []] for k, n in nodes.items()}
    df: Counter = Counter()
    co: Counter = Counter()
    for ks in pool:
        present = [k for k in nodes if any(f" {f} " in ks for f in forms[k])]
        df.update(present)
        for i in range(len(present)):
            for j in range(i + 1, len(present)):
                co[(present[i], present[j]) if present[i] < present[j] else (present[j], present[i])] += 1
    per_node: Counter = Counter()
    added = 0
    for (a, b), c in co.most_common():
        if c < RELATION_CROSS_MIN_CO or (a, b) in links or a in roots or b in roots:
            continue
        cos = c / math.sqrt(max(df[a], 1) * max(df[b], 1))
        if cos < CROSS_MIN_COS or per_node[a] >= RELATION_CROSS_PER_NODE or per_node[b] >= RELATION_CROSS_PER_NODE:
            continue
        links[(a, b)] = {"source": a, "target": b, "weight": round(min(1.0, 0.25 + cos), 3), "type": "relação"}
        per_node[a] += 1
        per_node[b] += 1
        added += 1
    for k, n in nodes.items():
        n["poolCount"] = max(n.get("poolCount") or 0, df.get(k, 0))

    # temas próprios da relação
    if new_nodes:
        progress("Organizando os termos da relação em temas…")
        theme_clusters, descr = themes_and_descriptions(f"{label} (a relação entre os conceitos)", new_nodes, model, effort,
                                           sense=sense)
        base = len(clusters)
        taken = {norm(c["name"]) for c in clusters}
        for c in theme_clusters:
            name = f"{c['name']} (relação)" if norm(c["name"]) in taken else c["name"]
            clusters.append({**c, "id": base + c["id"], "name": name, "relation": True})
        for n in new_nodes:
            info = descr.get(n["id"])
            n["cluster"] = base + (info["cluster"] if info else 0) if theme_clusters else 0
            n["description"] = info["description"] if info else ""
    return {"relationWide": bool(rel.get("widened")), "relationParagraphs": len(paras), "relationNodes": len(new_nodes), "relationLinks": added}


def build_multi(snapshot: dict[str, Any], parts: list[str], progress, wide: bool) -> dict[str, Any]:
    """«Paradireito e Cosmoética»: monta o grafo de cada conceito (cada um com a sua raiz) e os funde. Os nós
    comuns aos dois ficam uma vez só, ligando as duas vizinhanças, e as raízes ganham uma ligação entre si."""
    from . import graph as _g

    t0 = time.perf_counter()
    res = snapshot.get("result") or {}
    by_part = {p.get("term"): p for p in res.get("parts") or []}

    def one(part: str) -> dict[str, Any]:
        own = by_part.get(part) or {}
        sub = {**snapshot, "term": part,
               "result": {**res, "multi": None, "definologia": own.get("definologia"), "glossary": own.get("glossary"),
                          "sense": own.get("sense")}}
        return _g.build_graph(sub, lambda msg: progress(f"{part}: {msg}"), None, wide)

    with _g.ms.ContextPool(max_workers=len(parts) + 1) as ex:
        rel_future = ex.submit(relation_prepare, snapshot, parts, wide, progress)
        graphs = list(ex.map(one, parts))
        try:
            relation = rel_future.result()
        except Exception:  # noqa: BLE001 — sem o núcleo relacional o grafo ainda vale (só os individuais)
            log.warning("Núcleo relacional de %s indisponível", parts, exc_info=True)
            relation = None

    nodes: dict[str, dict[str, Any]] = {}
    links: dict[tuple[str, str], dict[str, Any]] = {}
    clusters: list[dict[str, Any]] = []
    for gi, g in enumerate(graphs):
        cmap: dict[int, int] = {}
        for c in g.get("clusters") or []:
            idx = next((i for i, x in enumerate(clusters) if norm(x["name"]) == norm(c["name"])), None)
            if idx is None:
                clusters.append({**c, "id": len(clusters)})
                idx = len(clusters) - 1
            cmap[c["id"]] = idx
        for n in g["nodes"]:
            n = {**n, "origins": [parts[gi]]}
            if n.get("cluster", -1) >= 0:
                n["cluster"] = cmap.get(n["cluster"], 0)
            old = nodes.get(n["id"])
            if old is None:
                nodes[n["id"]] = n
            else:  # nó comum: fica o de menor nível (uma raiz continua raiz) e os apelidos se somam
                keep, other = (n, old) if n["level"] < old["level"] else (old, n)
                keep["aliases"] = list(dict.fromkeys((keep.get("aliases") or []) + (other.get("aliases") or [])))
                keep["origins"] = list(dict.fromkeys((keep.get("origins") or []) + (other.get("origins") or [])))
                nodes[n["id"]] = keep
        for lk in g["links"]:
            if lk["source"] in nodes and lk["target"] in nodes:
                pair = tuple(sorted((lk["source"], lk["target"])))
                if pair not in links or links[pair]["weight"] < lk["weight"]:
                    links[pair] = lk
    roots = [n["id"] for n in nodes.values() if n["level"] == 0]
    for i in range(len(roots)):
        for j in range(i + 1, len(roots)):
            links[(roots[i], roots[j]) if roots[i] < roots[j] else (roots[j], roots[i])] = {
                "source": roots[i], "target": roots[j], "weight": 0.8, "type": "cruzada"}
    rel_meta: dict[str, Any] = {}
    if relation:
        rel_meta = relation_integrate(relation, snapshot, parts, nodes, links, clusters, progress)
    for k, n in nodes.items():
        n["degree"] = sum(1 for (a, b) in links if k in (a, b))
    metas = [g.get("meta") or {} for g in graphs]
    return {
        "term": snapshot["term"].strip(),
        "nodes": list(nodes.values()),
        "links": list(links.values()),
        "clusters": clusters,
        "meta": {
            **metas[0],
            "paragraphs": sum(int(m.get("paragraphs") or 0) for m in metas),
            "seconds": round(time.perf_counter() - t0, 1),
            "few": any(m.get("few") for m in metas),
            "warnings": list(dict.fromkeys(w for m in metas for w in m.get("warnings") or [])),
            "roots": parts,
            **rel_meta,
        },
    }

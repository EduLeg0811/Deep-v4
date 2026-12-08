"""Grafo relacional de termos do corpus em torno do termo pesquisado.

Construção (toda a estrutura vem do corpus; o LLM só nomeia temas e descreve):

1. Anel 1 — termos mais associados ao termo-raiz nos parágrafos em que ele aparece
   (mesmo levantamento de associations.py: família morfológica, locuções, destaques do
   autor, pontuados por coocorrência × especificidade), os conceitos do Thesaurus presentes
   nesses parágrafos (as ideias com que o termo é pensado, mesmo sem destaque), os verbetes da
   Enciclopédia que tratam do termo e vizinhos semânticos (títulos de verbetes/ortopensatas
   similares e termos da expansão RAG).
2. Anel 2 — para os principais nós do anel 1, novo levantamento nas mesmas obras,
   gerando os vizinhos de cada um (estrutura de árvore).
3. Arestas cruzadas — coocorrência de pares de termos no mesmo parágrafo, normalizada
   (cosseno); os pares mais fortes viram ligações extras (estrutura de rede).
4. Tipo de cada ligação (espécie, parte, causa, instrumento, contraponto…) — a Decisions API o
   escolhe por um parágrafo em que os dois termos aparecem juntos.
5. LLM — agrupa os nós em temas nomeados (cores do grafo) e descreve cada termo.

Os parágrafos vêm só das obras selecionadas na pesquisa (como a busca léxica). Se renderem
poucos, o grafo avisa e a interface oferece ampliar para o corpus inteiro (`wide`), que é mais
lento. As ocorrências totais, usadas para medir a especificidade, são sempre do corpus inteiro.
"""
from __future__ import annotations

import contextvars

import logging
import math
import re
import threading
import time
from collections import Counter
from typing import Any

from . import mainserver as ms
from .associations import MIN_DF, SENT, WORD, form_corpus_total, inflection_key, mine, sentence_snippet, flawed, score_candidate, sense_block
from .config import DEFAULTS, role_model
from .encyclopedia import ec_index
from .graph_ai import (
    DESCRIBE_CHUNK,
    DESCRIBE_SCHEMA,
    DESCRIBE_SYSTEM,
    EVIDENCE_MAX,
    RELATIONS,
    RELATIONS_OFF,
    SYNONYMS_OFF,
    THEMES_SCHEMA,
    THEMES_SYSTEM,
    DOSSIE_REL_LINE,
    DOSSIE_TO_GRAPH_REL,
    assign_themes,
    describe,
    pair_evidence,
    has,
    name_relations,
    themes_and_descriptions,
    dossie_relations,
)
from .graph_extract import (
    CONCEPT_MIN,
    CONCEPT_PARAS,
    CONCEPT_TOP,
    CONCEPTS_OFF,
    CROSS_MIN_CO,
    CROSS_MIN_COS,
    CROSS_PER_NODE,
    EXPAND_TOP,
    FEW_PARAGRAPHS,
    GENERIC_TOTAL,
    KIND_CAP,
    RELATION_CROSS_MIN_CO,
    RELATION_CROSS_PER_NODE,
    RELATION_MIN_PARAS,
    RELATION_NODES,
    RING1,
    RING1_SEMANTIC,
    RING1_VERBETES,
    RING2_CONCEPTS,
    RING2_PER_NODE,
    RING2_TOTALS_TOP,
    TOTALS_TOP,
    VERIFY_TOP,
    WEAK_CONCEPT,
    CANON,
    LOCUCAO_VERB_NOISE,
    Totals,
    concept_hits,
    thesaurus_concepts,
    is_noisy_locucao,
    keep_graph_terms,
    keystr,
    node_kind,
    merge_nodes,
    metering,
    para_of_row,
    term_paragraphs,
    rank,
    thesaurus_docs,
    term_verbetes,
    canon_paras,
    graph_scope,
    metered,
)
from .graph_multi import (
    build_multi,
    joint_paragraphs,
    lift_terms,
    relation_integrate,
    relation_prepare,
)
from .rerank import NOISE_FILTER_OFF, TERM_MIN, Warnings, concept_terms, keep_relevant, parallel, relevant_terms, sense_input
from .synonyms import find_synonyms
from .textutil import contains_term, norm, plain, term_regexes
from . import mainserver_cache as ms_cache

log = logging.getLogger("deepresearch.graph")


def _corpus_total_docs() -> int:
    from .thesaurus import service as th_service

    return th_service.corpus_stats().total_docs


@metered
def prepare_graph(term: str, sources: list[str], progress=lambda msg: None, wide: bool = False,
                  forms: list[str] | None = None, canon: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Primeira fase, que não depende da busca semântica: parágrafos do termo e associações do
    anel 1. O pipeline a roda em paralelo ao dossiê e aos módulos. `forms`: outras formas que a pesquisa usou para o
    mesmo conceito (as expressões irmãs de uma locução, como «Enciclopédia dos Credores»), lidas junto com o termo."""
    if canon is not None:
        CANON.set(canon)
    t0 = time.perf_counter()
    term = term.strip()
    wide = False
    scope = graph_scope(sources, wide) or [x["indexId"] for x in ms.lexical_sources()]
    totals = Totals(sources or ())
    progress("Lendo os parágrafos do termo…")
    root_paras = term_paragraphs(term, scope)
    if forms:
        seen = {norm(p["text"])[:300] for p in root_paras}
        for f in forms:
            for p in term_paragraphs(f, scope):
                if norm(p["text"])[:300] not in seen:
                    seen.add(norm(p["text"])[:300])
                    root_paras.append(p)
    progress("Medindo associações do primeiro anel…")
    ranked = rank(term, root_paras, totals, 70)
    return {"term": term, "sources": sources, "wide": wide, "scope": scope, "rootParas": root_paras,
            "ranked": ranked, "totals": totals, "verbetes": term_verbetes(term, root_paras, scope),
            "seconds": time.perf_counter() - t0}


@metered
def build_graph(snapshot: dict[str, Any], progress=lambda msg: None,
                prepared: dict[str, Any] | None = None, wide: bool = False) -> dict[str, Any]:
    if CANON.get() is None:  # a base canônica gravada (1.4.198, ADR 0001)
        CANON.set(canon_paras(snapshot))
    wide = False
    mparts = ((snapshot.get("result") or {}).get("multi") or {}).get("parts") or []
    if len(mparts) >= 2:  # consulta com vários conceitos: um grafo por conceito, fundidos num só
        return build_multi(snapshot, mparts, progress, wide)
    t0 = time.perf_counter()
    term = snapshot["term"].strip()
    st = snapshot.get("settings") or {}
    res = snapshot.get("result") or {}
    model, effort = role_model(st, "grafo")
    ms_cache.cache_decisions("use" if st.get("llmCache", True) else "refresh")  # o Ajuste da pesquisa, também na Decisions
    sources = st.get("sources") or []
    root_key = inflection_key(norm(term))

    if not prepared or prepared["term"] != term or prepared["sources"] != sources or prepared["wide"] != wide:
        prepared = prepare_graph(term, sources, progress, wide,
                                 forms=[x["term"] for x in res.get("sisters") or [] if x.get("used")])
    t0 -= prepared["seconds"]  # tempo total do grafo inclui a fase preparatória
    warnings = Warnings()
    totals, scope_ids = prepared["totals"], prepared["scope"]
    root_paras, ranked = prepared["rootParas"], prepared["ranked"]

    # vizinhos semânticos (títulos similares e termos da expansão RAG), já filtrando os genéricos
    sem = res.get("semantic") or {}
    sem_terms: list[str] = []
    for it in sem.get("items") or []:
        title = plain(it.get("title") or "").strip()
        if title and len(title) <= 40 and not re.match(r"^\d", title):
            sem_terms.append(title)
    sem_terms += [t for t in ((sem.get("ragContext") or {}).get("relatedTerms") or [])]
    sem_terms = [t for t in dict.fromkeys(sem_terms) if inflection_key(norm(t)) != root_key][:15]
    sem_totals = totals.get_many(sem_terms)
    sem_terms = [t for t in sem_terms if sem_totals.get(t, 0) <= GENERIC_TOTAL]

    # sinônimos estritos (Decisions API): o mesmo conceito não ocupa duas vagas; em paralelo, a
    # mesma API descarta o ruído (palavras comuns, genéricas demais ou fora do tema)
    progress("Verificando sinônimos e relevância dos termos…")
    lexical = [c for c in ranked if node_kind(c["kinds"]) != "conceito"][:VERIFY_TOP]
    concepts = [c for c in ranked if node_kind(c["kinds"]) == "conceito"]
    pool_labels = [term] + [c["term"] for c in lexical + concepts] + sem_terms
    weight = {c["term"]: c["corpusTotal"] for c in ranked} | {t: sem_totals.get(t, 0) for t in sem_terms}
    from . import corpus_sense
    sense = ((res.get("sense") or {}).get("base") or (res.get("definologia") or {}).get("text")
             or (res.get("corpusSense") or {}).get("context") or corpus_sense.sense_text(res.get("corpusSense"))
             or (res.get("glossary") or {}).get("context") or "")
    syn, rel, crel = parallel(
        (lambda: find_synonyms(pool_labels, root=term, weight=weight, texts=[p["text"] for p in root_paras]),),
        (lambda: relevant_terms(term, lexical + [{"term": t} for t in sem_terms], sense=sense),),
        (lambda: concept_terms(term, concepts, sense=sense),),
    )
    canon, alias_map = syn["canonical"], syn["aliases"]
    if syn.get("failed"):
        warnings.add(SYNONYMS_OFF)
    if rel is None:
        warnings.add(NOISE_FILTER_OFF)
    if crel is None and concepts:
        warnings.add(CONCEPTS_OFF)
    root_aliases: list[str] = list(alias_map.get(term, []))
    noise = {t for t, p in (rel or {}).items() if p < TERM_MIN and not alias_map.get(t)}
    # conceito sem o filtro (API fora) fica de fora: entre eles há palavras comuns
    noise |= {c["term"] for c in concepts if (crel or {}).get(c["term"], 0) < CONCEPT_MIN}
    if noise:
        log.info("Grafo %s — ruído removido: %s", term, ", ".join(sorted(noise)))
    ranked = [c for c in ranked if canon.get(c["term"], c["term"]) == c["term"] and c["term"] not in noise]
    for c in ranked:
        c["aliases"] = alias_map.get(c["term"], [])
    sem_terms = [t for t in sem_terms if canon.get(t, t) == t and t not in noise]

    ring1, per_kind = [], Counter()
    for c in ranked:  # melhores por pontuação, respeitando a cota de cada tipo
        k = node_kind(c["kinds"])
        if per_kind[k] < KIND_CAP[k] and len(ring1) < RING1:
            ring1.append(c)
            per_kind[k] += 1

    nodes: dict[str, dict[str, Any]] = {}
    links: dict[tuple[str, str], dict[str, Any]] = {}

    def add_node(key: str, label: str, level: int, **extra: Any) -> None:
        if key == root_key or key in nodes:
            return
        nodes[key] = {"id": key, "label": label, "level": level, **extra}

    def add_link(a: str, b: str, weight: float, kind: str) -> None:
        if a == b:
            return
        pair = tuple(sorted((a, b)))
        if pair not in links or links[pair]["weight"] < weight:
            links[pair] = {"source": a, "target": b, "weight": round(weight, 3), "type": kind}

    root_natureza = str((res.get("sense") or {}).get("natureza") or "")
    root_polaridade = str((res.get("sense") or {}).get("polaridade") or "")
    nodes[root_key] = {"id": root_key, "label": term, "level": 0, "kind": "raiz", "aliases": root_aliases,
                       "corpusTotal": len(root_paras), "cooccurrences": None, "snippet": "",
                       **({"natureza": root_natureza} if root_natureza else {}),
                       **({"polaridade": root_polaridade} if root_polaridade else {})}
    max_score = max((c["score"] for c in ring1), default=1) or 1
    for c in ring1:
        add_node(c["key"], c["term"], 1, kind=node_kind(c["kinds"]), corpusTotal=c["corpusTotal"],
                 cooccurrences=c["cooccurrences"], snippet=c["snippet"], ref=c.get("ref"),
                 aliases=c.get("aliases") or [])
        add_link(root_key, c["key"], 0.35 + 0.65 * c["score"] / max_score, "árvore")

    added_sem = 0
    for t in sem_terms:
        k = inflection_key(norm(t))
        if k and k not in nodes and k != root_key and added_sem < RING1_SEMANTIC:
            add_node(k, t, 1, kind="semântico", corpusTotal=sem_totals.get(t) or None, cooccurrences=None,
                     snippet="", aliases=alias_map.get(t, []))
            add_link(root_key, k, 0.4, "semântico")
            added_sem += 1

    # verbetes da Enciclopédia que tratam do termo (o do próprio termo não; um que já é nó ganha a marca)
    verbetes = prepared.get("verbetes")
    if verbetes is None:
        verbetes = term_verbetes(term, root_paras, scope_ids)
    th_docs = thesaurus_docs()
    noise_keys = {inflection_key(norm(t)) for t in noise}
    added_vb = 0
    vb_max = max((v["n"] for v in verbetes[:RING1_VERBETES]), default=1) or 1
    for v in verbetes:
        k = inflection_key(norm(v["title"]))
        if not k or k == root_key or k in noise_keys:
            continue
        if k in nodes:
            nodes[k]["verbete"] = v["title"]
            continue
        if added_vb >= RING1_VERBETES:
            continue
        p = v["para"]
        add_node(k, v["title"], 1, kind="verbete", verbete=v["title"], corpusTotal=th_docs(v["title"]),
                 cooccurrences=v["n"], snippet=sentence_snippet(p["text"], norm(term)) or plain(p["text"])[:240],
                 ref=p.get("ref"), aliases=[])
        add_link(root_key, k, 0.3 + 0.4 * min(v["n"], vb_max) / vb_max, "árvore")
        added_vb += 1

    # promove conceitos explícitos de «Relações conceituais» do Dossiê para o Anel 1
    dossie_getter = res.get("_dossieGetter")
    dossie_text = str(res.get("dossie") or (dossie_getter() if callable(dossie_getter) else "") or "")
    dmap = dossie_relations(dossie_text) if dossie_text else {}
    if dmap:
        ranked_by_key = {c["key"]: c for c in ranked}
        root_alias_keys = {inflection_key(norm(a)) for a in root_aliases}
        for _dnorm, (d_label, _d_rel, d_expl, d_flip) in dmap.items():
            dk = inflection_key(norm(d_label))
            if not dk or dk == root_key or dk in root_alias_keys or dk in noise_keys:
                continue
            if dk not in nodes:
                rc = ranked_by_key.get(dk)
                add_node(
                    dk,
                    rc["term"] if rc else d_label,
                    1,
                    kind=node_kind(rc["kinds"]) if rc else "conceito",
                    corpusTotal=(rc["corpusTotal"] if rc else th_docs(d_label)) or None,
                    cooccurrences=rc["cooccurrences"] if rc else None,
                    snippet=(rc["snippet"] if rc and rc.get("snippet") else d_expl[:240]),
                    ref=rc.get("ref") if rc else None,
                    aliases=rc.get("aliases", []) if rc else [],
                )
            src, tgt = (dk, root_key) if d_flip else (root_key, dk)
            pair = tuple(sorted((src, tgt)))
            if pair not in links:
                links[pair] = {"source": src, "target": tgt, "weight": 0.85, "type": "dossie"}
            else:
                links[pair]["source"] = src
                links[pair]["target"] = tgt
                if links[pair]["weight"] < 0.85:
                    links[pair]["weight"] = 0.85

    # anel 2 -----------------------------------------------------------------
    expand = sorted((c for c in ring1 if c["key"] in nodes), key=lambda c: (node_kind(c["kinds"]) == "locução", -c["score"]))[:EXPAND_TOP]
    node_paras: dict[str, list[dict[str, Any]]] = {root_key: root_paras}
    root_words = set(root_key.split())
    ring2_sense = f"Vizinho do termo central «{term}» num mapa de ideias." + (f" Sentido de «{term}»: {sense[:600]}" if sense else "")

    def expand_one(c: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
        paras = term_paragraphs(c["term"], scope_ids)
        return c, paras, keep_graph_terms(c["term"], rank(c["term"], paras, totals, RING2_TOTALS_TOP), warnings.add, sense=ring2_sense)

    progress(f"Expandindo {len(expand)} termos para o segundo anel…")
    with ms.ContextPool(max_workers=EXPAND_TOP) as ex:  # todos de uma vez: cada um é quase só espera de rede
        for c, paras, sub in ex.map(expand_one, expand):
            node_paras[c["key"]] = paras
            sub_max = max((s["score"] for s in sub), default=1) or 1
            added = 0
            for s in sub:
                if s["key"] == root_key or set(s["key"].split()) <= root_words:  # «Credores» em «Livro dos Credores»
                    continue
                if s["key"] in nodes:  # já existe: vira ligação cruzada
                    add_link(c["key"], s["key"], 0.25 + 0.5 * s["score"] / sub_max, "cruzada")
                    continue
                if added >= RING2_PER_NODE:
                    continue
                add_node(s["key"], s["term"], 2, kind=node_kind(s["kinds"]), corpusTotal=s["corpusTotal"],
                         cooccurrences=s["cooccurrences"], snippet=s["snippet"], ref=s.get("ref"), parent=c["key"])
                add_link(c["key"], s["key"], 0.25 + 0.6 * s["score"] / sub_max, "árvore")
                added += 1

    # sinônimos introduzidos pelo anel 2 → fundidos no nó existente -------------
    ring2 = [n["label"] for n in nodes.values() if n["level"] == 2]
    if ring2:
        progress("Fundindo sinônimos do segundo anel…")
        syn2 = find_synonyms([n["label"] for n in nodes.values()], root=term, targets=ring2,
                             weight={n["label"]: n.get("corpusTotal") or 0 for n in nodes.values()},
                             texts=[p["text"] for ps in node_paras.values() for p in ps])
        if syn2.get("failed"):
            warnings.add(SYNONYMS_OFF)
        by_label = {n["label"]: n["id"] for n in nodes.values()}
        for alias, head in syn2["canonical"].items():
            if alias != head and alias in by_label and head in by_label:
                merge_nodes(nodes, links, by_label[alias], by_label[head])

    # arestas cruzadas por coocorrência --------------------------------------
    progress("Calculando coocorrências entre os termos…")
    seen_ids: set[str] = set()
    pool_paras: list[tuple[dict[str, Any], str]] = []
    for paras in node_paras.values():
        for p in paras:
            pid = p.get("id") or p["text"][:80]
            if pid not in seen_ids:
                seen_ids.add(pid)
                pool_paras.append((p, keystr(p["text"])))
    pool = [ks for _, ks in pool_paras]
    keys = list(nodes)
    # um nó está presente no parágrafo se aparecer por qualquer um dos seus nomes (a raiz também pelas expressões irmãs)
    forms = {k: [k] + [inflection_key(norm(a)) for a in nodes[k].get("aliases") or []] for k in keys}
    forms[root_key] += [inflection_key(norm(x["term"])) for x in res.get("sisters") or [] if x.get("used")]
    df: Counter = Counter()
    co: Counter = Counter()
    for ks in pool:
        present = [k for k in keys if any(f" {f} " in ks for f in forms[k])]
        df.update(present)
        for i in range(len(present)):
            for j in range(i + 1, len(present)):
                co[(present[i], present[j]) if present[i] < present[j] else (present[j], present[i])] += 1
    per_node: Counter = Counter()
    for (a, b), c in co.most_common():
        if c < CROSS_MIN_CO or (a, b) in links:
            continue
        cos = c / math.sqrt(max(df[a], 1) * max(df[b], 1))
        if cos < CROSS_MIN_COS or per_node[a] >= CROSS_PER_NODE or per_node[b] >= CROSS_PER_NODE:
            continue
        add_link(a, b, min(1.0, 0.15 + cos), "cruzada")
        per_node[a] += 1
        per_node[b] += 1
    for k in keys:
        nodes[k]["degree"] = sum(1 for (a, b) in links if k in (a, b))
        nodes[k]["poolCount"] = df.get(k, 0)

    # temas e descrições, e o tipo de cada ligação (ao mesmo tempo) ------------
    progress("Organizando os termos em temas e nomeando as ligações…")
    labels = {k: n["label"] for k, n in nodes.items()}
    (clusters, descr), _ = parallel(
        (lambda: themes_and_descriptions(term, [n for n in nodes.values() if n["level"] > 0], model, effort, warnings.add, sense),),
        (lambda: name_relations(term, sense, list(links.values()), labels, forms, pool_paras, warnings.add,
                                 root_key=root_key, dossie=dossie_text),),
    )
    for n in nodes.values():
        info = descr.get(n["id"])
        if info:
            n["cluster"] = info["cluster"]
            n["description"] = info["description"]
    for n in nodes.values():
        if n["level"] == 0:
            n["cluster"] = -1
        elif "cluster" not in n:
            parent = nodes.get(n.get("parent") or "")
            n["cluster"] = parent.get("cluster", 0) if parent else 0

    return {
        "term": term,
        "nodes": list(nodes.values()),
        "links": list(links.values()),
        "clusters": clusters,
        "meta": {
            "paragraphs": len(pool),
            "seconds": round(time.perf_counter() - t0, 1),
            "scope": "obras selecionadas" if graph_scope(sources, wide) else "corpus inteiro",
            # obras usadas (vazio = corpus inteiro): a expansão interativa de nós segue as mesmas
            "sourceIds": graph_scope(sources, wide),
            "wide": wide,
            # poucas ocorrências nas obras selecionadas: a interface oferece ampliar
            "few": bool(graph_scope(sources, wide)) and len(root_paras) < FEW_PARAGRAPHS,
            "warnings": warnings.list(),
        },
    }


def expand_node(label: str, existing: list[str], sources: list[str] | None = None, *,
                model: str = DEFAULTS["model"], effort: str = "low",
                existing_labels: dict[str, str] | None = None,
                canon: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Vizinhos de um nó (para expansão interativa), nos trechos da base canônica da pesquisa (`canon`; 1.4.198, ADR
    0001): o termo que não aparece nela volta sem vizinhos e com `outside`. Nós já existentes viram ligações."""
    if canon is not None:
        CANON.set(canon)
    warnings = Warnings()
    totals = Totals(sources or ())
    key = inflection_key(norm(label))
    paras = term_paragraphs(label, sources)
    ranked = keep_graph_terms(label, rank(label, paras, totals, TOTALS_TOP), warnings.add, limit=16)
    existing_set = set(existing)
    sub_max = max((s["score"] for s in ranked), default=1) or 1
    nodes, links = [], []
    for s in ranked:
        if s["key"] == key:
            continue
        w = round(0.25 + 0.6 * s["score"] / sub_max, 3)
        if s["key"] in existing_set:
            links.append({"source": key, "target": s["key"], "weight": w, "type": "cruzada"})
            continue
        if len(nodes) >= 6:
            continue
        nodes.append({"id": s["key"], "label": s["term"], "level": 3, "kind": node_kind(s["kinds"]),
                      "corpusTotal": s["corpusTotal"], "cooccurrences": s["cooccurrences"],
                      "snippet": s["snippet"], "ref": s.get("ref"), "parent": key, "description": "",
                      "expandedFrom": label})
        links.append({"source": key, "target": s["key"], "weight": w, "type": "árvore"})
    # vizinho novo que é sinônimo de um termo já no grafo vira ligação para ele, não um nó repetido
    aliases_for: dict[str, list[str]] = {}
    if nodes and existing_labels:
        syn = find_synonyms(list(existing_labels.values()) + [n["label"] for n in nodes],
                            targets=[n["label"] for n in nodes])
        if syn.get("failed"):
            warnings.add(SYNONYMS_OFF)
        id_of = {lab: nid for nid, lab in existing_labels.items()}
        kept = []
        for n in nodes:
            head = syn["canonical"].get(n["label"], n["label"])
            if head != n["label"] and head in id_of:
                aliases_for.setdefault(id_of[head], []).append(n["label"])
                links = [l for l in links if l["target"] != n["id"]]
                if id_of[head] != key:
                    links.append({"source": key, "target": id_of[head], "weight": 0.5, "type": "cruzada"})
            else:
                kept.append(n)
        nodes = kept
    labels = (existing_labels or {}) | {n["id"]: n["label"] for n in nodes} | {key: label}
    forms = {k: [k] for k in labels}
    pool = [(p, keystr(p["text"])) for p in paras]
    parallel((lambda: describe(label, nodes, model, effort, warnings.add),),
             (lambda: name_relations(label, "", links, labels, forms, pool, warnings.add),))
    if not paras:
        warnings.add(f"«{label}» não aparece na base canônica desta pesquisa: fora desta pesquisa.")
    return {"nodes": nodes, "links": links, "paragraphs": len(paras), "aliasesFor": aliases_for,
            "warnings": warnings.list(), **({"outside": True} if not paras else {})}


# ---------------------------------------------------------------------------
# Jobs de grafo (construção em segundo plano, com progresso)
# ---------------------------------------------------------------------------
GRAPH_JOBS: dict[str, dict[str, Any]] = {}
_lock = threading.Lock()
GRAPH_ERROR_TTL = 15 * 60


def _prune_graph_errors() -> None:
    now = time.monotonic()
    expired = [job_id for job_id, state in GRAPH_JOBS.items() if state.get("_expires", float("inf")) <= now]
    for job_id in expired:
        del GRAPH_JOBS[job_id]


def graph_job_status(job_id: str) -> dict[str, Any] | None:
    with _lock:
        _prune_graph_errors()
        state = GRAPH_JOBS.get(job_id)
        return {k: v for k, v in state.items() if not k.startswith("_")} if state else None


def _finish_graph_job(job_id: str, state: dict[str, Any], error: Exception | None = None) -> None:
    with _lock:
        if error is None:
            state.update(status="done", message="Concluído")
            if GRAPH_JOBS.get(job_id) is state:
                del GRAPH_JOBS[job_id]  # o grafo já foi gravado por on_done
        else:
            state.update(status="error", error=str(error)[:300], _expires=time.monotonic() + GRAPH_ERROR_TTL)


def start_graph_job(job_id: str, snapshot: dict[str, Any], on_done, wide: bool = False) -> dict[str, Any]:
    with _lock:
        _prune_graph_errors()
        cur = GRAPH_JOBS.get(job_id)
        if cur and cur["status"] == "running":
            return dict(cur)
        state = {"status": "running", "message": "Iniciando…", "error": None}
        GRAPH_JOBS[job_id] = state

    def run() -> None:
        def progress(message: str) -> None:
            with _lock:
                state["message"] = message

        try:
            graph = build_graph(snapshot, progress=progress, wide=wide)
            on_done(graph)
            _finish_graph_job(job_id, state)
        except Exception as exc:
            log.error("Grafo %s falhou", job_id, exc_info=True)
            _finish_graph_job(job_id, state, exc)

    context = contextvars.copy_context()
    initial = dict(state)
    threading.Thread(target=context.run, args=(run,), daemon=True, name=f"graph-{job_id}").start()
    return initial


def adopt_graph_job(job_id: str, future, on_done, fallback) -> dict[str, Any]:
    """Recolhe o grafo que o pipeline começou a construir durante a pesquisa: mostra "construindo"
    até ele ficar pronto e então o grava. Se a construção antecipada falhou, `fallback()` refaz."""
    with _lock:
        _prune_graph_errors()
        cur = GRAPH_JOBS.get(job_id)
        if cur and cur["status"] == "running":
            return dict(cur)
        state = {"status": "running", "message": "Construindo o grafo…", "error": None}
        GRAPH_JOBS[job_id] = state

    def run() -> None:
        try:
            graph = future.result()
        except Exception:  # noqa: BLE001
            log.warning("Grafo antecipado %s falhou; refazendo", job_id, exc_info=True)
            with _lock:
                GRAPH_JOBS.pop(job_id, None)
            fallback()
            return
        try:
            on_done(graph)
            _finish_graph_job(job_id, state)
        except Exception as exc:
            log.error("Grafo %s: falha ao gravar", job_id, exc_info=True)
            _finish_graph_job(job_id, state, exc)

    context = contextvars.copy_context()
    initial = dict(state)
    threading.Thread(target=context.run, args=(run,), daemon=True, name=f"graph-adopt-{job_id}").start()
    return initial

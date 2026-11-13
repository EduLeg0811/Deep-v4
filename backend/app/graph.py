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

import json
import logging
import math
import re
import threading
import time
from collections import Counter
import contextvars
import functools
from typing import Any

from . import mainserver as ms
from .config import role_model
from .associations import MIN_DF, _SENT, _corpus_total, _key, _mine, _snippet, _WORD, flawed, score_candidate, sense_block
from .rerank import (NOISE_FILTER_OFF, TERM_MIN, Warnings, concept_terms, keep_relevant, parallel, relevant_terms,
                     sense_input)
from .encyclopedia import ec_index
from .synonyms import find_synonyms
from .textutil import contains_term, norm, plain, term_regexes

log = logging.getLogger("deepresearch.graph")

RING1 = 18          # nós do anel 1 vindos do levantamento léxico e dos conceitos (além dos promovidos pelo Dossiê)
RING1_SEMANTIC = 4  # nós extras vindos da busca semântica
RING1_VERBETES = 4  # verbetes da Enciclopédia que tratam do termo
EXPAND_TOP = 5      # nós do anel 1 que ganham vizinhos próprios
RING2_PER_NODE = 3
TOTALS_TOP = 30     # candidatos por nó cujo total no corpus é consultado (expansão interativa)
RING2_TOTALS_TOP = 20  # idem no anel 2 (só RING2_PER_NODE entram; cada total custa ~35 ms em fila)
KIND_CAP = {"família": 6, "ênfase": 6, "locução": 3, "conceito": 10}  # composição do anel 1
VERIFY_TOP = 45       # termos léxicos do anel 1 que passam pelos filtros de sinônimos e de relevância
CONCEPT_TOP = 30      # conceitos do Thesaurus por levantamento (todos passam pelo filtro de conceitos)
RING2_CONCEPTS = 15   # conceitos verificados por nó no anel 2 e na expansão
CONCEPT_MIN = 0.5     # probabilidade mínima de ser ideia ligada ao termo (palavras comuns ficam abaixo de 0,2)
CONCEPT_PARAS = 600   # parágrafos varridos atrás de conceitos (~0,4 s a cada 500)
WEAK_CONCEPT = 0.8    # conceito que só existe como título do LO (lá há palavras comuns): pontua menos
GENERIC_TOTAL = 2500  # vizinhos semânticos mais frequentes que isso são genéricos demais
CROSS_MIN_CO = 3
CROSS_MIN_COS = 0.10
CROSS_PER_NODE = 3
RELATION_MIN_PARAS = 12  # abaixo disso nas obras selecionadas, a relação olha o corpus inteiro
RELATION_NODES = 18   # núcleo relacional: termos que ligam os conceitos nos parágrafos em que aparecem juntos
RELATION_CROSS_MIN_CO = 2
RELATION_CROSS_PER_NODE = 4


# 1.4.198 (ADR 0001, rodada 5): o Grafo lê a base canônica gravada na pesquisa, não o corpus. Cada ponto de entrada
# (prepare_graph, build_graph, expand_node) põe aqui os trechos dela; as funções abaixo os filtram em vez de buscar.
_CANON: contextvars.ContextVar[list[dict[str, Any]] | None] = contextvars.ContextVar("graph_canon", default=None)


def canon_paras(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    """Os trechos das bases canônicas gravadas na pesquisa (o conceito, cada conceito e a relação), sem repetir, no
    formato de `_para`."""
    res = snapshot.get("result") or {}
    bases = [res.get("canon") or {}, *((p.get("canon") or {}) for p in res.get("parts") or []),
             (res.get("relation") or {}).get("canon") or {}]
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for b in bases:
        for x in b.get("items") or []:
            text = str(x.get("text") or "")
            k = norm(text)[:300]
            if not text or k in seen:
                continue
            seen.add(k)
            out.append({"id": x.get("id"), "text": text, "source": x.get("source"),
                        "ref": {"sourceId": x.get("indexId"), "source": x.get("source"),
                                "title": str(x.get("title") or ""), "page": str(x.get("page") or "")}})
    return out


class _Totals:
    """Cache thread-safe das ocorrências de cada forma nas obras do grafo (contagens.py; 1.4.198: não no corpus
    inteiro)."""

    def __init__(self, sources: list[str] | tuple[str, ...] = ()) -> None:
        self._d: dict[str, int] = {}
        self._lock = threading.Lock()
        self.sources = tuple(sorted(sources))

    def get_many(self, forms: list[str]) -> dict[str, int]:
        missing = [f for f in forms if f not in self._d]
        if missing:
            for f, t in zip(missing, ms.map_io(lambda f: _corpus_total(f, self.sources), missing)):
                with self._lock:
                    self._d[f] = t
        return {f: self._d.get(f, 0) for f in forms}


def _para(r: dict[str, Any]) -> dict[str, Any]:
    md = r.get("metadata") or {}
    return {
        "id": r.get("id"), "text": str(r.get("text") or ""), "source": r.get("sourceLabel") or r.get("book"),
        # referência do trecho (obra, título, página) para citar no painel do nó
        "ref": {"sourceId": r.get("sourceId"), "source": r.get("sourceLabel") or r.get("book"),
                "title": str(r.get("title") or md.get("title") or ""),
                "page": str(r.get("page") or md.get("page") or "")},
    }


def _paragraphs(term: str, source_ids: list[str] | None = None) -> list[dict[str, Any]]:
    """Os trechos da base canônica (o contexto do grafo) que trazem o termo, nas obras dadas (vazio: todas)."""
    pats = term_regexes(term)
    keep = set(source_ids or [])
    return [p for p in _CANON.get() or []
            if (not keep or (p.get("ref") or {}).get("sourceId") in keep) and contains_term(plain(p["text"]), pats)]


# Fragmentos verbais/colocações sintáticas que não devem virar nós de conceito quando classificados só como locução.
_LOCUCAO_VERB_NOISE = frozenset({
    "significa", "significam", "constitui", "constituem", "representa", "representam",
    "define", "definem", "refere", "referem", "trata", "tratam", "implica", "implicam",
    "exige", "exigem", "permite", "permitem", "torna", "tornam", "possui", "possuem",
    "tem", "têm", "sao", "são", "era", "eram", "foi", "foram", "sera", "será",
    "pode", "podem", "deve", "devem", "faz", "fazem", "gera", "geram", "causa", "causam",
    "leva", "levam", "traz", "trazem", "mostra", "mostram", "indica", "indicam",
    "envolve", "envolvem", "inclui", "incluem", "abrange", "abrangem",
    "compreende", "compreendem", "caracteriza", "caracterizam", "expressa", "expressam",
    "traduz", "traduzem",
})


def _is_noisy_locucao(label: str, kinds_list: list[str]) -> bool:
    if _kind(kinds_list) != "locução":
        return False
    return any(w in _LOCUCAO_VERB_NOISE for w in norm(label).split())


def _rank(term: str, paras: list[dict[str, Any]], totals: _Totals, top: int, min_df: int = MIN_DF,
          concepts: bool = True) -> list[dict[str, Any]]:
    snippet_refs: dict[str, Any] = {}
    df, forms, kinds, snippets = _mine([p["text"] for p in paras], term, [p.get("ref") for p in paras], snippet_refs)
    pool = []
    for k, c in sorted(df.items(), key=lambda x: -x[1]):
        if c < min_df:
            continue
        label = forms[k].most_common(1)[0][0]
        if _is_noisy_locucao(label, kinds[k]):
            continue
        pool.append((k, c))
        if len(pool) >= top:
            break
    ranked: list[dict[str, Any]] = []
    if pool:
        display = {k: forms[k].most_common(1)[0][0] for k, _ in pool}
        tot = totals.get_many([display[k] for k, _ in pool])
        ranked = [score_candidate(k, display[k], c, tot.get(display[k]) or 0, kinds[k], snippets.get(k, "")) for k, c in pool]
        for item in ranked:
            item["ref"] = snippet_refs.get(item["key"])
    if concepts:
        ranked += _concepts(term, paras, {c["key"] for c in ranked}, min_df)
    ranked.sort(key=lambda x: -x["score"])
    return ranked


def _concept_hits(text: str, th) -> dict[str, str]:
    """{cabeça do Thesaurus: forma escrita} no texto já normalizado, do mais longo para o mais curto
    («banco de dados» não vira também «banco» e «dados»)."""
    from .thesaurus.text import is_stopword

    words = text.split()
    top = min(th.max_words, 4)
    found: dict[str, str] = {}
    i = 0
    while i < len(words):
        for n in range(min(top, len(words) - i), 0, -1):
            form = " ".join(words[i:i + n])
            head = th.resolve(form)
            if head and not (n == 1 and is_stopword(form)):
                found.setdefault(head, form)
                i += n
                break
        else:
            i += 1
    return found


def _concepts(term: str, paras: list[dict[str, Any]], skip: set[str], min_df: int = MIN_DF) -> list[dict[str, Any]]:
    """Conceitos do Thesaurus (glossário, Enciclopédia, LO) presentes nos parágrafos do termo, pontuados como os
    demais candidatos (coocorrência × especificidade, pelo nº de parágrafos do conceito no corpus). Captam as ideias
    com que o termo é pensado mesmo quando o autor não as destaca. Sem o Thesaurus, nenhum."""
    try:
        from .thesaurus import service
        from .thesaurus.text import normalize_for_match

        th = service.current()
        if not len(th):
            return []
    except Exception:  # noqa: BLE001
        log.warning("Conceitos do Thesaurus indisponíveis para o grafo", exc_info=True)
        return []
    own = set(_key(norm(term)).split())
    df: Counter = Counter()
    first: dict[str, tuple[int, str]] = {}
    for i, p in enumerate(paras[:CONCEPT_PARAS]):
        for head, form in _concept_hits(normalize_for_match(p["text"]), th).items():
            df[head] += 1
            first.setdefault(head, (i, form))
    out = []
    for head, c in df.items():
        if c < min_df:
            continue
        entry = th.terms.get(head) or {}
        label = entry.get("term") or head
        k = _key(norm(label))
        # o próprio termo ou uma palavra dele («Credores» em «Livro dos Credores») não é vizinho
        if not k or k in skip or set(k.split()) <= own:
            continue
        docs = int(entry.get("docs") or 0)
        if docs > GENERIC_TOTAL:
            continue
        i, form = first[head]
        cand = score_candidate(k, label, c, docs, ["conceito"], _snippet(paras[i]["text"], form))
        if not th.is_field_term(head):
            cand["score"] = round(cand["score"] * WEAK_CONCEPT, 3)
        cand["ref"] = paras[i].get("ref")
        out.append(cand)
    out.sort(key=lambda x: -x["score"])
    keys: set[str] = set()  # cabeças que são flexão uma da outra («Traíra», «Traíras»): fica a de maior pontuação
    return [c for c in out if not (c["key"] in keys or keys.add(c["key"]))][:CONCEPT_TOP]


def _merge_nodes(nodes: dict[str, dict[str, Any]], links: dict[tuple[str, str], dict[str, Any]],
                 alias_id: str, head_id: str) -> None:
    """Funde o nó `alias_id` em `head_id`: o rótulo vira "também chamado" e as ligações migram."""
    alias, head = nodes.pop(alias_id), nodes[head_id]
    merged = (head.get("aliases") or []) + [alias["label"]] + (alias.get("aliases") or [])
    seen = {norm(head["label"])}
    head["aliases"] = [m for m in merged if not (norm(m) in seen or seen.add(norm(m)))]
    for pair in [p for p in links if alias_id in p]:
        link = links.pop(pair)
        other = pair[1] if pair[0] == alias_id else pair[0]
        if other == head_id:
            continue
        new = tuple(sorted((head_id, other)))
        if new not in links or links[new]["weight"] < link["weight"]:
            links[new] = {**link, "source": head_id if link["source"] == alias_id else link["source"],
                          "target": head_id if link["target"] == alias_id else link["target"]}
    for n in nodes.values():
        if n.get("parent") == alias_id:
            n["parent"] = head_id


def _keep(term: str, ranked: list[dict[str, Any]], warn, limit: int = 12, sense: str = "") -> list[dict[str, Any]]:
    """Filtro de ruído de um levantamento (anel 2 e expansão): os termos léxicos pela pergunta de termo técnico (os
    primeiros `limit`), os conceitos pela de ideia ligada ao termo; conceito não verificado sai. `sense`: o assunto
    do grafo, para o vizinho de «Diário» ser o diário da tenepes e não qualquer diário."""
    lexical = [c for c in ranked if _kind(c["kinds"]) != "conceito"]
    concepts = [c for c in ranked if _kind(c["kinds"]) == "conceito"][:RING2_CONCEPTS]
    kept, crel = parallel((lambda: keep_relevant(term, lexical, limit=limit, warn=warn, sense=sense),),
                          (lambda: concept_terms(term, concepts, sense=sense),))
    if crel is None and concepts:
        warn(CONCEPTS_OFF)
    kept = kept + [c for c in concepts if (crel or {}).get(c["term"], 0) >= CONCEPT_MIN]
    kept.sort(key=lambda x: -x["score"])
    return kept


def _thesaurus_docs():
    """title → nº de parágrafos do conceito no corpus, pelo Thesaurus (None se não estiver nele ou sem Thesaurus)."""
    try:
        from .thesaurus import service
        from .thesaurus.text import normalize_for_match

        th = service.current()
    except Exception:  # noqa: BLE001
        return lambda _title: None

    def docs(title: str) -> int | None:
        head = th.resolve(normalize_for_match(title))
        return int((th.terms.get(head) or {}).get("docs") or 0) or None if head else None

    return docs


def _kind(kinds: list[str]) -> str:
    return next((k for k in ("família", "ênfase", "locução", "conceito") if k in kinds), "locução")


def _keystr(text: str) -> str:
    """O parágrafo como chaves de palavra, para achar os nós. A palavra com hífen vale inteira e por partes:
    «recéxis-recin» conta para o nó «recéxis-recin» e também para «recéxis» e «recin» (antes, para nenhum dos dois)."""
    keys = []
    for w in _WORD.findall(plain(text)):
        keys.append(_key(norm(w)))
        if "-" in w:
            keys.extend(_key(norm(p)) for p in w.split("-") if len(p) > 1)
    return " " + " ".join(keys) + " "


FEW_PARAGRAPHS = 60  # abaixo disso, o grafo nas obras selecionadas sai ralo: a interface oferece ampliar (com 40, um tema
# raro de 42 parágrafos ficava com 5 nós e sem a oferta)


def graph_scope(sources: list[str], wide: bool = False) -> list[str]:
    """Obras de onde o grafo tira os parágrafos: as selecionadas (1.4.198: sem o «corpus inteiro»; `wide` é ignorado,
    para pesquisas e chamadas antigas)."""
    return list(sources or [])


_metering: contextvars.ContextVar[bool] = contextvars.ContextVar("graph_metering", default=False)


def metered(fn):
    """Mede o que `fn` gasta (LLM e Decisions API) e o devolve no dict, em `usage`: o custo do grafo, que o Relatório
    soma ao da pesquisa. Dentro de outra medição (build_graph chama prepare_graph), as chamadas ficam na de fora; o
    `usage` de um `prepared` já medido (a fase 1, antecipada durante a pesquisa) é somado."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        if _metering.get():
            return fn(*args, **kwargs)
        trace: list[dict[str, Any]] = []
        decisions: list[dict[str, Any]] = []

        def run():
            _metering.set(True)
            ms.track_llm(trace)
            ms.track_decisions(decisions)
            return fn(*args, **kwargs)

        out = contextvars.copy_context().run(run)
        if isinstance(out, dict):
            before = (kwargs.get("prepared") or {}).get("usage") or {}
            dec = ms.decisions_usage(decisions)
            for k, v in (before.get("decisions") or {}).items():
                dec[k] = dec.get(k, 0) + int(v or 0)
            out["usage"] = {"trace": [*(before.get("trace") or []), *trace], "decisions": dec}
        return out
    return wrapper


@metered
def prepare_graph(term: str, sources: list[str], progress=lambda msg: None, wide: bool = False,
                  forms: list[str] | None = None, canon: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Primeira fase, que não depende da busca semântica: parágrafos do termo e associações do
    anel 1. O pipeline a roda em paralelo ao dossiê e aos módulos. `forms`: outras formas que a pesquisa usou para o
    mesmo conceito (as expressões irmãs de uma locução, como «Enciclopédia dos Credores»), lidas junto com o termo."""
    if canon is not None:
        _CANON.set(canon)
    t0 = time.perf_counter()
    term = term.strip()
    wide = False
    scope = graph_scope(sources, wide) or [x["indexId"] for x in ms.lexical_sources()]
    totals = _Totals(sources or ())
    progress("Lendo os parágrafos do termo…")
    root_paras = _paragraphs(term, scope)
    if forms:
        seen = {norm(p["text"])[:300] for p in root_paras}
        for f in forms:
            for p in _paragraphs(f, scope):
                if norm(p["text"])[:300] not in seen:
                    seen.add(norm(p["text"])[:300])
                    root_paras.append(p)
    progress("Medindo associações do primeiro anel…")
    ranked = _rank(term, root_paras, totals, 70)
    return {"term": term, "sources": sources, "wide": wide, "scope": scope, "rootParas": root_paras,
            "ranked": ranked, "totals": totals, "verbetes": _verbetes(term, root_paras, scope),
            "seconds": time.perf_counter() - t0}


def _verbetes(term: str, root_paras: list[dict[str, Any]], scope: list[str]) -> list[dict[str, Any]]:
    """Verbetes da Enciclopédia em que o termo aparece (título, nº de parágrafos com o termo e o primeiro deles).
    Com a Enciclopédia fora das obras do grafo, lê só ela: o verbete é a referência conceitual do corpus. Com uma
    divisão dela entre as obras (só Waldo Vieira, só os demais autores), vale essa divisão."""
    ec = ec_index(scope)
    rows = [p for p in root_paras if (p.get("ref") or {}).get("sourceId") == ec]  # os da canônica (1.4.198)
    count: Counter = Counter()
    first: dict[str, dict[str, Any]] = {}
    for p in rows:
        title = plain((p.get("ref") or {}).get("title") or "").strip()
        if title:
            count[title] += 1
            first.setdefault(title, p)
    return [{"title": t, "n": n, "para": first[t]} for t, n in count.most_common()]


@metered
def build_graph(snapshot: dict[str, Any], progress=lambda msg: None,
                prepared: dict[str, Any] | None = None, wide: bool = False) -> dict[str, Any]:
    if _CANON.get() is None:  # a base canônica gravada (1.4.198, ADR 0001)
        _CANON.set(canon_paras(snapshot))
    wide = False
    mparts = ((snapshot.get("result") or {}).get("multi") or {}).get("parts") or []
    if len(mparts) >= 2:  # consulta com vários conceitos: um grafo por conceito, fundidos num só
        return _build_multi(snapshot, mparts, progress, wide)
    t0 = time.perf_counter()
    term = snapshot["term"].strip()
    st = snapshot.get("settings") or {}
    res = snapshot.get("result") or {}
    model, effort = role_model(st, "grafo")
    ms.cache_decisions("use" if st.get("llmCache", True) else "refresh")  # o Ajuste da pesquisa, também na Decisions
    sources = st.get("sources") or []
    root_key = _key(norm(term))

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
    sem_terms = [t for t in dict.fromkeys(sem_terms) if _key(norm(t)) != root_key][:15]
    sem_totals = totals.get_many(sem_terms)
    sem_terms = [t for t in sem_terms if sem_totals.get(t, 0) <= GENERIC_TOTAL]

    # sinônimos estritos (Decisions API): o mesmo conceito não ocupa duas vagas; em paralelo, a
    # mesma API descarta o ruído (palavras comuns, genéricas demais ou fora do tema)
    progress("Verificando sinônimos e relevância dos termos…")
    lexical = [c for c in ranked if _kind(c["kinds"]) != "conceito"][:VERIFY_TOP]
    concepts = [c for c in ranked if _kind(c["kinds"]) == "conceito"]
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
        k = _kind(c["kinds"])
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
        add_node(c["key"], c["term"], 1, kind=_kind(c["kinds"]), corpusTotal=c["corpusTotal"],
                 cooccurrences=c["cooccurrences"], snippet=c["snippet"], ref=c.get("ref"),
                 aliases=c.get("aliases") or [])
        add_link(root_key, c["key"], 0.35 + 0.65 * c["score"] / max_score, "árvore")

    added_sem = 0
    for t in sem_terms:
        k = _key(norm(t))
        if k and k not in nodes and k != root_key and added_sem < RING1_SEMANTIC:
            add_node(k, t, 1, kind="semântico", corpusTotal=sem_totals.get(t) or None, cooccurrences=None,
                     snippet="", aliases=alias_map.get(t, []))
            add_link(root_key, k, 0.4, "semântico")
            added_sem += 1

    # verbetes da Enciclopédia que tratam do termo (o do próprio termo não; um que já é nó ganha a marca)
    verbetes = prepared.get("verbetes")
    if verbetes is None:
        verbetes = _verbetes(term, root_paras, scope_ids)
    th_docs = _thesaurus_docs()
    noise_keys = {_key(norm(t)) for t in noise}
    added_vb = 0
    vb_max = max((v["n"] for v in verbetes[:RING1_VERBETES]), default=1) or 1
    for v in verbetes:
        k = _key(norm(v["title"]))
        if not k or k == root_key or k in noise_keys:
            continue
        if k in nodes:
            nodes[k]["verbete"] = v["title"]
            continue
        if added_vb >= RING1_VERBETES:
            continue
        p = v["para"]
        add_node(k, v["title"], 1, kind="verbete", verbete=v["title"], corpusTotal=th_docs(v["title"]),
                 cooccurrences=v["n"], snippet=_snippet(p["text"], norm(term)) or plain(p["text"])[:240],
                 ref=p.get("ref"), aliases=[])
        add_link(root_key, k, 0.3 + 0.4 * min(v["n"], vb_max) / vb_max, "árvore")
        added_vb += 1

    # promove conceitos explícitos de «Relações conceituais» do Dossiê para o Anel 1
    dossie_getter = res.get("_dossieGetter")
    dossie_text = str(res.get("dossie") or (dossie_getter() if callable(dossie_getter) else "") or "")
    dmap = dossie_relations(dossie_text) if dossie_text else {}
    if dmap:
        ranked_by_key = {c["key"]: c for c in ranked}
        root_alias_keys = {_key(norm(a)) for a in root_aliases}
        for _dnorm, (d_label, _d_rel, d_expl, d_flip) in dmap.items():
            dk = _key(norm(d_label))
            if not dk or dk == root_key or dk in root_alias_keys or dk in noise_keys:
                continue
            if dk not in nodes:
                rc = ranked_by_key.get(dk)
                add_node(
                    dk,
                    rc["term"] if rc else d_label,
                    1,
                    kind=_kind(rc["kinds"]) if rc else "conceito",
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
    expand = sorted((c for c in ring1 if c["key"] in nodes), key=lambda c: (_kind(c["kinds"]) == "locução", -c["score"]))[:EXPAND_TOP]
    node_paras: dict[str, list[dict[str, Any]]] = {root_key: root_paras}
    root_words = set(root_key.split())
    ring2_sense = f"Vizinho do termo central «{term}» num mapa de ideias." + (f" Sentido de «{term}»: {sense[:600]}" if sense else "")

    def expand_one(c: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
        paras = _paragraphs(c["term"], scope_ids)
        return c, paras, _keep(c["term"], _rank(c["term"], paras, totals, RING2_TOTALS_TOP), warnings.add, sense=ring2_sense)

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
                add_node(s["key"], s["term"], 2, kind=_kind(s["kinds"]), corpusTotal=s["corpusTotal"],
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
                _merge_nodes(nodes, links, by_label[alias], by_label[head])

    # arestas cruzadas por coocorrência --------------------------------------
    progress("Calculando coocorrências entre os termos…")
    seen_ids: set[str] = set()
    pool_paras: list[tuple[dict[str, Any], str]] = []
    for paras in node_paras.values():
        for p in paras:
            pid = p.get("id") or p["text"][:80]
            if pid not in seen_ids:
                seen_ids.add(pid)
                pool_paras.append((p, _keystr(p["text"])))
    pool = [ks for _, ks in pool_paras]
    keys = list(nodes)
    # um nó está presente no parágrafo se aparecer por qualquer um dos seus nomes (a raiz também pelas expressões irmãs)
    forms = {k: [k] + [_key(norm(a)) for a in nodes[k].get("aliases") or []] for k in keys}
    forms[root_key] += [_key(norm(x["term"])) for x in res.get("sisters") or [] if x.get("used")]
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
        (lambda: _themes(term, [n for n in nodes.values() if n["level"] > 0], model, effort, warnings.add, sense),),
        (lambda: _name_relations(term, sense, list(links.values()), labels, forms, pool_paras, warnings.add,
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


def _joint_paragraphs(snapshot: dict[str, Any], parts: list[str], scope: list[str]) -> list[dict[str, Any]]:
    """Os trechos da base canônica em que TODOS os conceitos aparecem, nas obras dadas (1.4.198, ADR 0001)."""
    pats = [term_regexes(p) for p in parts]
    keep = set(scope or [])
    return [p for p in _CANON.get() or []
            if (not keep or (p.get("ref") or {}).get("sourceId") in keep)
            and all(contains_term(plain(p["text"]), pt) for pt in pats)]


def _lift_terms(parts: list[str], paras: list[dict[str, Any]], part_keys: set[str]) -> list[dict[str, Any]]:
    """Termos-cabeça do tesauro que aparecem nos parágrafos conjuntos acima do esperado (como o Thesaurus faz por
    conceito, aqui sobre o recorte em que os conceitos estão juntos). Pontuação normalizada: o melhor vale 1."""
    from .thesaurus import service as th_service
    from .thesaurus.expand import active_forms, expand_query
    from .thesaurus.relations import relation_map

    th = th_service.current()
    if not len(th):
        return []
    forms = [f for f, _ in active_forms(expand_query(" e ".join(parts), th))] or list(parts)
    rows = relation_map(forms, [p["text"] for p in paras], th, th_service._corpus().total_docs)["related"]  # noqa: SLF001
    top = max((r["score"] for r in rows), default=1) or 1
    out = []
    for r in rows[:40]:
        key = _key(norm(r["display"]))
        if key in part_keys:
            continue
        out.append({"key": key, "term": r["display"], "score": round(r["score"] / top, 3), "cooccurrences": r["together"],
                    "corpusTotal": r["docs"], "kinds": ["relação"], "snippet": "", "by": list(parts)})
    return out


def _relation_prepare(snapshot: dict[str, Any], parts: list[str], wide: bool, progress) -> dict[str, Any] | None:
    """Fase sem IA do núcleo relacional: parágrafos conjuntos e os termos que mais os caracterizam
    (família/locuções de cada conceito e destaques do autor, pontuados como no anel 1)."""
    st = snapshot.get("settings") or {}
    everything = [x["indexId"] for x in ms.lexical_sources()]
    scope = graph_scope(st.get("sources") or [], wide) or everything
    progress("Lendo os parágrafos em que os conceitos aparecem juntos…")
    paras = _joint_paragraphs(snapshot, parts, scope)
    widened = False  # 1.4.198: sem ampliar para o corpus inteiro (ADR 0001)
    if len(paras) < 2:
        return None
    totals = _Totals()
    min_df = 1 if len(paras) < 15 else MIN_DF  # com poucos parágrafos, um destaque do autor já é sinal
    part_keys = {_key(norm(p)) for p in parts}
    merged: dict[str, dict[str, Any]] = {}
    for p in parts:
        for c in _rank(p, paras, totals, 70, min_df, concepts=False):  # os do tesauro vêm por _lift_terms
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
        for c in _lift_terms(parts, paras, part_keys):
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


def _relation_integrate(rel: dict[str, Any], snapshot: dict[str, Any], parts: list[str], nodes: dict[str, dict[str, Any]],
                        links: dict[tuple[str, str], dict[str, Any]], clusters: list[dict[str, Any]], progress) -> dict[str, Any]:
    """Junta ao grafo o polo da relação: termos de ponte ligados às duas raízes, ligações cruzadas entre as
    vizinhanças dos conceitos (pela coocorrência nos parágrafos conjuntos) e temas próprios da relação."""
    st = snapshot.get("settings") or {}
    res = snapshot.get("result") or {}
    model, effort = role_model(st, "grafo")
    paras, ranked = rel["paras"], rel["ranked"]
    roots = [_key(norm(p)) for p in parts]
    label = " e ".join(parts)
    sense = "\n".join(f"{(x.get('glossary') or {}).get('context') or ''}" for x in res.get("parts") or []).strip()
    progress("Selecionando os termos de ponte entre os conceitos…")
    noise: set[str] = set()
    probs = relevant_terms(label, [{"term": c["term"]} for c in ranked[:45]], sense=sense)
    if probs:
        noise = {t for t, p in probs.items() if p < TERM_MIN}
    pool_ranked = [c for c in ranked if c["term"] not in noise]

    def known(k: str) -> str | None:
        """Nó já existente (pelo id ou por algum apelido)."""
        if k in nodes:
            return k
        for nid, n in nodes.items():
            if any(_key(norm(a)) == k for a in n.get("aliases") or []):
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
    pool = [_keystr(p["text"]) for p in paras]
    forms = {k: [k] + [_key(norm(a)) for a in n.get("aliases") or []] for k, n in nodes.items()}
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
        theme_clusters, descr = _themes(f"{label} (a relação entre os conceitos)", new_nodes, model, effort,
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


def _build_multi(snapshot: dict[str, Any], parts: list[str], progress, wide: bool) -> dict[str, Any]:
    """«Paradireito e Cosmoética»: monta o grafo de cada conceito (cada um com a sua raiz) e os funde. Os nós
    comuns aos dois ficam uma vez só, ligando as duas vizinhanças, e as raízes ganham uma ligação entre si."""
    t0 = time.perf_counter()
    res = snapshot.get("result") or {}
    by_part = {p.get("term"): p for p in res.get("parts") or []}

    def one(part: str) -> dict[str, Any]:
        own = by_part.get(part) or {}
        sub = {**snapshot, "term": part,
               "result": {**res, "multi": None, "definologia": own.get("definologia"), "glossary": own.get("glossary"),
                          "sense": own.get("sense")}}
        return build_graph(sub, lambda msg: progress(f"{part}: {msg}"), None, wide)

    with ms.ContextPool(max_workers=len(parts) + 1) as ex:
        rel_future = ex.submit(_relation_prepare, snapshot, parts, wide, progress)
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
        rel_meta = _relation_integrate(relation, snapshot, parts, nodes, links, clusters, progress)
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


THEMES_SYSTEM = """Você é terminólogo especialista na Conscienciologia (obra de Waldo Vieira).
Recebe o TERMO CENTRAL e a lista de TERMOS RELACIONADOS levantados no corpus (com trecho de contexto quando houver).
Proponha 3 a 6 TEMAS coesos e mutuamente distintos que, juntos, cubram todos os termos: nome curto (1–3 palavras),
esclarecedor do ponto de vista conscienciológico (ex.: "Modalidades", "Especialidades", "Agentes evolutivos",
"Fenômenos", "Atributos", "Contrapontos"), e descrição de 1 frase. Não liste os termos."""

THEMES_SCHEMA = {
    "type": "object",
    "properties": {
        "temas": {"type": "array", "items": {
            "type": "object",
            "properties": {"nome": {"type": "string"}, "descricao": {"type": "string"}},
            "required": ["nome", "descricao"], "additionalProperties": False}},
    },
    "required": ["temas"],
    "additionalProperties": False,
}

DESCRIBE_CHUNK = 8  # termos por chamada de descrição (as chamadas correm em paralelo)


SYNONYMS_OFF = "Grafo: verificação de sinônimos indisponível — o mesmo conceito pode aparecer em dois nós."


def _themes(term: str, nodes: list[dict[str, Any]], model: str, effort: str, warn=lambda _msg: None, sense: str = ""):
    """Temas e descrições ao mesmo tempo. Temas: o LLM só nomeia (saída curta, sem acervo) e a
    Decisions API põe cada termo no seu tema (~0,5 s). Descrições: lotes paralelos, pelos trechos do corpus."""
    copies = [dict(n) for n in nodes]  # _describe escreve em `description`
    with ms.ContextPool(max_workers=1 + math.ceil(len(copies) / DESCRIBE_CHUNK)) as ex:
        described = [ex.submit(_describe, term, copies[i:i + DESCRIBE_CHUNK], model, effort, warn, sense)
                     for i in range(0, len(copies), DESCRIBE_CHUNK)]
        clusters, assigned = _assign_themes(term, nodes, model, effort, warn, sense)
        for f in described:
            f.result()
    descr = {c["id"]: {"cluster": assigned[c["id"]], "description": c.get("description") or ""}
             for c in copies if c["id"] in assigned}
    return clusters, descr


def _assign_themes(term: str, nodes: list[dict[str, Any]], model: str, effort: str, warn=lambda _msg: None,
                   sense: str = ""):
    fallback_names = {"família": "Família do termo", "locução": "Locuções", "ênfase": "Conceitos destacados",
                      "semântico": "Vizinhança semântica"}
    try:
        lines = [f"- {n['label']}" + (f" — «{n['snippet']}»" if n.get("snippet") else "") for n in nodes]
        raw = ms.llm(THEMES_SYSTEM, f"TERMO CENTRAL: {term}\n\n" + sense_block(term, sense)  # 1.4.230: com o sentido
                     + "TERMOS RELACIONADOS:\n" + "\n".join(lines),
                     model=model, effort=effort, verbosity="low", rag=False, response_schema=THEMES_SCHEMA)
        themes = [t for t in json.loads(raw).get("temas") or [] if str(t.get("nome") or "").strip()]
        names = list(dict.fromkeys(t["nome"].strip() for t in themes))
        clusters = [{"id": i, "name": name, "description": next(
            (t["descricao"].strip() for t in themes if t["nome"].strip() == name), "")} for i, name in enumerate(names)]
        if len(clusters) >= 2:
            legend = "; ".join(f"{c['name']} ({c['description']})" for c in clusters)
            questions = [{
                "type": "choice",
                "name": f"t{i}",
                "instructions": f"Em qual tema se encaixa melhor o termo «{n['label']}»"
                                + (f" (contexto: «{plain(n['snippet'])[:200]}»)" if n.get("snippet") else "") + "?",
                "choices": [{"value": c["name"], "description": c["description"]} for c in clusters],
            } for i, n in enumerate(nodes)]
            answers = ms.decide(f"Mapa conceitual da Conscienciologia em torno do termo «{term}». Temas: {legend}",
                                questions)
            index = {c["name"]: c["id"] for c in clusters}
            # recusa (sem resposta) → primeiro tema; a cor ainda vem do grupo mais provável
            assigned = {n["id"]: index.get(a.get("choice"), 0) for n, a in zip(nodes, answers)}
            return clusters, assigned
    except Exception:  # noqa: BLE001
        log.warning("Temas do grafo indisponíveis; usando tipos como grupos.", exc_info=True)
    warn("Grafo: temas indisponíveis — os termos foram agrupados por tipo (família, locução, destaque).")
    kinds = sorted({n.get("kind") or "ênfase" for n in nodes})
    clusters = [{"id": i, "name": fallback_names.get(k, k), "description": ""} for i, k in enumerate(kinds)]
    idx = {k: i for i, k in enumerate(kinds)}
    return clusters, {n["id"]: idx[n.get("kind") or "ênfase"] for n in nodes}


# Tipo de cada ligação: o que o termo de destino é em relação ao de origem (lido como «destino é <rótulo> origem»).
RELATIONS = [
    ("espécie", "é um tipo, modalidade ou caso particular de"),
    ("gênero", "é o todo ou categoria mais ampla que abrange"),
    ("parte", "é parte, componente ou etapa de"),
    ("causa", "causa, gera ou favorece"),
    ("efeito", "é consequência ou resultado de"),
    ("instrumento", "é meio, técnica ou recurso para"),
    ("agente", "é quem pratica, vive ou sofre"),
    ("atributo", "é qualidade, traço ou condição de"),
    ("contraponto", "se opõe a, ou é o antagonista de"),
    ("afinidade", "é tema afim, que aparece junto, sem relação mais específica com"),
]
RELATIONS_OFF = "Grafo: tipos de ligação indisponíveis — as ligações aparecem sem nome."
CONCEPTS_OFF = "Grafo: filtro de conceitos indisponível — os conceitos do Thesaurus ficaram de fora."
EVIDENCE_MAX = 420  # caracteres do trecho que justifica o tipo da ligação


def _has(ks: str, forms: list[str]) -> bool:
    return any(f" {f} " in ks for f in forms)


def _evidence(fa: list[str], fb: list[str], pool_paras: list[tuple[dict[str, Any], str]]) -> dict[str, Any] | None:
    """Trecho em que os dois termos aparecem juntos: a frase que tem os dois ou, sem ela, as duas frases mais próximas
    (uma de cada) do primeiro parágrafo com ambos."""
    fallback = None
    for p, ks in pool_paras:
        if not (_has(ks, fa) and _has(ks, fb)):
            continue
        sents = [s.strip() for s in _SENT.split(plain(p["text"]).replace(" | ", ". ")) if s.strip()]
        keyed = [_keystr(s) for s in sents]
        for s, sk in zip(sents, keyed):
            if _has(sk, fa) and _has(sk, fb) and len(s) <= EVIDENCE_MAX:
                return {"text": s, "ref": p.get("ref")}
        if fallback is None:
            ia = [i for i, sk in enumerate(keyed) if _has(sk, fa)]
            ib = [i for i, sk in enumerate(keyed) if _has(sk, fb)]
            if ia and ib:
                i, j = min(((i, j) for i in ia for j in ib), key=lambda x: abs(x[0] - x[1]))
                a, b = sents[min(i, j)][:EVIDENCE_MAX // 2], sents[max(i, j)][:EVIDENCE_MAX // 2]
                fallback = {"text": a if i == j else f"{a} […] {b}", "ref": p.get("ref")}
    return fallback


# Mapeamento de `### Relações conceituais` do Dossiê → (tipo_grafo, inverter_direcao).
# Na UI, toda aresta é lida como «target <verbo> source». Quando `flip=True`, o termo-raiz é o sujeito (target)
# e o termo relacionado é o objeto (source); quando `flip=False`, o termo relacionado é o sujeito (target).
_DOSSIE_TO_GRAPH_REL: dict[str, tuple[str, bool]] = {
    "parte de": ("parte", True),          # raiz é parte de termo → target=raiz, source=termo
    "inclui": ("parte", False),           # raiz inclui termo → termo é parte de raiz
    "hiperônimo": ("gênero", False),      # termo é gênero de raiz
    "hipônimo": ("espécie", False),       # termo é espécie de raiz
    "causa": ("causa", False),            # termo é causa de raiz
    "efeito": ("efeito", False),          # termo é efeito de raiz
    "derivado conceitual": ("efeito", False),
    "veículo/instrumento": ("instrumento", False),
    "aplicação": ("instrumento", True),   # raiz é meio/aplicação para termo
    "pré-requisito": ("afinidade", False),
    "condição": ("afinidade", False),
}
_DOSSIE_REL_LINE = re.compile(r"^\s*[-*•]\s+\*\*(.+?):\*\*\s+\*\*([^*]+?)\*\*\s+[—–-]\s+(.+)$")


def dossie_relations(dossie_md: str) -> dict[str, tuple[str, str, str, bool]]:
    """Extrai de `### Relações conceituais` do Dossiê `{norm(termo): (termo, tipo_grafo, explicacao, flip)}`."""
    in_rel = False
    out: dict[str, tuple[str, str, str, bool]] = {}
    for line in (dossie_md or "").splitlines():
        s = line.strip()
        if s.startswith("### "):
            in_rel = "rela" in norm(s)
            continue
        if not in_rel:
            continue
        m = _DOSSIE_REL_LINE.match(line)
        if not m:
            continue
        termo, raw_type, expl = m.group(1).strip(), m.group(2).strip().lower(), m.group(3).strip()
        mapped = _DOSSIE_TO_GRAPH_REL.get(raw_type)
        if termo and mapped:
            out[norm(termo)] = (termo, mapped[0], expl, mapped[1])
    return out


def _name_relations(term: str, sense: str, links: list[dict[str, Any]], labels: dict[str, str],
                    forms: dict[str, list[str]], pool_paras: list[tuple[dict[str, Any], str]], warn=lambda _msg: None,
                    *, root_key: str = "", dossie: str = "") -> None:
    """Grava em cada ligação o tipo de relação (`relation`) e o trecho que o mostra (`evidence`), aproveitando as
    relações já tipadas pelo Dossiê (com orientação corrigida) quando disponíveis e consultando a Decisions API para as demais."""
    dossie_map = dossie_relations(dossie) if dossie else {}
    dossie_by_key = {_key(norm(v[0])): v for v in dossie_map.values()}
    asked: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for lk in links:
        a, b = lk["source"], lk["target"]
        other = b if a == root_key else (a if b == root_key else "")
        hit = None
        if other and dossie_map:
            hit = dossie_map.get(norm(labels.get(other, ""))) or dossie_by_key.get(other)
        ev = _evidence(forms[a], forms[b], pool_paras) if a in forms and b in forms else None
        if hit:
            _d_label, rel, expl, flip = hit
            lk["source"] = other if flip else root_key
            lk["target"] = root_key if flip else other
            lk["relation"] = rel
            lk["evidence"] = ev or {"text": expl, "ref": {"source": "Dossiê"}}
            continue
        if ev:
            asked.append((lk, ev))
    if not asked:
        return
    questions = []
    for i, (lk, ev) in enumerate(asked):
        a, b = labels[lk["source"]], labels[lk["target"]]
        questions.append({
            "type": "choice",
            "name": f"l{i}",
            "instructions": f"Pelo trecho do corpus, qual é a relação de «{b}» com «{a}»? Trecho: «{ev['text']}»",
            "choices": [{"value": v, "description": f"«{b}» {d} «{a}»"} for v, d in RELATIONS],
        })
    try:
        answers = ms.decide(sense_input(term, sense), questions)
    except Exception:  # noqa: BLE001
        log.warning("Tipos de ligação indisponíveis", exc_info=True)
        warn(RELATIONS_OFF)
        return
    valid = {v for v, _ in RELATIONS}
    for (lk, ev), ans in zip(asked, answers):
        if ans.get("choice") in valid:
            lk["relation"] = ans["choice"]
            lk["evidence"] = ev


DESCRIBE_SYSTEM = """Você é terminólogo especialista na Conscienciologia (obra de Waldo Vieira).
Recebe um TERMO DE ORIGEM e TERMOS VIZINHOS levantados no corpus (com trecho de contexto).
Para cada termo vizinho, escreva uma descrição de no máximo 18 palavras, no sentido técnico do corpus,
explicitando a relação com o termo de origem quando possível. Use os termos exatamente como recebidos.
O vizinho é OUTRO conceito, não outro nome do termo de origem: «A, ou seja, B», «A ou B» e «em A, ou mais
apropriadamente, em B» entre o termo e um veículo, uma faculdade ou um atributo são analogia, continência ou o lugar
em que algo ocorre; diga a relação (contém, abriga, é o veículo de, ocorre em…). Descreva o conceito sem narrar a fonte
(nada de «segundo o trecho», «o trecho não explicita»)."""

DESCRIBE_SCHEMA = {
    "type": "object",
    "properties": {"termos": {"type": "array", "items": {
        "type": "object",
        "properties": {"termo": {"type": "string"}, "descricao": {"type": "string"}},
        "required": ["termo", "descricao"], "additionalProperties": False}}},
    "required": ["termos"],
    "additionalProperties": False,
}


def _describe(origin: str, nodes: list[dict[str, Any]], model: str, effort: str, warn=lambda _msg: None,
              sense: str = "") -> None:
    """Preenche `description` dos nós com uma única chamada ao LLM (na falha, avisa por `warn`). 1.4.230: com o sentido
    do termo de origem; a descrição que faz do vizinho um nome do termo, ou narra a fonte (`flawed`), fica vazia."""
    if not nodes:
        return
    try:
        lines = [f"- {n['label']}" + (f" — «{n['snippet']}»" if n.get("snippet") else "") for n in nodes]
        user = f"TERMO DE ORIGEM: {origin}\n\n" + sense_block(origin, sense) + "TERMOS VIZINHOS:\n" + "\n".join(lines)
        raw = ms.llm(DESCRIBE_SYSTEM, user,
                     model=model, effort=effort, verbosity="low", response_schema=DESCRIBE_SCHEMA)  # sem vector store
        by_key = {_key(norm(n["label"])): n for n in nodes}
        for t in json.loads(raw).get("termos") or []:
            n = by_key.get(_key(norm(str(t.get("termo") or ""))))
            if n is not None:
                d = str(t.get("descricao") or "").strip()
                n["description"] = "" if flawed(d) else d
    except Exception:  # noqa: BLE001
        log.warning("Descrições indisponíveis", exc_info=True)
        warn("Grafo: descrições indisponíveis para parte dos termos.")


def expand_node(label: str, existing: list[str], sources: list[str] | None = None, *,
                model: str = "gpt-6-luna", effort: str = "low",
                existing_labels: dict[str, str] | None = None,
                canon: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Vizinhos de um nó (para expansão interativa), nos trechos da base canônica da pesquisa (`canon`; 1.4.198, ADR
    0001): o termo que não aparece nela volta sem vizinhos e com `outside`. Nós já existentes viram ligações."""
    if canon is not None:
        _CANON.set(canon)
    warnings = Warnings()
    totals = _Totals(sources or ())
    key = _key(norm(label))
    paras = _paragraphs(label, sources)
    ranked = _keep(label, _rank(label, paras, totals, TOTALS_TOP), warnings.add, limit=16)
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
        nodes.append({"id": s["key"], "label": s["term"], "level": 3, "kind": _kind(s["kinds"]),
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
    pool = [(p, _keystr(p["text"])) for p in paras]
    parallel((lambda: _describe(label, nodes, model, effort, warnings.add),),
             (lambda: _name_relations(label, "", links, labels, forms, pool, warnings.add),))
    if not paras:
        warnings.add(f"«{label}» não aparece na base canônica desta pesquisa: fora desta pesquisa.")
    return {"nodes": nodes, "links": links, "paragraphs": len(paras), "aliasesFor": aliases_for,
            "warnings": warnings.list(), **({"outside": True} if not paras else {})}


# ---------------------------------------------------------------------------
# Jobs de grafo (construção em segundo plano, com progresso)
# ---------------------------------------------------------------------------
GRAPH_JOBS: dict[str, dict[str, Any]] = {}
_lock = threading.Lock()


def start_graph_job(job_id: str, snapshot: dict[str, Any], on_done, wide: bool = False) -> dict[str, Any]:
    with _lock:
        cur = GRAPH_JOBS.get(job_id)
        if cur and cur["status"] == "running":
            return cur
        state = {"status": "running", "message": "Iniciando…", "error": None}
        GRAPH_JOBS[job_id] = state

    def run() -> None:
        try:
            graph = build_graph(snapshot, progress=lambda m: state.update(message=m), wide=wide)
            on_done(graph)
            state.update(status="done", message="Concluído")
        except Exception as exc:  # noqa: BLE001
            log.error("Grafo %s falhou", job_id, exc_info=True)
            state.update(status="error", error=str(exc)[:300])

    threading.Thread(target=run, daemon=True, name=f"graph-{job_id}").start()
    return state


def adopt_graph_job(job_id: str, future, on_done, fallback) -> dict[str, Any]:
    """Recolhe o grafo que o pipeline começou a construir durante a pesquisa: mostra "construindo"
    até ele ficar pronto e então o grava. Se a construção antecipada falhou, `fallback()` refaz."""
    with _lock:
        cur = GRAPH_JOBS.get(job_id)
        if cur and cur["status"] == "running":
            return cur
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
            state.update(status="done", message="Concluído")
        except Exception as exc:  # noqa: BLE001
            log.error("Grafo %s: falha ao gravar", job_id, exc_info=True)
            state.update(status="error", error=str(exc)[:300])

    threading.Thread(target=run, daemon=True, name=f"graph-adopt-{job_id}").start()
    return state

"""Extração, ranqueamento, conceitos do Thesaurus e primitivas da base canônica do Grafo Relacional."""
from __future__ import annotations

import contextvars
import functools
import logging
import threading
from collections import Counter
from typing import Any

from . import mainserver as ms
from . import mainserver_telemetria as telemetria
from .associations import MIN_DF, WORD, inflection_key, sentence_snippet, score_candidate
from .encyclopedia import ec_index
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
FEW_PARAGRAPHS = 60  # abaixo disso, o grafo nas obras selecionadas sai ralo: a interface oferece ampliar
CONCEPTS_OFF = "Grafo: filtro de conceitos indisponível — os conceitos do Thesaurus ficaram de fora."

# 1.4.198 (ADR 0001, rodada 5): o Grafo lê a base canônica gravada na pesquisa, não o corpus. Cada ponto de entrada
# (prepare_graph, build_graph, expand_node) põe aqui os trechos dela; as funções abaixo os filtram em vez de buscar.
CANON: contextvars.ContextVar[list[dict[str, Any]] | None] = contextvars.ContextVar("graph_canon", default=None)


def canon_paras(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    """Os trechos das bases canônicas gravadas na pesquisa (o conceito, cada conceito e a relação), sem repetir, no
    formato de `para_of_row`."""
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


class Totals:
    """Cache thread-safe das ocorrências de cada forma nas obras do grafo (contagens.py; 1.4.198: não no corpus
    inteiro)."""

    def __init__(self, sources: list[str] | tuple[str, ...] = ()) -> None:
        self._d: dict[str, int] = {}
        self._lock = threading.Lock()
        self.sources = tuple(sorted(sources))

    def get_many(self, forms: list[str]) -> dict[str, int]:
        from . import graph as _g

        missing = [f for f in forms if f not in self._d]
        if missing:
            for f, t in zip(missing, _g.ms.map_io(lambda f: _g.form_corpus_total(f, self.sources), missing)):
                with self._lock:
                    self._d[f] = t
        return {f: self._d.get(f, 0) for f in forms}


def para_of_row(r: dict[str, Any]) -> dict[str, Any]:
    md = r.get("metadata") or {}
    return {
        "id": r.get("id"), "text": str(r.get("text") or ""), "source": r.get("sourceLabel") or r.get("book"),
        # referência do trecho (obra, título, página) para citar no painel do nó
        "ref": {"sourceId": r.get("sourceId"), "source": r.get("sourceLabel") or r.get("book"),
                "title": str(r.get("title") or md.get("title") or ""),
                "page": str(r.get("page") or md.get("page") or "")},
    }


def term_paragraphs(term: str, source_ids: list[str] | None = None) -> list[dict[str, Any]]:
    """Os trechos da base canônica (o contexto do grafo) que trazem o termo, nas obras dadas (vazio: todas)."""
    from . import graph as _g

    pats = term_regexes(term)
    keep = set(source_ids or [])
    return [p for p in _g.CANON.get() or []
            if (not keep or (p.get("ref") or {}).get("sourceId") in keep) and contains_term(plain(p["text"]), pats)]


# Fragmentos verbais/colocações sintáticas que não devem virar nós de conceito quando classificados só como locução.
LOCUCAO_VERB_NOISE = frozenset({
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


def is_noisy_locucao(label: str, kinds_list: list[str]) -> bool:
    if node_kind(kinds_list) != "locução":
        return False
    return any(w in LOCUCAO_VERB_NOISE for w in norm(label).split())


def rank(term: str, paras: list[dict[str, Any]], totals: Totals, top: int, min_df: int = MIN_DF,
          concepts: bool = True) -> list[dict[str, Any]]:
    from . import graph as _g

    snippet_refs: dict[str, Any] = {}
    df, forms, kinds, snippets = _g.mine([p["text"] for p in paras], term, [p.get("ref") for p in paras], snippet_refs)
    pool = []
    for k, c in sorted(df.items(), key=lambda x: -x[1]):
        if c < min_df:
            continue
        label = forms[k].most_common(1)[0][0]
        if is_noisy_locucao(label, kinds[k]):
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
        ranked += _g.thesaurus_concepts(term, paras, {c["key"] for c in ranked}, min_df)
    ranked.sort(key=lambda x: -x["score"])
    return ranked


def concept_hits(text: str, th) -> dict[str, str]:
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


def thesaurus_concepts(term: str, paras: list[dict[str, Any]], skip: set[str], min_df: int = MIN_DF) -> list[dict[str, Any]]:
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
    own = set(inflection_key(norm(term)).split())
    df: Counter = Counter()
    first: dict[str, tuple[int, str]] = {}
    for i, p in enumerate(paras[:CONCEPT_PARAS]):
        for head, form in concept_hits(normalize_for_match(p["text"]), th).items():
            df[head] += 1
            first.setdefault(head, (i, form))
    out = []
    for head, c in df.items():
        if c < min_df:
            continue
        entry = th.terms.get(head) or {}
        label = entry.get("term") or head
        k = inflection_key(norm(label))
        # o próprio termo ou uma palavra dele («Credores» em «Livro dos Credores») não é vizinho
        if not k or k in skip or set(k.split()) <= own:
            continue
        docs = int(entry.get("docs") or 0)
        if docs > GENERIC_TOTAL:
            continue
        i, form = first[head]
        cand = score_candidate(k, label, c, docs, ["conceito"], sentence_snippet(paras[i]["text"], form))
        if not th.is_field_term(head):
            cand["score"] = round(cand["score"] * WEAK_CONCEPT, 3)
        cand["ref"] = paras[i].get("ref")
        out.append(cand)
    out.sort(key=lambda x: -x["score"])
    keys: set[str] = set()  # cabeças que são flexão uma da outra («Traíra», «Traíras»): fica a de maior pontuação
    return [c for c in out if not (c["key"] in keys or keys.add(c["key"]))][:CONCEPT_TOP]


def merge_nodes(nodes: dict[str, dict[str, Any]], links: dict[tuple[str, str], dict[str, Any]],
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


def keep_graph_terms(term: str, ranked: list[dict[str, Any]], warn, limit: int = 12, sense: str = "") -> list[dict[str, Any]]:
    """Filtro de ruído de um levantamento (anel 2 e expansão): os termos léxicos pela pergunta de termo técnico (os
    primeiros `limit`), os conceitos pela de ideia ligada ao termo; conceito não verificado sai. `sense`: o assunto
    do grafo, para o vizinho de «Diário» ser o diário da tenepes e não qualquer diário."""
    from . import graph as _g

    lexical = [c for c in ranked if node_kind(c["kinds"]) != "conceito"]
    concepts = [c for c in ranked if node_kind(c["kinds"]) == "conceito"][:RING2_CONCEPTS]
    kept, crel = _g.parallel((lambda: _g.keep_relevant(term, lexical, limit=limit, warn=warn, sense=sense),),
                             (lambda: _g.concept_terms(term, concepts, sense=sense),))
    if crel is None and concepts:
        warn(CONCEPTS_OFF)
    kept = kept + [c for c in concepts if (crel or {}).get(c["term"], 0) >= CONCEPT_MIN]
    kept.sort(key=lambda x: -x["score"])
    return kept


def thesaurus_docs():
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


def node_kind(kinds: list[str]) -> str:
    return next((k for k in ("família", "ênfase", "locução", "conceito") if k in kinds), "locução")


def keystr(text: str) -> str:
    """O parágrafo como chaves de palavra, para achar os nós. A palavra com hífen vale inteira e por partes:
    «recéxis-recin» conta para o nó «recéxis-recin» e também para «recéxis» e «recin» (antes, para nenhum dos dois)."""
    keys = []
    for w in WORD.findall(plain(text)):
        keys.append(inflection_key(norm(w)))
        if "-" in w:
            keys.extend(inflection_key(norm(p)) for p in w.split("-") if len(p) > 1)
    return " " + " ".join(keys) + " "


def graph_scope(sources: list[str], wide: bool = False) -> list[str]:
    """Obras de onde o grafo tira os parágrafos: as selecionadas (1.4.198: sem o «corpus inteiro»; `wide` é ignorado,
    para pesquisas e chamadas antigas)."""
    return list(sources or [])


metering: contextvars.ContextVar[bool] = contextvars.ContextVar("graph_metering", default=False)


def metered(fn):
    """Mede o que `fn` gasta (LLM e Decisions API) e o devolve no dict, em `usage`: o custo do grafo, que o Relatório
    soma ao da pesquisa. Dentro de outra medição (build_graph chama prepare_graph), as chamadas ficam na de fora; o
    `usage` de um `prepared` já medido (a fase 1, antecipada durante a pesquisa) é somado."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        if metering.get():
            return fn(*args, **kwargs)
        trace: list[dict[str, Any]] = []
        decisions: list[dict[str, Any]] = []

        def run():
            metering.set(True)
            ms.track_llm(trace)
            ms.track_decisions(decisions)
            return fn(*args, **kwargs)

        out = contextvars.copy_context().run(run)
        if isinstance(out, dict):
            before = (kwargs.get("prepared") or {}).get("usage") or {}
            decisions = telemetria.snapshot_decisions(decisions)
            dec = telemetria.decisions_usage(decisions)
            for k, v in (before.get("decisions") or {}).items():
                dec[k] = dec.get(k, 0) + int(v or 0)
            from .usage import attempt_ids

            trace = list(trace)
            out["usage"] = {"trace": [*(before.get("trace") or []), *trace], "decisions": dec,
                            "attemptIds": sorted(set(before.get("attemptIds") or []) | set(attempt_ids(trace, decisions)))}
        return out
    return wrapper


def term_verbetes(term: str, root_paras: list[dict[str, Any]], scope: list[str]) -> list[dict[str, Any]]:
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

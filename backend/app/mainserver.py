"""Cliente fino para o MainServer — toda busca no corpus e toda chamada de LLM passam por aqui.

Nada é reimplementado localmente: léxica, semântica, glossário, etimologia e LLM
são serviços prontos do MainServer (ver D:\\APPS\\SIMPLE\\MainServer\\docs\\ROUTES.md).
"""
from __future__ import annotations

import base64
import contextlib
import contextvars
import hashlib
import json
import logging
import re
import sqlite3
import threading
import time
from collections import deque
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from concurrent.futures import TimeoutError as FuturesTimeout
from pathlib import Path
from typing import Any, Callable, Literal, TypeVar

import numpy as np
import requests
from requests.adapters import HTTPAdapter

from .config import (DECISIONS_MAX_CONCURRENT, HTTP_TIMEOUT, LLM_CACHE_DIR, LLM_CACHE_TTL_DAYS, LLM_MAX_CONCURRENT,
                     LLM_TIMEOUT, MAINSERVER_URL, VECTOR_STORE_ID, VECTOR_STORE_LABEL)
from .encyclopedia import EC, EC_AUTHORS, EC_WV, in_division

_session = requests.Session()
# Várias etapas consultam o MainServer em paralelo (até ~20 threads): pool maior evita reabrir conexões.
_session.mount("http://", HTTPAdapter(pool_connections=4, pool_maxsize=32))
_session.mount("https://", HTTPAdapter(pool_connections=4, pool_maxsize=32))
_APP_HEADERS = {"X-App": "deepresearch"}


class MainServerError(RuntimeError):
    pass


class ContextPool(ThreadPoolExecutor):
    """ThreadPoolExecutor que leva o contexto de quem submete (o registro da Decisions da pesquisa) às threads."""

    def submit(self, fn: Callable[..., Any], /, *args: Any, **kwargs: Any) -> Future:
        return super().submit(contextvars.copy_context().run, fn, *args, **kwargs)


# Chamadas à Decisions da pesquisa em andamento (espera e tempo da OpenAI): o Relatório mede as travadas.
_decisions_log: contextvars.ContextVar[list[dict[str, Any]] | None] = contextvars.ContextVar("decisions_log", default=None)


def track_decisions(log_list: list[dict[str, Any]]) -> None:
    """Passa a registrar em `log_list` as chamadas à Decisions feitas neste contexto (e nas ContextPool dele)."""
    _decisions_log.set(log_list)


def decisions_summary(calls: list[dict[str, Any]]) -> dict[str, Any]:
    """Resumo para o Relatório: chamadas, espera somada e maior, tempo da OpenAI, quantas passaram de 4 s e
    quantas respostas vieram do cache (perguntas: total e reaproveitadas)."""
    return {
        "calls": sum(1 for c in calls if c.get("asked", 1)),  # as respondidas só pelo cache não chamaram a OpenAI
        "waitMs": sum(c["ms"] for c in calls),
        "maxMs": max((c["ms"] for c in calls), default=0),
        "openaiMs": sum(c["openaiMs"] for c in calls),
        "slow": sum(1 for c in calls if c["ms"] > SLOW_DECISIONS * 1000),
        "questions": sum(c.get("n") or 0 for c in calls),
        "cached": sum(c.get("cached") or 0 for c in calls),
    }


# Cache das respostas da Decisions: o mesmo Ajuste «Respostas em cache» (llmCache) do LLM. A pesquisa marca o modo no
# seu contexto (as ContextPool herdam); fora dela (porteira, grafo avulso) vale "use".
_decisions_cache: contextvars.ContextVar[str] = contextvars.ContextVar("decisions_cache", default="use")


def cache_decisions(mode: str) -> None:
    """"use" reaproveita e grava; "refresh" pede de novo e regrava; "off" nem lê nem grava."""
    _decisions_cache.set(mode)


def decisions_usage(calls: list[dict[str, Any]]) -> dict[str, int]:
    """Tokens de entrada pagos à Decisions (a saída não é cobrada), somadas as cópias do hedging."""
    out = {"calls": 0, "inputTokens": 0, "cachedTokens": 0, "cacheWriteTokens": 0}
    for c in calls:
        t = c.get("tokens") or {}
        out["calls"] += int(t.get("paid") or 0)
        for k in ("inputTokens", "cachedTokens", "cacheWriteTokens"):
            out[k] += int(t.get(k) or 0)
    return out


# `trace` das chamadas ao LLM feitas sem um explícito (o grafo mede assim o próprio custo; ver graph.metered)
_llm_trace: contextvars.ContextVar[Any] = contextvars.ContextVar("llm_trace", default=None)

# Verificação cooperativa de cancelamento: propagada via ContextPool aos lotes da Decisions e chamadas ao LLM.
_cancel_check: contextvars.ContextVar[Callable[[], None] | None] = contextvars.ContextVar("cancel_check", default=None)


def set_cancel_check(fn: Callable[[], None] | None) -> None:
    """Registra função (ex.: `job.check`) que levanta Cancelled caso a pesquisa seja interrompida."""
    _cancel_check.set(fn)


def check_cancelled() -> None:
    fn = _cancel_check.get()
    if fn is not None:
        fn()


_tel_lock = threading.Lock()
_telemetry: dict[str, Any] = {
    "decisionsCalls": 0,
    "decisionsCacheHits": 0,
    "decisionsCacheMisses": 0,
    "decisionsHedges": 0,
    "decisionsInFlight": 0,
    "decisionsLatenciesMs": deque(maxlen=100),
    "llmCalls": 0,
    "llmCacheHits": 0,
    "llmHedges": 0,
    "llmInFlight": 0,
    "llmLatenciesMs": deque(maxlen=100),
}


def _pct(values: deque[int], p: float) -> int:
    if not values:
        return 0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((len(s) - 1) * p))))
    return s[idx]


def telemetry_snapshot() -> dict[str, Any]:
    """Snapshot de telemetria operacional do cliente MainServer (latências, filas e uso de cache)."""
    with _tel_lock:
        d_lat = deque(_telemetry["decisionsLatenciesMs"])
        l_lat = deque(_telemetry["llmLatenciesMs"])
        return {
            "decisions": {
                "calls": _telemetry["decisionsCalls"],
                "cacheHits": _telemetry["decisionsCacheHits"],
                "cacheMisses": _telemetry["decisionsCacheMisses"],
                "hedges": _telemetry["decisionsHedges"],
                "inFlight": _telemetry["decisionsInFlight"],
                "maxConcurrent": DECISIONS_MAX_CONCURRENT,
                "p50Ms": _pct(d_lat, 0.50),
                "p95Ms": _pct(d_lat, 0.95),
            },
            "llm": {
                "calls": _telemetry["llmCalls"],
                "cacheHits": _telemetry["llmCacheHits"],
                "hedges": _telemetry["llmHedges"],
                "inFlight": _telemetry["llmInFlight"],
                "maxConcurrent": LLM_MAX_CONCURRENT,
                "p50Ms": _pct(l_lat, 0.50),
                "p95Ms": _pct(l_lat, 0.95),
            },
        }


def track_llm(trace: Any) -> None:
    """Passa a registrar em `trace` as chamadas ao LLM deste contexto (e das ContextPool dele) que não trazem o seu."""
    _llm_trace.set(trace)


# Onde as contas próprias (LocalTrace: a ficha, os lotes dos blocos, a síntese dos cards) também entram: o `trace` da
# pesquisa, para o custo dela no Relatório (até a 1.5.049 ficavam só nas estatísticas de cada uma)
_llm_sink: contextvars.ContextVar[Any] = contextvars.ContextVar("llm_sink", default=None)


def sink_llm(trace: Any) -> None:
    """As LocalTrace criadas neste contexto (e nas ContextPool dele) copiam cada chamada para `trace`."""
    _llm_sink.set(trace)


class LocalTrace(list):
    """A conta própria de um passo (para as estatísticas dele) que também entra na da pesquisa, com a etapa."""

    def __init__(self, step: str) -> None:
        super().__init__()
        self.step, self.sink = step, _llm_sink.get()

    def append(self, item: dict[str, Any]) -> None:
        super().append(item)
        if self.sink is not None:
            self.sink.append({**item, "step": self.step})


def decisions_log() -> list[dict[str, Any]] | None:
    """O registro da Decisions deste contexto (o da pesquisa, se houver)."""
    return _decisions_log.get()


def _usage(data: dict[str, Any]) -> dict[str, int]:
    """Tokens pagos de uma resposta: `inputTokens` já inclui os lidos do cache do prompt e os escritos nele
    (`cacheWrite12hTokens`, a parte com retenção de 12 h, custa o dobro); `webSearches` e `fileSearches`, as chamadas
    das ferramentas da OpenAI, cobradas à parte (na busca na web, só a ação «search»)."""
    u = data.get("usage") or {}
    d = u.get("input_tokens_details") or {}
    out = {"inputTokens": int(u.get("input_tokens") or 0), "cachedTokens": int(d.get("cached_tokens") or 0),
           "cacheWriteTokens": int(d.get("cache_write_tokens") or 0), "outputTokens": int(u.get("output_tokens") or 0)}
    w12 = int((d.get("cache_write_tokens_details") or {}).get("ttl_12h_tokens") or 0)
    if w12:
        out["cacheWrite12hTokens"] = w12
    items = [i for i in ((data.get("raw") or {}).get("output") or []) if isinstance(i, dict)]
    web = sum(1 for i in items if i.get("type") == "web_search_call"
              and str((i.get("action") or {}).get("type") or "search") == "search")
    files = sum(1 for i in items if i.get("type") == "file_search_call")
    if web:
        out["webSearches"] = web
    if files:
        out["fileSearches"] = files
    return out


log = logging.getLogger("deepresearch.mainserver")
T = TypeVar("T")

# Chamada em duplicata (hedging) contra os picos de latência da OpenAI: a mesma resposta costuma vir
# em 6–15 s, mas às vezes leva 80–100 s (fila do lado de lá). Se a primeira passa do tempo normal,
# dispara-se uma segunda e fica a que chegar antes; só as chamadas lentas custam em dobro.
# Na Decisions a segunda vai em duas metades, mas um pico costuma prender todas as chamadas do momento
# (~21 s cada): para o que não pode esperar, o que limita a espera é o prazo curto (`DECISIONS_FAST`).
HEDGE_DECISIONS_AFTER = 6.0   # Decisions: calibrado empiricamente (p95 medido ~572 ms; 6 s = >10x p95 sem falsos hedges)
DECISIONS_FAST = 8.0          # prazo curto (notas do funil e sentido pelo corpus): no pico, seguem sem as notas
DECISIONS_MAX = 250           # perguntas por chamada (reduz payload e latência de cauda por lote)
DECISIONS_MODEL = "gpt-6-luna"  # o da Decisions no MainServer (preço da entrada no Relatório)
SLOW_DECISIONS = 4.0          # o Relatório conta como lenta a chamada que passa disto
HEDGE_LLM_AFTER = 35.0        # seções, temas, descrições: normal p50 ~14.5 s / p95 ~40.7 s; protege caudas lentas
# ContextPool: a chamada leva o contexto da pesquisa (cancelamento, registro da Decisions); com o pool comum, o
# `check_cancelled()` dentro dela não via a pesquisa, e a chamada de uma pesquisa cancelada rodava e era paga (1.5.030)
_hedge_pool = ContextPool(max_workers=32, thread_name_prefix="hedge")
_decisions_slots = threading.BoundedSemaphore(DECISIONS_MAX_CONCURRENT)
_decide_pool = ContextPool(max_workers=max(12, DECISIONS_MAX_CONCURRENT), thread_name_prefix="decide")
_decide_half_pool = ContextPool(max_workers=16, thread_name_prefix="decide-half")
_io_pool = ContextPool(max_workers=12, thread_name_prefix="io-leaf")


def map_io(fn: Callable[[Any], T], items: Any) -> list[T]:
    """Executa chamadas I/O folha em paralelo no pool global compartilhado (sem criar pools efêmeros por chamada)."""
    seq = list(items)
    if not seq:
        return []
    if len(seq) == 1:
        return [fn(seq[0])]
    return list(_io_pool.map(fn, seq))


def _hedged(call: Callable[[], T], after: float | None, label: str, backup: Callable[[], T] | None = None,
            started: threading.Event | None = None) -> T:
    """Executa `call`; se não terminar em `after` s, dispara `backup` (ou uma cópia) e devolve a primeira que der
    certo. Erro antes do prazo propaga como antes (não é pico de latência).
    `started`: a chamada o marca ao conseguir a vaga no semáforo; o prazo conta dali (1.5.030: contava também a
    espera na fila, e sob carga a cópia ia para a mesma fila, as duas rodavam e as duas eram pagas)."""
    if not after:
        return call()
    first = _hedge_pool.submit(call)
    if started is not None:
        while not started.wait(0.25):
            if first.done():
                break
    try:
        return first.result(timeout=after)
    except FuturesTimeout:
        pass
    with _tel_lock:
        if label.startswith("Decisions"):
            _telemetry["decisionsHedges"] += 1
        elif label.startswith("LLM"):
            _telemetry["llmHedges"] += 1
    log.info("%s passou de %.0f s: segunda chamada em paralelo", label, after)
    pending = {first, _hedge_pool.submit(backup or call)}
    error: BaseException | None = None
    while pending:
        done, pending = wait(pending, return_when=FIRST_COMPLETED)
        for fut in done:
            if fut.exception() is None:
                return fut.result()
            error = fut.exception()
    assert error is not None
    raise error


def _url(path: str) -> str:
    return f"{MAINSERVER_URL}{path}"


def _check(res: requests.Response, what: str) -> Any:
    if not res.ok:
        try:
            detail = res.json().get("detail")
        except Exception:
            detail = res.text[:300]
        raise MainServerError(f"{what}: HTTP {res.status_code} — {detail}")
    return res.json()


def health() -> dict[str, Any]:
    return _check(_session.get(_url("/api/health"), timeout=5), "health")


def lexical_sources() -> list[dict[str, Any]]:
    data = _check(_session.get(_url("/api/lexical/sources"), timeout=HTTP_TIMEOUT), "fontes léxicas")
    sources = list(data.get("sources") or [])
    ids = {s.get("indexId") for s in sources}
    ec_src = next((s for s in sources if s.get("indexId") == EC), None)
    if ec_src:
        if EC_WV not in ids:
            sources.append({**ec_src, "indexId": EC_WV, "id": EC_WV,
                            "label": "Enciclopédia da Conscienciologia — Waldo Vieira"})
        if EC_AUTHORS not in ids:
            sources.append({**ec_src, "indexId": EC_AUTHORS, "id": EC_AUTHORS,
                            "label": "Enciclopédia da Conscienciologia — Demais autores"})
    return sources


def term_context(term: str, mode: str = "full", version: str = "active") -> dict[str, Any]:
    """Glossário/ontologia: sentido técnico rápido do termo no corpus (< 15 ms)."""
    return _check(
        _session.get(_url("/api/cons/termo_contexto"), params={"term": term, "mode": mode, "version": version}, timeout=HTTP_TIMEOUT),
        "contexto do termo",
    )


def occurrences(term: str, source_id: str, page_size: int, ordering: str = "bm25", whole: int = 0) -> dict[str, Any]:
    """Parágrafos completos que contêm o termo, numa fonte, com total e metadados. O MainServer devolve até 200 por
    página: acima disso, as páginas seguintes vêm pelo cursor, até `page_size` ou o fim. Se a obra tem até `whole`
    parágrafos com o termo, vêm todos. Para divisões virtuais da Enciclopédia (`ec_wv`/`ec_authors`), consulta `ec` e
    filtra pelo autor."""
    is_div = source_id in (EC_WV, EC_AUTHORS)
    actual_id = EC if is_div else source_id
    want = max(1, int(page_size), int(whole))
    req_page = 200 if is_div else min(200, want)
    payload = {"term": term, "sourceIds": [actual_id], "ordering": ordering, "pageSize": req_page}
    data = _check(
        _session.post(_url("/api/lexical/occurrences"), json=payload, timeout=HTTP_TIMEOUT),
        f"busca léxica em {source_id}",
    )
    if int(data.get("totalFound") or 0) > whole:
        want = max(1, int(page_size))
    raw_rows = list(data.get("results") or [])
    rows = [r for r in raw_rows if in_division(r, source_id)] if is_div else raw_rows
    seen_cursors: set[str] = set()
    cursor = str(data.get("nextCursor") or "")
    while len(rows) < want and cursor and raw_rows and cursor not in seen_cursors:
        seen_cursors.add(cursor)
        next_page = 200 if is_div else min(200, want - len(rows))
        payload = {**payload, "cursor": cursor, "pageSize": next_page}
        data = _check(
            _session.post(_url("/api/lexical/occurrences"), json=payload, timeout=HTTP_TIMEOUT),
            f"busca léxica em {source_id}",
        )
        raw_rows = list(data.get("results") or [])
        rows += [r for r in raw_rows if in_division(r, source_id)] if is_div else raw_rows
        cursor = str(data.get("nextCursor") or "")
    out = {**data, "results": rows[:want]}
    if is_div and not cursor:
        out["totalFound"] = len(rows)
    return out


def occurrences_forms(term: str, variants: list[str], page_size: int = 100, cursor: str = "",
                      source_ids: list[str] | None = None) -> dict[str, Any]:
    """Parágrafos (obras dadas; vazio = corpus inteiro, BM25) que contêm o termo ou qualquer uma das variantes."""
    payload = {"term": term, "variants": variants, "ordering": "bm25",
               "pageSize": max(1, min(200, page_size)), "cursor": cursor, "sourceIds": list(source_ids or [])}
    return _check(
        _session.post(_url("/api/lexical/occurrences"), json=payload, timeout=HTTP_TIMEOUT),
        f"busca léxica ({term})",
    )


def occurrences_ordered(term: str, variants: list[str], source_ids: list[str], page_size: int = 1,
                        ordering: str = "source_order") -> dict[str, Any]:
    """Parágrafos com o termo ou as variantes, na ordem da obra (o primeiro é o mais antigo nela), e o total."""
    payload = {"term": term, "variants": variants, "ordering": ordering, "pageSize": max(1, min(200, page_size)),
               "sourceIds": source_ids}
    return _check(
        _session.post(_url("/api/lexical/occurrences"), json=payload, timeout=HTTP_TIMEOUT),
        f"busca léxica ordenada ({term})",
    )


def occurrences_multi(term: str, source_ids: list[str], page_size: int = 200, ordering: str = "bm25") -> dict[str, Any]:
    """Uma única consulta em várias obras (lista vazia = corpus inteiro), ranqueada por BM25."""
    payload = {"term": term, "sourceIds": source_ids, "ordering": ordering, "pageSize": max(1, min(200, page_size))}
    return _check(
        _session.post(_url("/api/lexical/occurrences"), json=payload, timeout=HTTP_TIMEOUT),
        f"busca léxica ({term})",
    )


def boolean_search(query: str, source_id: str, limit: int) -> dict[str, Any]:
    """Busca booleana (& | ! "frase" curinga*) numa obra — o mecanismo de `/api/lexical/search`."""
    is_div = source_id in (EC_WV, EC_AUTHORS)
    actual_id = EC if is_div else source_id
    req_limit = max(int(limit), 200) if is_div else int(limit)
    data = _check(
        _session.post(_url("/api/lexical/search"), json={"book": actual_id, "term": query, "limit": req_limit},
                      timeout=HTTP_TIMEOUT),
        f"busca booleana em {source_id}",
    )
    results = []
    for row in data.get("results") or []:
        md = dict(row.get("data") or {})
        item = {
            "id": f"{source_id}:{row.get('row')}",
            "row": row.get("row"),
            "title": row.get("title") or md.get("title"),
            "page": md.get("page") or row.get("pagina"),
            "text": md.get("text") or row.get("text"),
            "score": 0,
            "metadata": md,
        }
        if is_div and not in_division(item, source_id):
            continue
        results.append(item)
    total = len(results) if is_div else int(data.get("totalFound") or 0)
    return {"totalFound": total, "results": results[:int(limit)]}


def paragraphs(source_id: str, after_id: int, limit: int) -> list[dict[str, Any]]:
    """Parágrafos de uma obra na ordem do corpus (id, paragraph, title, text), a partir do id seguinte a `after_id`."""
    data = _check(
        _session.get(_url("/api/lexical/paragraphs"), params={"sourceIds": source_id, "afterId": max(0, int(after_id)),
                                                               "limit": int(limit)}, timeout=HTTP_TIMEOUT),
        f"parágrafos de {source_id}",
    )
    return list(data.get("results") or [])


def occurrences_all(term: str, source_id: str, ordering: str = "bm25", max_items: int = 1000) -> dict[str, Any]:
    """Pagina pelo cursor até `max_items` resultados."""
    is_div = source_id in (EC_WV, EC_AUTHORS)
    actual_id = EC if is_div else source_id
    items: list[dict[str, Any]] = []
    cursor = ""
    seen_cursors: set[str] = set()
    total = 0
    while True:
        payload = {"term": term, "sourceIds": [actual_id], "ordering": ordering, "pageSize": 200, "cursor": cursor}
        data = _check(
            _session.post(_url("/api/lexical/occurrences"), json=payload, timeout=HTTP_TIMEOUT),
            f"busca léxica em {source_id}",
        )
        total = int(data.get("totalFound") or 0)
        raw_rows = list(data.get("results") or [])
        items.extend([r for r in raw_rows if in_division(r, source_id)] if is_div else raw_rows)
        next_cursor = str(data.get("nextCursor") or "")
        if not next_cursor or not raw_rows or next_cursor in seen_cursors or len(items) >= max_items:
            break
        seen_cursors.add(next_cursor)
        cursor = next_cursor
    return {"totalFound": len(items) if is_div and not cursor else total, "results": items[:max_items]}


def semantic_overview(
    term: str,
    limit: int,
    min_score: float,
    use_rag: bool = True,
    context_model: str | None = None,
    context_effort: str | None = None,
    source_ids: list[str] | None = None,
    exclude_lexical: bool = True,
    vector: np.ndarray | None = None,
) -> dict[str, Any]:
    """Com `vector` (ADR 0004, fase 2) a consulta não é vetorizada nem expandida no MainServer: o `term` só serve
    ao filtro léxico e ao reordenamento. Os resultados trazem `lexical_row` (o row da busca léxica)."""
    payload = {
        "term": term,
        "limit": int(limit),
        "minScore": float(min_score),
        "ignoreBaseCalibration": True,
        "excludeLexicalDuplicates": exclude_lexical,
        "useRagContext": use_rag,
        "vectorStoreIds": [VECTOR_STORE_ID] if use_rag else [],
        "sourceIds": list(source_ids or []),  # vazio = corpus inteiro
    }
    # Modelo/esforço da expansão da consulta (RAG) — o mesmo escolhido nos Ajustes.
    if context_model:
        payload["contextModel"] = context_model
    if context_effort:
        payload["contextEffort"] = context_effort
    if vector is not None:
        payload["vector"] = encode_vector(vector)
        payload["useRagContext"] = False
        payload["vectorStoreIds"] = []
    mode = _decisions_cache.get()
    cache_key = {"_kind": "semantic_overview", **payload}
    if mode == "use":
        hit = _json_cache_get(cache_key)
        if hit is not None:
            return hit
    out = _check(
        _session.post(_url("/api/semantic/overview"), json=payload, timeout=LLM_TIMEOUT + 60),
        "busca semântica",
    )
    if mode != "off":
        _json_cache_put(cache_key, out)
    return out


SEM_VECTORS_BATCH = 500  # o teto de `/api/semantic/vectors`
SEM_EMBED_BATCH = 64  # o teto de `/api/semantic/embed`


def _f16(b64: str) -> np.ndarray:
    return np.frombuffer(base64.b64decode(b64), dtype="<f2").astype(np.float32)


def vectors(items: list[tuple[str, int]], row_base: Literal["lexical", "semantic"] = "lexical"
            ) -> dict[tuple[str, int], np.ndarray | None]:
    """ADR 0004, fase 2: o vetor de cada parágrafo (obra, row) — a média normalizada dos seus pedaços no índice
    semântico, sem chamada à OpenAI. `row_base="lexical"`: os rows da busca léxica (o MainServer converte); os da
    semântica (`row` do resultado) com `"semantic"`. Parágrafo sem vetor → None. Cache local por parágrafo."""
    out: dict[tuple[str, int], np.ndarray | None] = {}
    mode = _decisions_cache.get()
    want: list[tuple[str, int]] = []
    for src, row in dict.fromkeys((str(s).lower(), int(r)) for s, r in items):
        hit = _json_cache_get({"_kind": "semantic_vector", "s": src, "r": row, "b": row_base}) if mode == "use" else None
        if hit is not None:
            out[(src, row)] = _f16(hit["v"]) if hit.get("v") else None
        else:
            want.append((src, row))
    for i in range(0, len(want), SEM_VECTORS_BATCH):
        part = want[i:i + SEM_VECTORS_BATCH]
        data = _check(
            _session.post(_url("/api/semantic/vectors"), timeout=HTTP_TIMEOUT, json={
                "items": [{"sourceId": s, "row": r} for s, r in part], "rowBase": row_base}),
            "vetores dos parágrafos",
        )
        for (src, row), got in zip(part, data.get("items") or []):
            v = got.get("vector")
            out[(src, row)] = _f16(v) if v else None
            if mode != "off" and (v or "sem vetor" in str(got.get("error") or "")):
                _json_cache_put({"_kind": "semantic_vector", "s": src, "r": row, "b": row_base}, {"v": v})
    return out


def embed(texts: list[str]) -> list[np.ndarray]:
    """ADR 0004, fase 2: o vetor de textos curtos (centro do conceito, frases de escopo) com o modelo do índice.
    Cache local por texto."""
    mode = _decisions_cache.get()
    got: dict[str, np.ndarray] = {}
    want: list[str] = []
    for t in dict.fromkeys(str(x).strip() for x in texts):
        hit = _json_cache_get({"_kind": "semantic_embed", "t": t}) if mode == "use" else None
        if hit is not None:
            got[t] = _f16(hit["v"])
        else:
            want.append(t)
    for i in range(0, len(want), SEM_EMBED_BATCH):
        part = want[i:i + SEM_EMBED_BATCH]
        data = _check(_session.post(_url("/api/semantic/embed"), json={"texts": part}, timeout=HTTP_TIMEOUT),
                      "vetores dos textos")
        for t, v in zip(part, data.get("vectors") or []):
            got[t] = _f16(v)
            if mode != "off":
                _json_cache_put({"_kind": "semantic_embed", "t": t}, {"v": v})
    return [got[str(x).strip()] for x in texts]


def encode_vector(vector: np.ndarray) -> str:
    """O vetor no formato que `semantic_overview(vector=…)` envia (base64 de float16)."""
    return base64.b64encode(np.asarray(vector, dtype="<f2").tobytes()).decode("ascii")


def verbete_full(title: str) -> dict[str, Any] | None:
    """Verbete completo da Enciclopédia (definição, frase enfática, Exemplologia…) pelo título exato."""
    data = _check(
        _session.post(_url("/api/lexical/verbetes/search"), json={"title": title, "limit": 5}, timeout=HTTP_TIMEOUT),
        f"verbete {title}",
    )
    rows = data.get("results") or []
    return next((x for x in rows if (x.get("title") or "").strip().lower() == title.strip().lower()), None)


def decide(input_text: str | list[dict[str, Any]], questions: list[dict[str, Any]], *, timeout: float = 30,
           cache_key: str | None = None) -> list[dict[str, Any]]:
    """OpenAI Decisions API via MainServer (`POST /api/decisions`): perguntas fechadas (predicado,
    escolha, escala) respondidas sem gerar texto — sem tokens de saída e com latência de ~1 s.
    Devolve `answers` na ordem das perguntas; recusas vêm como `{"type": "refusal"}`.
    Com `timeout=DECISIONS_FAST`, num pico desiste em ~10 s com erro (sem nova tentativa: a cópia do hedging
    faz esse papel), e quem chama segue sem as respostas.
    `input_text` pode ser uma lista de mensagens (`developer` com a parte fixa, `user` com o que varia) e `cache_key`
    vai como `prompt_cache_key`: a OpenAI guarda em cache a entrada a partir de 1.024 tokens (ADR 0004, fase 3)."""
    if not questions:
        return []
    check_cancelled()
    mode = _decisions_cache.get()
    model_before = _decisions_model()
    keys = [_decision_key(input_text, q, model_before) for q in questions] if mode != "off" else []
    kept = _dcache_get(keys) if mode == "use" else {}
    todo = [i for i in range(len(questions)) if not keys or keys[i] not in kept]
    ask = [questions[i] for i in todo]
    with _tel_lock:
        _telemetry["decisionsCacheHits"] += len(questions) - len(ask)
        _telemetry["decisionsCacheMisses"] += len(ask)
    chunks = [ask[i:i + DECISIONS_MAX] for i in range(0, len(ask), DECISIONS_MAX)]
    started = time.perf_counter()
    upstream: list[int] = []  # tempo de cada lote na OpenAI (durationMs do MainServer)
    # tokens pagos, inclusive os da cópia do hedging que perde a corrida (o registro guarda o mesmo dicionário)
    paid: dict[str, int] = {"paid": 0, "inputTokens": 0, "cachedTokens": 0, "cacheWriteTokens": 0}
    paid_lock = threading.Lock()

    def post(chunk: list[dict[str, Any]], started: threading.Event | None = None) -> dict[str, Any]:
        check_cancelled()
        t_http = time.perf_counter()
        with _decisions_slots:
            if started is not None:
                started.set()
            check_cancelled()
            with _tel_lock:
                _telemetry["decisionsCalls"] += 1
                _telemetry["decisionsInFlight"] += 1
            try:
                data = _check(
                    _session.post(
                        _url("/api/decisions"),
                        json={"input": input_text, "questions": chunk, "app": "deepresearch",
                              "timeout": timeout, "maxRetries": 0 if timeout <= DECISIONS_FAST else 1,
                              **({"promptCacheKey": cache_key} if cache_key else {})},
                        timeout=timeout + 5,
                    ),
                    "Decisions API",
                )
            finally:
                with _tel_lock:
                    _telemetry["decisionsInFlight"] -= 1
                    _telemetry["decisionsLatenciesMs"].append(round((time.perf_counter() - t_http) * 1000))
        _saw_model(data.get("model"))
        with paid_lock:
            paid["paid"] += 1
            for k, v in _usage(data).items():
                if k in paid:
                    paid[k] += v
        return data

    def halves(chunk: list[dict[str, Any]]) -> dict[str, Any]:
        """A cópia do hedging: o lote em duas chamadas menores, em paralelo (outra fila que não a travada)."""
        mid = len(chunk) // 2
        a, b = _decide_half_pool.map(post, (chunk[:mid], chunk[mid:]))
        return {"answers": (a.get("answers") or []) + (b.get("answers") or []),
                "durationMs": max(a.get("durationMs") or 0, b.get("durationMs") or 0)}

    def one(chunk: list[dict[str, Any]]) -> list[dict[str, Any]]:
        started = threading.Event()
        payload = _hedged(lambda: post(chunk, started), HEDGE_DECISIONS_AFTER, f"Decisions ({len(chunk)} perguntas)",
                          (lambda: halves(chunk)) if len(chunk) > 1 else None, started=started)
        if isinstance(payload.get("durationMs"), (int, float)):
            upstream.append(int(payload["durationMs"]))
        return payload.get("answers") or []

    failed: list[BaseException] = []

    def lot(chunk: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
        """Um lote, com uma nova tentativa se falhar (timeout, «inference unavailable»); None se falhar de novo: os
        outros lotes ficam (1.4.201: antes, um lote que falhava levava a nota da obra inteira)."""
        for attempt in (1, 2):
            try:
                return one(chunk)
            except Exception as exc:  # noqa: BLE001
                if attempt == 2:
                    with paid_lock:
                        failed.append(exc)
                    return None
                log.info("Decisions (%d perguntas) falhou; nova tentativa: %s", len(chunk), exc)
        return None

    if not chunks:
        got: list[list[dict[str, Any]] | None] = []
    elif len(chunks) == 1:
        got = [lot(chunks[0])]
    else:
        # lotes em paralelo (o funil manda centenas de perguntas de uma vez); a ordem das respostas se mantém
        got = list(_decide_pool.map(lot, chunks))
    if chunks and all(g is None for g in got):  # nenhum lote respondeu: quem chama segue sem as respostas
        raise failed[-1]
    if failed:
        log.warning("Decisions: %d de %d lotes sem resposta depois de nova tentativa; as perguntas deles ficam "
                    "como recusa", len(failed), len(chunks))
    # as respostas na ordem das perguntas (há quem leia pela posição): as novas, as guardadas e, se faltar, recusa
    by_pos: dict[int, dict[str, Any]] = {}
    for k, answers in enumerate(got):
        if answers is not None:
            by_pos.update(zip(todo[k * DECISIONS_MAX:(k + 1) * DECISIONS_MAX], answers))
    if keys and _decisions_model() != model_before:  # o MainServer trocou de modelo: grava com a chave nova
        keys = [_decision_key(input_text, q, _decisions_model()) for q in questions]
    out: list[dict[str, Any]] = []
    store: dict[str, dict[str, Any]] = {}
    for i, q in enumerate(questions):
        a = by_pos.get(i)
        if a is not None:
            if keys and _cacheable(a, q):
                store[keys[i]] = {k: v for k, v in a.items() if k != "name"}
        elif keys and keys[i] in kept:
            a = {**kept[keys[i]], "name": q.get("name")}
        else:
            a = {"type": "refusal", "name": q.get("name")}
        out.append(a)
    if store:
        _dcache_put(store)
    calls = _decisions_log.get()
    if calls is not None:  # espera de quem pediu (lotes em paralelo contam uma vez) e o maior tempo na OpenAI
        calls.append({"n": len(questions), "cached": len(questions) - len(ask), "asked": len(ask),
                      "ms": round((time.perf_counter() - started) * 1000),
                      "openaiMs": max(upstream, default=0), "tokens": paid})
    return out


# Cache das respostas da Decisions: uma linha por pergunta (entrada + pergunta, sem o nome, que é só a posição no
# lote), num SQLite ao lado do cache do LLM; um trecho já avaliado vale em qualquer lote. Mesma validade (dias): o que
# venceu é apagado ao abrir o arquivo. Uma conexão por thread (WAL: leituras em paralelo, sem trava global).
# O modelo da chave é o que o MainServer diz ter usado (a última resposta, guardada no próprio arquivo): se ele trocar
# de modelo, as respostas do anterior deixam de valer.
_dcache_local = threading.local()
_dcache_ready_lock = threading.Lock()
_dcache_ready: set[Any] = set()  # arquivos já preparados neste processo (tabelas, limpeza, modelo)
_dmodel: dict[Any, str] = {}  # arquivo → modelo da Decisions visto por último


def _dcache_path():
    return LLM_CACHE_DIR / "decisions.sqlite3"


def _decisions_model() -> str:
    path = _dcache_path()
    if path not in _dcache_ready:
        try:
            _dcache()
        except (sqlite3.Error, OSError):
            pass
    return _dmodel.get(path) or DECISIONS_MODEL


def _saw_model(model: Any) -> None:
    """Guarda o modelo que o MainServer informou, se mudou (vale para as chaves daqui em diante)."""
    if not model or model == _decisions_model():
        return
    log.warning("Decisions: o MainServer passou a usar %s; as respostas guardadas do modelo anterior não valem", model)
    _dmodel[_dcache_path()] = str(model)
    try:
        con = _dcache()
        with con:
            con.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('model', ?)", (str(model),))
    except (sqlite3.Error, OSError):
        log.warning("Cache da Decisions: falha ao gravar o modelo", exc_info=True)


def _decision_key(input_text: str | list[dict[str, Any]], q: dict[str, Any], model: str | None = None) -> str:
    src = {"model": model or _decisions_model(), "input": input_text, "q": {k: v for k, v in q.items() if k != "name"}}
    return hashlib.sha256(json.dumps(src, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _cacheable(a: Any, q: dict[str, Any]) -> bool:
    """Só a resposta certa daquela pergunta: nada de recusa, erro ou resposta fora de ordem."""
    return (isinstance(a, dict) and a.get("name") == q.get("name") and a.get("type") not in (None, "refusal", "error")
            and "error" not in a)


def _dcache() -> sqlite3.Connection:
    """A conexão desta thread com o arquivo do cache (aberto e preparado uma vez por processo)."""
    path = _dcache_path()
    con = getattr(_dcache_local, "con", None)
    if con is None or getattr(_dcache_local, "path", None) != path:
        path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(path, timeout=10)
        con.execute("PRAGMA journal_mode=WAL")
        _dcache_local.con, _dcache_local.path = con, path
    if path not in _dcache_ready:
        with _dcache_ready_lock:
            if path not in _dcache_ready:
                with con:
                    con.execute("CREATE TABLE IF NOT EXISTS answers (key TEXT PRIMARY KEY, answer TEXT NOT NULL, ts REAL NOT NULL)")
                    con.execute("CREATE TABLE IF NOT EXISTS llm_cache (key TEXT PRIMARY KEY, value TEXT NOT NULL, ts REAL NOT NULL)")
                    con.execute("CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT NOT NULL)")
                    cutoff = time.time() - LLM_CACHE_TTL_DAYS * 86400
                    con.execute("DELETE FROM answers WHERE ts < ?", (cutoff,))
                    con.execute("DELETE FROM llm_cache WHERE ts < ?", (cutoff,))
                row = con.execute("SELECT v FROM meta WHERE k = 'model'").fetchone()
                if row:
                    _dmodel[path] = row[0]
                _dcache_ready.add(path)
    return con


def _dcache_get(keys: list[str]) -> dict[str, dict[str, Any]]:
    if not keys:
        return {}
    oldest = time.time() - LLM_CACHE_TTL_DAYS * 86400
    out: dict[str, dict[str, Any]] = {}
    try:
        con = _dcache()
        uniq = list(dict.fromkeys(keys))
        for i in range(0, len(uniq), 500):  # limite de parâmetros do SQLite
            part = uniq[i:i + 500]
            rows = con.execute(f"SELECT key, answer FROM answers WHERE ts >= ? AND key IN ({','.join('?' * len(part))})",
                               [oldest, *part]).fetchall()
            out.update((k, json.loads(v)) for k, v in rows)
    except (sqlite3.Error, OSError, ValueError):  # cache é só economia: sem ele, pergunta-se tudo
        log.warning("Cache da Decisions: falha ao ler", exc_info=True)
        return {}
    return out


def _dcache_put(rows: dict[str, dict[str, Any]]) -> None:
    now = time.time()
    try:
        con = _dcache()
        with con:
            con.executemany("INSERT OR REPLACE INTO answers (key, answer, ts) VALUES (?, ?, ?)",
                            [(k, json.dumps(v, ensure_ascii=False), now) for k, v in rows.items()])
    except (sqlite3.Error, OSError):
        log.warning("Cache da Decisions: falha ao gravar", exc_info=True)


# Marcas de citação do LLM: 【…】 e a forma com caracteres privados (\ue200filecite\ue202turn0file5\ue201),
# que sem os caracteres invisíveis aparece como "fileciteturn0file5".
_CITATION_MARK = re.compile(
    r"【[^】]*】|\ue200[^\ue201]*\ue201?|[\ue200-\ue206]"
    r"|\(?file[ _-]?cite(?:turn\d+(?:file|search|view)\d+)+\)?",
    re.IGNORECASE,
)


# Teto de chamadas simultâneas ao LLM no backend inteiro (todas as pesquisas, grafos e porteira somados):
# várias pesquisas ao mesmo tempo não disparam centenas de chamadas de uma vez contra a OpenAI.
_llm_slots = threading.BoundedSemaphore(LLM_MAX_CONCURRENT)

# Cache em disco das respostas do LLM: a mesma pergunta (prompt, modelo, esforço, esquema) não é paga de novo.
# Prompts alterados mudam a chave sozinhos. "refresh" ignora o que está guardado e grava a resposta nova.
CacheMode = Literal["use", "refresh", "off"]


def _llm_cache_key(payload: dict[str, Any]) -> str:
    key_src = {k: v for k, v in payload.items() if k not in ("timeout", "app")}
    return hashlib.sha256(json.dumps(key_src, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _cache_path(payload: dict[str, Any]):
    key = _llm_cache_key(payload)
    return LLM_CACHE_DIR / key[:2] / f"{key}.json"


def _cache_get(payload: dict[str, Any]) -> dict[str, Any] | None:
    hit = _json_cache_get(payload)
    if hit is not None:
        return hit
    key = _llm_cache_key(payload)
    path = _cache_path(payload)
    try:
        if time.time() - path.stat().st_mtime > LLM_CACHE_TTL_DAYS * 86400:
            return None
        val = json.loads(path.read_text(encoding="utf-8"))
        try:
            con = _dcache()
            with con:
                con.execute("INSERT OR REPLACE INTO llm_cache (key, value, ts) VALUES (?, ?, ?)",
                            (key, json.dumps(val, ensure_ascii=False), path.stat().st_mtime))
        except (sqlite3.Error, OSError):
            pass
        return val
    except (OSError, ValueError):
        return None


def migrate_legacy_cache(root: Any = None) -> dict[str, int]:
    """1.5.034: passa de uma vez os .json soltos do cache antigo do LLM (`<2 letras>/<chave>.json`) para a tabela
    `llm_cache` e apaga os arquivos. A leitura sob demanda (`_cache_get`) só copiava o que era pedido de novo e nunca
    apagava: milhares de arquivos ficavam. O vencido é só apagado; o que a tabela já tem não é sobrescrito."""
    base = Path(root) if root is not None else LLM_CACHE_DIR
    out = {"moved": 0, "expired": 0, "failed": 0}
    if not base.is_dir():
        return out
    oldest = time.time() - LLM_CACHE_TTL_DAYS * 86400
    try:
        con = _dcache()
    except (sqlite3.Error, OSError):
        log.warning("Cache do LLM: migração dos .json adiada (banco indisponível)", exc_info=True)
        return out
    for path in base.glob("??/*.json"):
        try:
            mtime = path.stat().st_mtime
            if mtime < oldest:
                path.unlink()
                out["expired"] += 1
                continue
            val = json.loads(path.read_text(encoding="utf-8"))
            with con:
                con.execute("INSERT OR IGNORE INTO llm_cache (key, value, ts) VALUES (?, ?, ?)",
                            (path.stem, json.dumps(val, ensure_ascii=False), mtime))
            path.unlink()
            out["moved"] += 1
        except (OSError, ValueError, sqlite3.Error):
            out["failed"] += 1
    for d in base.glob("??"):
        with contextlib.suppress(OSError):
            d.rmdir()  # só as pastas que ficaram vazias
    if out["moved"] or out["expired"] or out["failed"]:
        log.info("Cache do LLM: %d .json passados ao SQLite, %d vencidos apagados, %d com falha",
                 out["moved"], out["expired"], out["failed"])
    return out


def _cache_put(payload: dict[str, Any], data: dict[str, Any]) -> None:
    val = {"content": data.get("content"), "model": data.get("model"),
           "effort": ((data.get("request") or {}).get("reasoning") or {}).get("effort")}
    _json_cache_put(payload, val)


def _json_cache_get(payload: dict[str, Any]) -> dict[str, Any] | None:
    key = _llm_cache_key(payload)
    oldest = time.time() - LLM_CACHE_TTL_DAYS * 86400
    try:
        con = _dcache()
        row = con.execute("SELECT value FROM llm_cache WHERE key = ? AND ts >= ?", (key, oldest)).fetchone()
        if row:
            return json.loads(row[0])
    except (sqlite3.Error, OSError, ValueError):
        pass
    return None


def _json_cache_put(payload: dict[str, Any], val: dict[str, Any]) -> None:
    key = _llm_cache_key(payload)
    try:
        con = _dcache()
        with con:
            con.execute("INSERT OR REPLACE INTO llm_cache (key, value, ts) VALUES (?, ?, ?)",
                        (key, json.dumps(val, ensure_ascii=False), time.time()))
    except (sqlite3.Error, OSError):  # cache é só economia: falha ao gravar não afeta a resposta
        log.warning("Cache do LLM: falha ao gravar", exc_info=True)


def llm(
    system: str,
    user: str,
    *,
    model: str,
    effort: str = "low",
    verbosity: str = "medium",
    rag: bool = False,
    vector_store: str | None = None,
    tools: list[dict[str, Any]] | None = None,
    max_output_tokens: int | None = None,
    response_schema: dict[str, Any] | None = None,
    trace: list[dict[str, Any]] | None = None,
    hedge_after: float | None = HEDGE_LLM_AFTER,
    cache: CacheMode = "use",
) -> str:
    """Chama o LLM do MainServer. Se `trace` for dado, anexa o modelo/esforço que o servidor
    efetivamente usou (pode diferir do pedido se houver política ou rebaixamento de cota), os tokens
    gastos e se a resposta veio do cache. Sem `trace`, vale o do contexto (track_llm), se houver."""
    if trace is None:
        trace = _llm_trace.get()
    t0 = time.perf_counter()
    keep = getattr(trace, "keep", None)  # o verso do card (auditoria): o pedido inteiro, guardado à parte
    if keep is not None:
        keep(system, user, model, effort)
    payload: dict[str, Any] = {
        "model": model,
        "systemPrompt": system,
        "messages": [{"role": "user", "content": user}],
        "reasoningEffort": effort,
        "verbosity": verbosity,
        "app": "deepresearch",
        "timeout": LLM_TIMEOUT,
    }
    if rag or vector_store:  # `vector_store`: um id (vs_…) ou rótulo explícito no lugar do padrão
        payload["vectorStores"] = [vector_store or VECTOR_STORE_LABEL]
        payload["vectorMaxResults"] = 8
    if tools:
        payload["tools"] = tools
        # sem cópia (hedging): com ferramenta a chamada demora por natureza (a busca na web leva 1–2 min) e a cópia
        # pagaria de novo os tokens e as buscas (Interdisciplinar, medido em 18/11: quase toda chamada passava dos 35 s)
        hedge_after = None
    if max_output_tokens:
        payload["maxOutputTokens"] = max_output_tokens
    if response_schema:
        payload["responseSchema"] = response_schema
        payload["responseSchemaName"] = "resposta"
    cached = _cache_get(payload) if cache == "use" else None
    if cached is not None and cached.get("content"):
        with _tel_lock:
            _telemetry["llmCacheHits"] += 1
        if trace is not None:
            trace.append({"requested": model, "model": cached.get("model") or model,
                          "effort": cached.get("effort") or effort, "downgraded": False,
                          "cached": True, "inputTokens": 0, "outputTokens": 0,
                          "ms": round((time.perf_counter() - t0) * 1000)})
        content = str(cached["content"])
        return _clean(content)

    started = threading.Event()  # a 1ª chamada conseguiu a vaga: daqui conta o prazo do hedging

    def call() -> dict[str, Any]:
        check_cancelled()
        with _llm_slots:
            started.set()
            check_cancelled()
            with _tel_lock:
                _telemetry["llmCalls"] += 1
                _telemetry["llmInFlight"] += 1
            try:
                data = _check(
                    _session.post(_url("/api/llm"), json=payload, headers=_APP_HEADERS, timeout=LLM_TIMEOUT + 30),
                    f"LLM ({model})",
                )
            finally:
                with _tel_lock:
                    _telemetry["llmInFlight"] -= 1
                    _telemetry["llmLatenciesMs"].append(round((time.perf_counter() - t0) * 1000))
        if trace is not None:  # toda resposta paga entra, inclusive a cópia do hedging que perde a corrida
            req = data.get("request") or {}
            trace.append({
                "requested": model,
                "model": data.get("model") or req.get("model") or model,
                "effort": (req.get("reasoning") or {}).get("effort") or effort,
                "downgraded": bool((data.get("rateLimit") or {}).get("modelDowngraded")),
                "cached": False,
                "ms": round((time.perf_counter() - t0) * 1000),
                **_usage(data),
            })
        return data

    check_cancelled()
    data = _hedged(call, hedge_after, f"LLM ({model})", started=started)
    downgraded = bool((data.get("rateLimit") or {}).get("modelDowngraded"))
    if cache != "off" and data.get("content") and not downgraded:  # resposta rebaixada não fica guardada
        _cache_put(payload, data)
    return _clean(data.get("content") or "")


def _clean(content: Any) -> str:
    """Tira as marcas de citação do file search que o modelo deixa no texto."""
    if not isinstance(content, str):
        content = str(content)
    cleaned = _CITATION_MARK.sub("", content)
    if cleaned != content:
        cleaned = re.sub(r"[ 	]{2,}", " ", cleaned).replace(" ,", ",").replace(" .", ".")
    return cleaned.strip()

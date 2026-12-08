"""Os caches do cliente do MainServer: as respostas da Decisions e do LLM, num SQLite em `LLM_CACHE_DIR`.

O cache é só economia: falha ao ler ou gravar vai ao log e a pergunta segue ao MainServer. O modo vem do Ajuste
«Respostas em cache» (`use`, `refresh`, `off`).
"""
from __future__ import annotations

import contextvars
import hashlib
import json
import logging
import sqlite3
import threading
import time
from typing import Any, Literal

from .config import DECISIONS_MODEL, LLM_CACHE_DIR, LLM_CACHE_TTL_DAYS

log = logging.getLogger("deepresearch.mainserver")

# Cache das respostas da Decisions: o mesmo Ajuste «Respostas em cache» (llmCache) do LLM. A pesquisa marca o modo no
# seu contexto (as ContextPool herdam); fora dela (porteira, grafo avulso) vale "use".
decisions_cache: contextvars.ContextVar[str] = contextvars.ContextVar("decisions_cache", default="use")


class DecisionsCacheScope:
    """Funciona tanto como chamada direta (`ms_cache.cache_decisions("use")`) quanto como context manager com `reset`."""

    def __init__(self, token: contextvars.Token[str]) -> None:
        self._token = token

    def __enter__(self) -> DecisionsCacheScope:
        return self

    def __exit__(self, *_: Any) -> None:
        decisions_cache.reset(self._token)


def normalize_mode(mode: str | bool) -> str:
    if isinstance(mode, bool):
        return "use" if mode else "refresh"
    m = str(mode or "use").strip().lower()
    return m if m in ("use", "refresh", "off") else "use"


def cache_decisions(mode: str | bool) -> DecisionsCacheScope:
    """"use" reaproveita e grava; "refresh" pede de novo e regrava; "off" nem lê nem grava."""
    return DecisionsCacheScope(decisions_cache.set(normalize_mode(mode)))


# Cache das respostas da Decisions: uma linha por pergunta (entrada + pergunta, sem o nome, que é só a posição no
# lote), num SQLite ao lado do cache do LLM; um trecho já avaliado vale em qualquer lote. Mesma validade (dias): o que
# venceu é apagado ao abrir o arquivo. Uma conexão por thread (WAL: leituras em paralelo, sem trava global).
# O modelo da chave é o que o MainServer diz ter usado (a última resposta, guardada no próprio arquivo): se ele trocar
# de modelo, as respostas do anterior deixam de valer.
_local = threading.local()
_ready_lock = threading.Lock()
_write_lock = threading.Lock()
ready: set[Any] = set()  # arquivos já preparados neste processo (tabelas, limpeza, modelo)
dmodel: dict[Any, str] = {}  # arquivo → modelo da Decisions visto por último


def dcache_path():
    return LLM_CACHE_DIR / "decisions.sqlite3"


def decisions_model() -> str:
    path = dcache_path()
    if path not in ready:
        try:
            connection()
        except (sqlite3.Error, OSError):
            pass
    return dmodel.get(path) or DECISIONS_MODEL


def saw_model(model: Any) -> None:
    """Guarda o modelo que o MainServer informou, se mudou (vale para as chaves daqui em diante)."""
    if not model or model == decisions_model():
        return
    log.warning("Decisions: o MainServer passou a usar %s; as respostas guardadas do modelo anterior não valem", model)
    dmodel[dcache_path()] = str(model)
    try:
        con = connection()
        with _write_lock, con:
            con.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('model', ?)", (str(model),))
    except (sqlite3.Error, OSError):
        log.warning("Cache da Decisions: falha ao gravar o modelo", exc_info=True)


def decision_key(input_text: str | list[dict[str, Any]], q: dict[str, Any], model: str | None = None) -> str:
    src = {"model": model or decisions_model(), "input": input_text, "q": {k: v for k, v in q.items() if k != "name"}}
    return hashlib.sha256(json.dumps(src, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def connection() -> sqlite3.Connection:
    """A conexão desta thread com o arquivo do cache (aberto e preparado uma vez por processo)."""
    path = dcache_path()
    con = getattr(_local, "con", None)
    if con is None or getattr(_local, "path", None) != path:
        path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(path, timeout=1.0)
        _local.con, _local.path = con, path
    if path not in ready:
        with _ready_lock:
            if path not in ready:
                con.execute("PRAGMA journal_mode=WAL")
                with _write_lock, con:
                    con.execute("CREATE TABLE IF NOT EXISTS answers (key TEXT PRIMARY KEY, answer TEXT NOT NULL, ts REAL NOT NULL)")
                    con.execute("CREATE TABLE IF NOT EXISTS llm_cache (key TEXT PRIMARY KEY, value TEXT NOT NULL, ts REAL NOT NULL)")
                    con.execute("CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT NOT NULL)")
                    cutoff = time.time() - LLM_CACHE_TTL_DAYS * 86400
                    con.execute("DELETE FROM answers WHERE ts < ?", (cutoff,))
                    con.execute("DELETE FROM llm_cache WHERE ts < ?", (cutoff,))
                row = con.execute("SELECT v FROM meta WHERE k = 'model'").fetchone()
                if row:
                    dmodel[path] = row[0]
                ready.add(path)
    return con


def decisions_get(keys: list[str]) -> dict[str, dict[str, Any]]:
    if not keys:
        return {}
    oldest = time.time() - LLM_CACHE_TTL_DAYS * 86400
    out: dict[str, dict[str, Any]] = {}
    try:
        con = connection()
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


def decisions_put(rows: dict[str, dict[str, Any]]) -> None:
    now = time.time()
    try:
        con = connection()
        with _write_lock, con:
            con.executemany("INSERT OR REPLACE INTO answers (key, answer, ts) VALUES (?, ?, ?)",
                            [(k, json.dumps(v, ensure_ascii=False), now) for k, v in rows.items()])
    except (sqlite3.Error, OSError):
        log.warning("Cache da Decisions: falha ao gravar", exc_info=True)


# Cache em disco das respostas do LLM: a mesma pergunta (prompt, modelo, esforço, esquema) não é paga de novo.
# Prompts alterados mudam a chave sozinhos. "refresh" ignora o que está guardado e grava a resposta nova.
CacheMode = Literal["use", "refresh", "off"]


def llm_cache_key(payload: dict[str, Any]) -> str:
    key_src = {k: v for k, v in payload.items() if k not in ("timeout", "app", "promptCacheKey")}
    return hashlib.sha256(json.dumps(key_src, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def web_documents(data: dict[str, Any]) -> dict[str, list[str]]:
    """Conteúdo devolvido pela ferramenta, separado do texto escrito pelo modelo."""
    documents: dict[str, list[str]] = {}
    for item in (data.get("raw") or {}).get("output") or []:
        if not isinstance(item, dict) or item.get("type") != "web_search_call" or item.get("status") != "completed":
            continue
        action = item.get("action") or {}
        for source in [action, *(action.get("sources") or []), *(action.get("results") or []),
                       *(item.get("results") or [])]:
            if not isinstance(source, dict) or not str(source.get("url") or "").startswith("https://"):
                continue
            values = documents.setdefault(source["url"], [])
            for key in ("text", "snippet", "content"):
                excerpt = source.get(key)
                if isinstance(excerpt, str) and excerpt and excerpt not in values:
                    values.append(excerpt[:12000])
    for ref in data.get("citations") or []:
        if isinstance(ref, dict) and str(ref.get("url") or "").startswith("https://"):
            documents.setdefault(ref["url"], [])
    return documents


def llm_put(payload: dict[str, Any], data: dict[str, Any]) -> None:
    val = {"content": data.get("content"), "model": data.get("model"),
           "effort": ((data.get("request") or {}).get("reasoning") or {}).get("effort")}
    if payload.get("tools") and (documents := web_documents(data)):
        val["webDocuments"] = documents
    json_put(payload, val)


def json_get(payload: dict[str, Any]) -> dict[str, Any] | None:
    key = llm_cache_key(payload)
    oldest = time.time() - LLM_CACHE_TTL_DAYS * 86400
    try:
        con = connection()
        row = con.execute("SELECT value FROM llm_cache WHERE key = ? AND ts >= ?", (key, oldest)).fetchone()
        if row:
            return json.loads(row[0])
    except (sqlite3.Error, OSError, ValueError):
        pass
    return None


def json_get_many(payloads: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    """Lê vários itens de `llm_cache` em uma única consulta SQLite por lote (até 500 parâmetros)."""
    if not payloads:
        return {}
    keys = [llm_cache_key(p) for p in payloads]
    oldest = time.time() - LLM_CACHE_TTL_DAYS * 86400
    by_key: dict[str, dict[str, Any]] = {}
    try:
        con = connection()
        uniq = list(dict.fromkeys(keys))
        for i in range(0, len(uniq), 500):
            part = uniq[i:i + 500]
            rows = con.execute(
                f"SELECT key, value FROM llm_cache WHERE ts >= ? AND key IN ({','.join('?' * len(part))})",
                [oldest, *part],
            ).fetchall()
            for k, v in rows:
                by_key[k] = json.loads(v)
    except (sqlite3.Error, OSError, ValueError):
        return {}
    return {idx: by_key[k] for idx, k in enumerate(keys) if k in by_key}


def json_put(payload: dict[str, Any], val: dict[str, Any]) -> None:
    json_put_many([(payload, val)])


def json_put_many(entries: list[tuple[dict[str, Any], dict[str, Any]]]) -> None:
    """Grava vários itens em `llm_cache` numa única transação `executemany`."""
    if not entries:
        return
    now = time.time()
    rows = [(llm_cache_key(p), json.dumps(v, ensure_ascii=False), now) for p, v in entries]
    try:
        con = connection()
        with _write_lock, con:
            con.executemany("INSERT OR REPLACE INTO llm_cache (key, value, ts) VALUES (?, ?, ?)", rows)
    except (sqlite3.Error, OSError):  # cache é só economia: falha ao gravar não afeta a resposta
        log.warning("Cache do LLM: falha ao gravar", exc_info=True)

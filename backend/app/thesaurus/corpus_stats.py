"""Acesso ao corpus pelo MainServer (HTTP): esconde o formato por trás de `CorpusStats`.

O corpus é só lido; vocabulário, contagens e parágrafos vêm de /api/lexical/{vocab,counts,paragraphs}.
"""
from __future__ import annotations

from bisect import bisect_left
from typing import Callable, Iterable, Iterator

import requests
from requests.adapters import HTTPAdapter

from .config import MAINSERVER_URL

_BATCH = 1000


class CorpusStats:
    def __init__(self, base_url: str = MAINSERVER_URL, timeout: float = 120) -> None:
        self.base = base_url.rstrip("/")
        self.timeout = timeout
        self._session = requests.Session()
        self._session.mount("http://", HTTPAdapter(pool_connections=4, pool_maxsize=32))
        self._session.mount("https://", HTTPAdapter(pool_connections=4, pool_maxsize=32))
        self._vocab: dict[str, int] | None = None
        self._words: list[str] | None = None
        self._counts: dict[str, int] = {}
        self._total: int | None = None

    def _get(self, path: str, **params):
        res = self._session.get(f"{self.base}{path}", params=params, timeout=self.timeout)
        res.raise_for_status()
        return res.json()

    @property
    def total_docs(self) -> int:
        if self._total is None:
            self._total = sum(int(s.get("recordCount") or 0) for s in self._get("/api/lexical/sources")["sources"])
        return self._total

    def vocab(self) -> dict[str, int]:
        """palavra normalizada -> parágrafos que a contêm (em cache)."""
        if self._vocab is None:
            vocab: dict[str, int] = {}
            after = ""
            while True:
                page = self._get("/api/lexical/vocab", after=after, limit=100000)
                vocab.update((w, n) for w, n in page["words"])
                after = page.get("nextAfter")
                if not after:
                    break
            self._vocab = vocab
            self._words = sorted(vocab)
        return self._vocab

    def words_with_prefix(self, prefix: str) -> list[str]:
        self.vocab()
        words = self._words or []
        i = bisect_left(words, prefix)
        out: list[str] = []
        while i < len(words) and words[i].startswith(prefix):
            out.append(words[i])
            i += 1
        return out

    def doc_counts(self, forms: Iterable[str]) -> dict[str, int]:
        forms = list(dict.fromkeys(forms))
        vocab = self.vocab()
        pending = []
        for f in forms:
            if f in self._counts:
                continue
            if " " not in f:
                self._counts[f] = vocab.get(f, 0)
            else:
                pending.append(f)
        for i in range(0, len(pending), _BATCH):
            chunk = pending[i:i + _BATCH]
            res = self._session.post(f"{self.base}/api/lexical/counts", json={"forms": chunk}, timeout=self.timeout)
            res.raise_for_status()
            self._counts.update(res.json()["counts"])
        return {f: self._counts[f] for f in forms}

    def iter_texts(self, source_ids: Iterable[str] = ()) -> Iterator[tuple[str, str, str]]:
        """(source_id, title, text) para cada parágrafo, na ordem do corpus."""
        ids = ",".join(source_ids)
        after = 0
        while True:
            page = self._get("/api/lexical/paragraphs", sourceIds=ids, afterId=after, limit=2000)
            for r in page["results"]:
                yield r["sourceId"], r["title"], r["text"]
            after = page.get("nextAfterId")
            if not after:
                break

    def scope_docs(self, source_ids: list[str]) -> int:
        """Parágrafos nas obras dadas (vazio = corpus inteiro)."""
        if not source_ids:
            return self.total_docs
        wanted = {s.lower() for s in source_ids}
        return sum(int(s.get("recordCount") or 0) for s in self._get("/api/lexical/sources")["sources"]
                   if str(s.get("indexId", "")).lower() in wanted)

    def scoped_counts(self, forms: list[str], source_ids: list[str]) -> dict[str, int]:
        """Parágrafos com cada forma nas obras dadas (vazio = corpus inteiro)."""
        if not source_ids:
            return self.doc_counts(forms)
        out: dict[str, int] = {}
        for i in range(0, len(forms), _BATCH):
            chunk = forms[i:i + _BATCH]
            res = self._session.post(f"{self.base}/api/lexical/counts", json={"forms": chunk, "sourceIds": source_ids},
                                     timeout=self.timeout)
            res.raise_for_status()
            out.update(res.json()["counts"])
        return out

    def matching_texts(self, forms: list[str], limit: int = 4000, source_ids: list[str] | None = None,
                       on_progress: Callable[[float], None] | None = None) -> list[str]:
        """Textos dos parágrafos que contêm alguma das formas (até `limit`), pela busca léxica do MainServer.
        `on_progress`: fração já recebida (0–1) a cada página, sobre o total achado (até `limit`)."""
        if not forms:
            return []
        out: list[str] = []
        cursor = ""
        while len(out) < limit:
            res = self._session.post(
                f"{self.base}/api/lexical/occurrences",
                json={"term": forms[0], "variants": forms[1:], "ordering": "source_order", "pageSize": 200,
                      "cursor": cursor, "sourceIds": list(source_ids or [])},
                timeout=self.timeout,
            )
            res.raise_for_status()
            data = res.json()
            out.extend(r.get("text") or "" for r in data.get("results", []))
            cursor = data.get("nextCursor") or ""
            self.last_total = int(data.get("totalFound") or 0)
            if on_progress:
                on_progress(min(1.0, len(out) / max(1, min(limit, self.last_total))))
            if not cursor:
                break
        return out[:limit]

"""A base híbrida da Busca Corpus no caderno: os trechos guardados da léxica e da semântica numa lista só, sem
repetição, pela fusão por posição (RRF). É a mesma fusão da aba «Híbrida» (`frontend/src/lib/hybrid.ts`): as notas
das duas buscas não se comparam, a posição em cada lista sim; cada trecho soma 1/(K + posição) em cada lista em que
aparece. A lista léxica junta as obras pela nota BM25 relativa à maior de cada obra."""

from __future__ import annotations

import re
from typing import Any

RRF_K = 60


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip().lower()


def _same_keys(index_id: str, row: Any, text: str) -> list[str]:
    """O mesmo parágrafo nas duas buscas: a obra e o nº do parágrafo, ou a obra e o texto."""
    by_text = f"{index_id}~{_norm(text)[:160]}"
    return [f"{index_id}#{row}", by_text] if row is not None else [by_text]


def lexical_order(sources: list[dict[str, Any]]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Os parágrafos guardados das obras numa lista só: a nota relativa à maior da obra; o empate, pela posição."""
    rows: list[tuple[float, int, dict[str, Any], dict[str, Any]]] = []
    for src in sources:
        items = [*(src.get("items") or []), *(src.get("more") or [])]
        top = max((it.get("score") or 0 for it in items), default=0)
        for pos, it in enumerate(items):
            rel = (it.get("score") or 0) / top if top > 0 else 1 / (pos + 1)
            rows.append((rel, pos, src, it))
    rows.sort(key=lambda x: (-x[0], x[1]))
    return [(src, it) for _rel, _pos, src, it in rows]


def _sem_row(it: dict[str, Any]) -> Any:
    if it.get("row") is not None:
        return it["row"]
    num = next((m.get("value") for m in it.get("meta") or [] if m.get("key") == "number"), None)
    return int(num) if isinstance(num, str) and num.isdigit() else None


def fuse(res: dict[str, Any], k: int = RRF_K) -> list[dict[str, Any]]:
    """A base híbrida de um resultado: cada trecho uma vez, da maior nota da fusão à menor. Cada item tem `origin`
    («lexica» ou «semantica»), `indexId`, `row`, `source`, `title`, `text`, `meta`, `lexPos`/`semPos` (1 = o
    primeiro), `similarity` e `score`."""
    out: dict[str, dict[str, Any]] = {}
    alias: dict[str, str] = {}
    for i, (src, it) in enumerate(lexical_order((res.get("lexical") or {}).get("sources") or [])):
        ids = _same_keys(src["indexId"], it.get("row"), it.get("text") or "")
        if any(x in alias for x in ids):
            continue
        for x in ids:
            alias[x] = ids[0]
        out[ids[0]] = {"origin": "lexica", "indexId": src["indexId"], "row": it.get("row"), "source": src.get("label") or "",
                       "title": it.get("title") or "", "text": it.get("text") or "", "meta": it.get("meta") or [],
                       "form": it.get("form") or "", "lexPos": i + 1, "score": 1 / (k + i + 1)}
    sem = res.get("semantic") or {}
    for i, it in enumerate([*(sem.get("items") or []), *(sem.get("more") or [])]):
        ids = _same_keys(it.get("indexId") or "", _sem_row(it), it.get("text") or "")
        key = next((alias[x] for x in ids if x in alias), ids[0])
        hit = out.get(key)
        part = 1 / (k + i + 1)
        if hit is not None:
            if "semPos" not in hit:  # o mesmo parágrafo mais abaixo na própria semântica vale a 1.ª posição
                hit.update(semPos=i + 1, similarity=it.get("score"), score=hit["score"] + part)
            continue
        for x in ids:
            alias[x] = key
        out[key] = {"origin": "semantica", "indexId": it.get("indexId") or "", "row": _sem_row(it),
                    "source": it.get("source") or "",
                    "title": it.get("title") or "", "text": it.get("text") or "", "meta": it.get("meta") or [],
                    "semPos": i + 1, "similarity": it.get("score"), "score": part}
    inf = float("inf")
    return sorted(out.values(), key=lambda x: (-x["score"], min(x.get("lexPos", inf), x.get("semPos", inf))))


def applies(snapshot: dict[str, Any]) -> bool:
    """A base híbrida só existe na Busca Corpus com a busca híbrida, e com trechos das duas buscas."""
    settings = snapshot.get("settings") or {}
    res = snapshot.get("result") or {}
    lexical = res.get("lexical") or {}
    return (settings.get("researchMode") == "corpus" and settings.get("searchType") == "hybrid"
            and not (res.get("multi") or {}).get("parts")
            and any(s.get("items") for s in lexical.get("sources") or [])
            and bool((res.get("semantic") or {}).get("items")))

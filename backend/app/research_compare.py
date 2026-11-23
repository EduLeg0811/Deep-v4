"""Comparação local de pesquisas salvas, usando a identidade da evidência."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from . import acepcao, corpus_integrity
from .bot.editorial import passage_key
from .citations import CITE_RE, ids_in
from .textutil import norm


def _items(snapshot: dict) -> dict[tuple[str, str, str], list[dict]]:
    result = snapshot["result"]
    parts = [result, *(result.get("parts") or []), result.get("relation") or {}]
    citations = {c["id"]: c for c in [*(result.get("citations") or []), *(c for part in parts
                 for c in (part.get("canon") or {}).get("items") or [])] if c.get("id")}
    out = defaultdict(list)
    for term, blocks in (result.get("blocos") or {}).items():
        for block, content in blocks.items():
            for item in content.get("itens") or []:
                body = str(item.get("texto") or "")
                refs = ids_in(body) | set(item.get("citacoes") or [])
                sources = sorted({passage_key(citations[cid]) for cid in refs if cid in citations})
                key = norm(term), block, norm(item.get("titulo") or "")
                out[key].append({"term": term, "block": block, "title": item.get("titulo") or "",
                                 "text": CITE_RE.sub("", body).strip(), "evidence": sources,
                                 "state": item.get("sustentacao") or "desconhecida"})
    for term, inventory in (result.get("inventarios") or {}).items():
        for item in inventory["itens"]:
            key = norm(term), "inventario_tecnicas", norm(item["nome"])
            sources = sorted({passage_key(citations[ref["citation"]]) for ref in item["evidencias"]
                              if ref["citation"] in citations})
            out[key].append({"term": term, "block": "inventario_tecnicas", "title": item["nome"],
                             "text": " ".join(filter(None, (item["vinculo"], item["procedimento"]))),
                             "evidence": sources, "state": "conferida"})
    return out


def compare(before: dict, after: dict) -> dict[str, Any]:
    a, b = _items(before), _items(after)
    a_settings, b_settings = before.get("settings") or {}, after.get("settings") or {}
    a_sense = acepcao.resolved_sense(before["term"], a_settings, main_term=before["term"], result=before.get("result"))
    b_sense = acepcao.resolved_sense(after["term"], b_settings, main_term=after["term"], result=after.get("result"))
    same_question = norm(before.get("query") or before["term"]) == norm(after.get("query") or after["term"])
    same_sense = (norm(before["term"]) == norm(after["term"]) and bool(norm(a_sense or ""))
                  and norm(a_sense or "") == norm(b_sense or ""))
    if not (same_question or same_sense):
        raise ValueError("Escolha pesquisas com a mesma pergunta ou acepção.")
    events = []
    for key in sorted(a.keys() | b.keys()):
        old, new = list(a.get(key, ())), list(b.get(key, ()))
        # Cancela correspondências exatas antes de avaliar variantes de mesmo título.
        for row in old[:]:
            if row in new:
                old.remove(row)
                new.remove(row)
        deltas = []
        if old and new:
            if len(old) == len(new) == 1:
                x, y = old[0], new[0]
                if x["text"] != y["text"]:
                    deltas.append("conclusao")
                if x["evidence"] != y["evidence"]:
                    deltas.append("fontes")
                if x["state"] != y["state"]:
                    deltas.append("sustentacao")
                if not deltas:
                    continue
            else:
                deltas = ["correspondencia_ambigua"]
        else:
            deltas = ["retirado" if old else "acrescentado"] if old or new else []
        if deltas:
            events.append({"changes": deltas, "before": old, "after": new})
    scope_a = set(acepcao.resolve_scope(a_settings, result=before.get("result"))["sources"])
    scope_b = set(acepcao.resolve_scope(b_settings, result=after.get("result"))["sources"])
    return {"beforeId": before["id"], "afterId": after["id"], "events": events,
            "sourcesAdded": sorted(scope_b - scope_a), "sourcesRemoved": sorted(scope_a - scope_b),
            "beforeSense": a_sense, "afterSense": b_sense,
            "beforeRevision": corpus_integrity.format_revision(before.get("result")),
            "afterRevision": corpus_integrity.format_revision(after.get("result"))}

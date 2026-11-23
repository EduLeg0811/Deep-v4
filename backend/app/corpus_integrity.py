"""Diagnóstico de integridade de uma edição e resolução de citações preservadas."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from .textutil import plain


def _literal(value: str) -> str:
    return " ".join(plain(value).split())


def diagnosis(lexical: dict, vector: dict | None, paragraphs: list[dict], saved: list[dict]) -> dict[str, Any]:
    source = lexical["indexId"]
    issues = []
    by_id = {}
    by_text = defaultdict(list)
    readable = known_pages = 0
    for row in paragraphs:
        rid = str(row.get("paragraph") if row.get("paragraph") is not None else row.get("row", ""))
        text = _literal(str(row.get("text") or ""))
        if not rid or rid in by_id:
            issues.append({"type": "identificador_invalido", "row": rid})
        else:
            by_id[rid] = text
        if text:
            readable += 1
            by_text[text].append(rid)
        else:
            issues.append({"type": "texto_vazio", "row": rid})
        meta = row.get("meta") or row.get("metadata") or {}
        known_pages += bool(row.get("page") or meta.get("page") or meta.get("pagina"))
    vector_state = "sem_indice_vetorial"
    if vector is not None:
        vector_state = "revisao_desconhecida"
        lex_rev, sem_rev = lexical.get("sourceRevision"), vector.get("sourceRevision")
        expected, actual = lexical.get("recordCount"), vector.get("sourceRows")
        if (lex_rev and sem_rev and lex_rev != sem_rev) or (
            type(expected) is int and type(actual) is int and expected != actual
        ):
            vector_state = "indice_vetorial_desatualizado"
        elif lex_rev and lex_rev == sem_rev:
            vector_state = "revisao_conferida"
    resolutions = []
    for rec in saved:
        pos = str(rec.get("row") if rec.get("row") is not None else "").split(":")[0]
        excerpt = _literal(str(rec.get("text") or ""))
        if excerpt and excerpt in by_id.get(pos, ""):
            status, matches = "resolvida", [pos]
        else:
            matches = by_text.get(excerpt, []) if excerpt else []
            status = "renumerada" if len(matches) == 1 else "divergente_ou_fora_da_amostra"
        resolutions.append({"id": rec.get("id"), "row": pos, "status": status, "matches": matches})
    return {
        "source": source, "edition": lexical.get("edition"), "registered": lexical.get("recordCount"),
        "inspected": len(paragraphs), "readable": readable, "pageKnown": known_pages,
        "pageUnknown": len(paragraphs) - known_pages, "lexical": True, "vector": vector_state,
        "vectorFingerprint": vector.get("fingerprint") if vector else None,
        "issues": issues, "citations": resolutions,
    }

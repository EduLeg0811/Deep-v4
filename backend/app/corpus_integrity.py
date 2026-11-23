"""Diagnóstico de integridade de uma edição e resolução de citações preservadas."""
from __future__ import annotations

from collections import defaultdict
import hashlib
from typing import Any

from .textutil import plain

UNKNOWN_REVISION = "revisão desconhecida"


def _literal(value: str) -> str:
    return " ".join(plain(value).split())


def revision_details(source: dict[str, Any] | None) -> dict[str, Any]:
    """Extrai revisões registradas de um resultado ou objeto `provenance` sem inventar valores."""
    if not isinstance(source, dict):
        return {"revision": None, "bySource": {}, "distinct": [], "label": UNKNOWN_REVISION}
    prov = source.get("provenance") if isinstance(source.get("provenance"), dict) else source
    top = str(source.get("corpusRevision") or prov.get("corpusRevision") or "").strip() or None
    by_source: dict[str, str] = {}
    distinct: list[str] = []

    def add_rev(val: Any) -> str | None:
        rev = str(val or "").strip()
        if rev and rev not in distinct:
            distinct.append(rev)
        return rev or None

    if top:
        add_rev(top)
    for item in prov.get("corpusRevisions") or []:
        add_rev(item)
    for rec in prov.get("sources") or []:
        if not isinstance(rec, dict):
            continue
        sid = str(rec.get("indexId") or "").strip().lower()
        rev = add_rev(rec.get("sourceRevision") or rec.get("revision") or rec.get("manifestRevision"))
        if sid and rev:
            by_source[sid] = rev
    for rec in prov.get("semanticIndexes") or []:
        if not isinstance(rec, dict):
            continue
        sid = str(rec.get("indexId") or "").strip().lower()
        rev = add_rev(rec.get("sourceRevision") or rec.get("revision") or rec.get("manifestRevision"))
        if sid and rev:
            key = f"{sid}:sem" if (sid in by_source and by_source[sid] != rev) else sid
            by_source.setdefault(key, rev)

    if len(distinct) > 1:
        if by_source:
            label = "múltiplas revisões (" + ", ".join(f"{k}={v}" for k, v in sorted(by_source.items())) + ")"
        else:
            label = "múltiplas revisões (" + ", ".join(distinct) + ")"
    elif len(distinct) == 1:
        label = distinct[0]
    else:
        label = UNKNOWN_REVISION
    return {"revision": distinct[0] if len(distinct) == 1 else top, "bySource": by_source,
            "distinct": distinct, "label": label}


def format_revision(source: dict[str, Any] | None) -> str:
    """Descrição legível da revisão registrada para relatório e Word."""
    return str(revision_details(source)["label"])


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
        resolutions.append({
            "id": rec.get("id"), "row": pos, "status": status, "matches": matches,
            "indexId": rec.get("indexId") or source,
            "excerptHash": rec.get("excerptHash") or rec.get("hash") or (
                hashlib.sha256(excerpt.encode("utf-8")).hexdigest() if excerpt else None
            ),
            "savedExcerpt": rec.get("text") or "",
        })
    return {
        "source": source, "edition": lexical.get("edition"), "registered": lexical.get("recordCount"),
        "inspected": len(paragraphs), "readable": readable, "pageKnown": known_pages,
        "pageUnknown": len(paragraphs) - known_pages, "lexical": True, "vector": vector_state,
        "vectorFingerprint": vector.get("fingerprint") if vector else None,
        "issues": issues, "citations": resolutions,
    }

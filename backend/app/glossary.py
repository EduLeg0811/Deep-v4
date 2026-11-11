"""Versioned MainServer glossary. Canonical mode requires literal evidence and a citation.

The API's evidence is authoritative for provenance; old local labels alone are
insufficient. Editorial text remains available only when explicitly admitted.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import logging
import threading
from functools import lru_cache
from typing import Any

from .config import DEFAULTS, ROOT_DIR
from .textutil import norm

log = logging.getLogger("deepresearch.glossary")

MODES = ("off", "canonical", "full")
AI_MARK = "Nota de proveniência"  # o glossário marca assim a definição que não é Definologia literal
REVIEW_PATH = ROOT_DIR / "data" / "glossary_review.json"
_review_lock = threading.Lock()


def mode_of(st: dict[str, Any] | None) -> str:
    m = (st or {}).get("glossaryMode") or DEFAULTS["glossaryMode"]
    return m if m in MODES else DEFAULTS["glossaryMode"]


@lru_cache(maxsize=1)
def _kinds() -> dict[str, str]:
    """termo normalizado → tipo da entrada (canonica, ia, contextual), lido do arquivo do glossário."""
    from .thesaurus.config import GLOSSARY_PATH

    out: dict[str, str] = {}
    try:
        with open(GLOSSARY_PATH, encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    g = json.loads(line)
                    out[norm(g.get("termo") or "")] = str(g.get("tipo") or "")
    except Exception:  # noqa: BLE001  (sem o arquivo, vale só a marca no texto)
        log.warning("Tipos do glossário indisponíveis (%s)", GLOSSARY_PATH, exc_info=True)
    return out


def kind(ctx: dict[str, Any]) -> str:
    """Tipo da entrada que deu o sentido: «canonica», «ia», «contextual» ou "" (desconhecido)."""
    if ctx.get("kind"):
        return str(ctx["kind"])
    if AI_MARK.lower() in str(ctx.get("context") or "").lower():
        return "ia"
    return _kinds().get(norm(ctx.get("matched_term") or ctx.get("term") or ""), "")


def admit(ctx: dict[str, Any], mode: str) -> dict[str, Any]:
    """O contexto do glossário que a pesquisa pode usar neste modo ({} = nenhum), com o tipo em `_kind`."""
    if mode == "off" or not ctx:
        return {}
    k = kind(ctx)
    if mode == "canonical" and not literal_verified(ctx):
        return {**ctx, "_kind": k, "_filtered": True}
    return {**ctx, "_kind": k}


def literal_verified(ctx: dict[str, Any]) -> bool:
    definitions = ctx.get("definitions") or []
    return bool(ctx.get("kind") == "canonica" and ctx.get("verification") == "exact" and definitions
                and definitions[0].get("text") == ctx.get("context")
                and definitions[0].get("source") and definitions[0].get("citation"))


def cited_context(ctx: dict[str, Any], bank=None) -> str:
    """Primary and alternative literal definitions retain author and citation in the model input."""
    if not usable(ctx):
        return ""
    if not literal_verified(ctx):
        return str(ctx.get("context") or "")
    parts = []
    for d in (ctx.get("definitions") or [])[:3]:
        s = d["source"]
        # 1.4.219: o nome da obra como a busca léxica o dá («Dicionário de Argumentos da Conscienciologia»), para a
        # mesma obra não aparecer com dois nomes (e duas contagens) na base; o autor vai aos dados do trecho
        from .steps import _pretty_label

        label = _pretty_label(s.get("work_title") or ctx.get("source_name") or "Corpus")
        cite = d.get("citation") or (label + (" — " + s["author"] if s.get("author") else ""))
        if bank is not None:
            # a origem exata: campos distintos do mesmo verbete e trechos distintos do mesmo registro têm cada um o seu número
            row = s.get("paragraph_number") or s.get("record_index") or d["id"]
            if s.get("unit_id"):
                row = s["unit_id"]
            elif d.get("quote_start") is not None:
                row = f"{row}:{d['quote_start']}-{d.get('quote_end')}"
            cid = bank.add(label, {"text": d["text"], "title": s.get("entry_title"),
                                  "row": row,
                                  "provenance": s,
                                  "meta": [{"label": "Pág.", "value": s.get("page") or ""},
                                           {"label": "Nº", "value": s.get("entry_number") or ""},
                                           *([{"label": "Autor", "value": s["author"]}] if s.get("author") else [])]},
                              s.get("source_id") or "")
            if cid:  # depois das canônicas, sem número novo (ADR 0001)
                cite = f"[{cid}] {cite}"
        parts.append(f"{d['text']}\nFonte: {cite}")
    return "\n\n".join(parts)


def usable(ctx: dict[str, Any]) -> bool:
    return bool(ctx) and bool(ctx.get("has_cons_meaning")) and not ctx.get("_filtered")


# -- lista de revisão -------------------------------------------------------------------------------------
def review_add(entry: dict[str, Any]) -> None:
    """Guarda (sem repetir o termo) uma definição do glossário que o corpus não sustentou."""
    key = norm(entry.get("matchedTerm") or entry.get("term") or "")
    if not key:
        return
    with _review_lock:
        items = review_list()
        items = [x for x in items if norm(x.get("matchedTerm") or x.get("term") or "") != key]
        items.insert(0, {**entry, "at": dt.datetime.now().isoformat(timespec="seconds")})
        REVIEW_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = REVIEW_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(REVIEW_PATH)


def review_list() -> list[dict[str, Any]]:
    try:
        return json.loads(REVIEW_PATH.read_text(encoding="utf-8")) if REVIEW_PATH.is_file() else []
    except Exception:  # noqa: BLE001
        log.warning("Lista de revisão do glossário ilegível", exc_info=True)
        return []


def review_csv() -> str:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["termo pesquisado", "entrada do glossário", "tipo", "parágrafos conferidos", "com apoio",
                "definição do glossário", "pesquisa", "data"])
    for x in review_list():
        w.writerow([x.get("term"), x.get("matchedTerm"), x.get("kind"), x.get("checked"), x.get("support"),
                    x.get("context"), x.get("researchId"), x.get("at")])
    return "﻿" + buf.getvalue()  # BOM: o Excel abre os acentos certos

"""Índice derivado dos itens e trechos preservados nas pesquisas concluídas."""
from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
import threading
import time
from collections import Counter
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from .. import acepcao, config, corpus_integrity, pipeline, schema
from ..citations import CITE_RE, ids_in
from ..sqlite_db import Banco
from ..textutil import norm, plain

log = logging.getLogger("deepresearch.bot.ontology")

_LOCK = threading.RLock()
_READ_LOCK = _LOCK  # lock reentrante unificado entre leitores e escritores (evita corrida SQLite)
VERSION = 2
EXTRACTOR = "bot-ontology/3"
UNKNOWN_SENSE = "acepção não informada"
STATES = {"conferida", "parcial", "indisponivel", "desconhecida"}
BLOCK_TO_EDGE = {
    "taxologia": "e_tipo_de", "desambiguacao": "distingue_de", "antonimologia": "opoe_se_a",
    "criteriologia": "exige", "efeitologia": "produz", "holossomatologia": "atua_em",
    "tecnicas_conscienciologia": "aplica_via", "paratecnologia": "aplica_via", "relacoes": "relaciona_com",
}

SCHEMA_SQL = """
CREATE TABLE researches (
    job_id TEXT PRIMARY KEY,
    corpus_revision TEXT,
    extraction_version TEXT NOT NULL,
    indexed_at REAL NOT NULL
);
CREATE TABLE concepts (
    term_key TEXT NOT NULL,
    sense_key TEXT NOT NULL,
    term TEXT NOT NULL,
    sense TEXT NOT NULL,
    PRIMARY KEY (term_key, sense_key)
);
CREATE TABLE assertions (
    id INTEGER PRIMARY KEY,
    job_id TEXT NOT NULL REFERENCES researches ON DELETE CASCADE,
    term_key TEXT NOT NULL,
    sense_key TEXT NOT NULL,
    block_id TEXT NOT NULL,
    title TEXT NOT NULL,
    text TEXT NOT NULL,
    state TEXT NOT NULL,
    method TEXT,
    exclusion TEXT,
    FOREIGN KEY (term_key, sense_key) REFERENCES concepts
);
CREATE TABLE evidence_refs (
    assertion_id INTEGER NOT NULL REFERENCES assertions ON DELETE CASCADE,
    local_id TEXT NOT NULL,
    source_id TEXT NOT NULL,
    row_id TEXT NOT NULL,
    excerpt_hash TEXT NOT NULL,
    citation TEXT NOT NULL,
    PRIMARY KEY (assertion_id, local_id)
);
CREATE TABLE edges (
    assertion_id INTEGER PRIMARY KEY REFERENCES assertions ON DELETE CASCADE,
    relation_type TEXT NOT NULL,
    target_label TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state = 'candidata')
);
CREATE INDEX assertions_concept ON assertions (term_key, sense_key, state, exclusion);
CREATE INDEX assertions_job ON assertions (job_id);
"""


class SchemaMismatch(ValueError):
    pass


def _db_path(path: Path | None) -> Path:
    return path if path is not None else config.BOT_ONTOLOGY_DB


def _remove(con: sqlite3.Connection, job_id: str) -> None:
    con.execute("DELETE FROM researches WHERE job_id = ?", (job_id,))
    con.execute("DELETE FROM concepts WHERE NOT EXISTS (SELECT 1 FROM assertions a "
                "WHERE a.term_key = concepts.term_key AND a.sense_key = concepts.sense_key)")


_BANCO = Banco(SCHEMA_SQL, VERSION, lambda v: SchemaMismatch(f"Esquema de memória {v} incompatível. Reconstrua o índice."),
               _LOCK, ("researches", "concepts"), _remove)
_connection = _BANCO.connection


def clear_all(*, db_path: Path | None = None) -> None:
    _BANCO.clear_all(_db_path(db_path))


def remove_research(job_id: str, *, db_path: Path | None = None) -> None:
    _BANCO.remove_research(_db_path(db_path), job_id)


def _citation(raw: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    text = raw.get("text")
    if not isinstance(text, str) or not plain(text).strip():
        return None, "trecho_vazio"
    index = str(raw.get("indexId") or "").strip().lower()
    row = raw.get("row")
    if not index or type(row) not in (int, str) or not str(row).strip():
        return None, "localizador_ausente"
    return {**raw, "indexId": index, "text": text}, None


def _block_items(by_block: Any) -> list[tuple[str, dict[str, Any]]]:
    if not isinstance(by_block, dict):
        return []
    return [(bid, item) for bid, block in by_block.items()
            if isinstance(block, dict) and "markdown" not in block
            for item in block.get("itens") or []
            if isinstance(item, dict) and str(item.get("texto") or "").strip()]


def _synthesis_state(counts: Any) -> str:
    """O estado da síntese pela conferência das frases dela: todas integrais, conferida; alguma com apoio, parcial."""
    if not isinstance(counts, dict) or not any(counts.values()):
        return "desconhecida"
    if {k for k, n in counts.items() if n} == {"integral"}:
        return "conferida"
    return "parcial" if counts.get("integral") or counts.get("parcial") else "indisponivel"


def _sources(res: dict[str, Any], main_term: str) -> list[tuple[str, list[tuple[str, dict[str, Any]]]]]:
    """O que a memória aprende de uma pesquisa, por conceito: os blocos da Compreensão; sem eles, a síntese conferida
    do conceito (bloco «sintese», sem aresta); e os blocos da relação «A e B», sob a consulta da relação."""
    blocks = res.get("blocos") if isinstance(res.get("blocos"), dict) else {}
    out = [(term, _block_items(by_block)) for term, by_block in blocks.items()]
    learned = {norm(t) for t, its in out if its}
    for term, cards in (res.get("sinteses") or {}).items():
        card = cards.get("sintese") if isinstance(cards, dict) else None
        if norm(term) in learned or not isinstance(card, dict) or not str(card.get("texto") or "").strip():
            continue
        out.append((term, [("sintese", {"titulo": "", "texto": card["texto"], "citacoes": card.get("citacoes") or [],
                                        "sustentacao": _synthesis_state(card.get("sustentacao"))})]))
    rel = res.get("relation") or {}
    if isinstance(rel, dict) and (rel_items := _block_items(rel.get("blocos"))):
        out.append((str(rel.get("query") or main_term), rel_items))
    return [(t, its) for t, its in out if its]


def ingest_research(job_id: str, data: dict[str, Any], *, db_path: Path | None = None) -> dict[str, Any]:
    counts: dict[str, Any] = {"concepts": 0, "assertions": 0, "edges": 0, "states": {}, "exclusions": {}}
    if not isinstance(data, dict) or data.get("status") != "done":
        return counts
    res = data.get("result") or {}
    if not isinstance(res, dict):
        return counts
    main_term = data.get("term") or ""
    settings = data.get("settings") or {}
    rev_info = corpus_integrity.revision_details(res)
    revision = rev_info["revision"] or (rev_info["label"] if rev_info["distinct"] else None)
    canon_parts = [res, *(res.get("parts") or []), res.get("relation") or {}]
    cits = {
        str(item["id"]): item
        for item in [*(res.get("citations") or []), *(item for part in canon_parts
                     for item in (part.get("canon") or {}).get("items") or [])]
        if isinstance(item, dict) and item.get("id")
    }
    sources = _sources(res, main_term)
    states: Counter[str] = Counter()
    exclusions: Counter[str] = Counter()
    db = _db_path(db_path)
    with _LOCK:
        db.parent.mkdir(parents=True, exist_ok=True)
        with _connection(db, create=True) as con, con:
            _remove(con, job_id)
            if sources:
                con.execute("INSERT INTO researches VALUES (?, ?, ?, ?)", (job_id, revision, EXTRACTOR, time.time()))
            for term, items in sources:
                if not (term_key := norm(term)):
                    continue
                selected = acepcao.resolved_sense(term, settings, main_term=main_term, result=res) or ""
                sense_key = norm(selected)
                con.execute("INSERT OR IGNORE INTO concepts VALUES (?, ?, ?, ?)",
                            (term_key, sense_key, term, selected or UNKNOWN_SENSE))
                counts["concepts"] += 1
                for bid, item in items:
                    title = str(item.get("titulo") or "").strip()
                    body = str(item["texto"]).strip()
                    state = item.get("sustentacao")
                    if not isinstance(state, str) or state not in STATES:
                        state = "desconhecida"
                    method = item.get("sustentacaoMetodo")
                    refs = sorted({str(ref) for ref in (item.get("citacoes") or [])} | ids_in(body))
                    errors = set()
                    resolved = []
                    for ref in refs:
                        if ref not in cits:
                            errors.add("referencia_inexistente")
                            continue
                        rec, error = _citation(cits[ref])
                        if error:
                            errors.add(error)
                        else:
                            resolved.append((ref, rec))
                    if not refs:
                        errors.add("sem_referencia")
                    if state != "conferida":
                        errors.add(f"sustentacao_{state}")
                    if bid == "definologia" and (item.get("enquadramento") == "complementar" or item.get("fronteira")):
                        errors.add("enquadramento_complementar")
                    aid = con.execute(
                        "INSERT INTO assertions (job_id, term_key, sense_key, block_id, title, text, state, method, exclusion) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (job_id, term_key, sense_key, bid, title, body, state, method, ",".join(sorted(errors)) or None),
                    ).lastrowid
                    states[state] += 1
                    exclusions.update(errors)
                    for ref, rec in resolved:
                        digest = hashlib.sha256(rec["text"].encode("utf-8")).hexdigest()
                        con.execute("INSERT INTO evidence_refs VALUES (?, ?, ?, ?, ?, ?)",
                                    (aid, ref, rec["indexId"], str(rec["row"]), digest, json.dumps(rec, ensure_ascii=False)))
                    if title and bid in BLOCK_TO_EDGE:
                        con.execute("INSERT INTO edges VALUES (?, ?, ?, 'candidata')", (aid, BLOCK_TO_EDGE[bid], title))
                        counts["edges"] += 1
    counts["assertions"] = sum(states.values())
    counts["states"] = dict(states)
    counts["exclusions"] = dict(exclusions)
    return counts


def rebuild_all(*, reports_dir: Path | None = None, db_path: Path | None = None) -> dict[str, Any]:
    """Monta e valida um índice temporário antes de publicar; preserva a versão ativa anterior."""
    root = reports_dir if reports_dir is not None else pipeline.REPORTS_DIR
    db = _db_path(db_path)
    totals: dict[str, Any] = {"researches": 0, "concepts": 0, "assertions": 0, "edges": 0, "states": {}, "exclusions": {}}
    if not root.is_dir():
        return totals
    with _LOCK:
        db.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix="ontology-", dir=db.parent) as folder:
            candidate = Path(folder) / "candidate.sqlite3"
            with _connection(candidate, create=True):
                pass
            states: Counter[str] = Counter()
            exclusions: Counter[str] = Counter()
            for source in sorted(root.iterdir()):
                snapshot = source / "result.json"
                if not pipeline._valid_id(source.name) or not snapshot.is_file():
                    continue
                try:
                    data = json.loads(snapshot.read_text(encoding="utf-8"))
                except FileNotFoundError:
                    continue  # a pesquisa foi removida durante a reconstrução
                if not (schema.atual(data) or schema.legado(data)) or data.get("status") != "done":
                    continue
                got = ingest_research(source.name, data, db_path=candidate)
                totals["researches"] += bool(got["assertions"])
                states.update(got["states"])
                exclusions.update(got["exclusions"])
            with _connection(candidate) as con:
                if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or con.execute(
                    "PRAGMA foreign_key_check"
                ).fetchone():
                    raise ValueError("Índice temporário da memória inválido.")
            totals.update({k: v for k, v in stats(db_path=candidate).items() if k in ("concepts", "assertions", "edges")})
            totals.update(states=dict(states), exclusions=dict(exclusions))
            with closing(sqlite3.connect(candidate)) as cand_con:
                cand_con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                cand_con.execute("PRAGMA journal_mode=DELETE")
            with _LOCK:
                if db.is_file():
                    backup = Path(folder) / "previous.sqlite3"
                    with closing(sqlite3.connect(db)) as old, closing(sqlite3.connect(backup)) as previous:
                        old.backup(previous)
                        # Evita que um WAL da base anterior seja associado ao arquivo recém-publicado.
                        old.execute("PRAGMA journal_mode=DELETE")
                    backup.replace(db.with_suffix(db.suffix + ".previous"))
                candidate.replace(db)
    return totals


def stats(*, db_path: Path | None = None) -> dict[str, Any]:
    db = _db_path(db_path)
    tables = {"concepts": "concepts", "assertions": "assertions", "edges": "edges", "evidences": "evidence_refs"}
    empty = dict.fromkeys(tables, 0) | {"updatedAt": None, "states": {}, "eligible": 0}
    with _READ_LOCK:
        if not db.is_file():
            return empty
        try:
            with _connection(db) as con:
                con.execute("BEGIN")
                return {
                    **{key: con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for key, table in tables.items()},
                    "updatedAt": con.execute("SELECT MAX(indexed_at) FROM researches").fetchone()[0],
                    "states": dict(con.execute("SELECT state, COUNT(*) FROM assertions GROUP BY state").fetchall()),
                    "eligible": con.execute("SELECT COUNT(*) FROM assertions WHERE exclusion IS NULL").fetchone()[0],
                }
        except SchemaMismatch:
            return {**empty, "rebuildRequired": True}


def query_ontology(
    concepts: list[str], *, sources: list[str] | None = None, acepcao: str | None = None,
    limit: int = 12, db_path: Path | None = None,
) -> dict[str, Any]:
    """Devolve itens elegíveis com seu conjunto completo de evidências dentro do escopo."""
    db = _db_path(db_path)
    terms = sorted({key for term in concepts if (key := norm(term))})
    allowed = None if sources is None else {source.strip().lower() for source in sources}
    result: dict[str, Any] = {"summary": "", "excerpts": [], "assertions": []}
    if not terms or limit < 1:
        return result
    term_slots = ",".join("?" for _ in terms)
    sense_clause = "AND a.sense_key = ?" if acepcao is not None else ""
    params = terms + ([norm(acepcao)] if acepcao is not None else [])
    scope_clause = ""
    if allowed is not None:
        if not allowed:
            return result
        scope_clause = f"""AND NOT EXISTS (SELECT 1 FROM evidence_refs other WHERE other.assertion_id = a.id
                            AND other.source_id NOT IN ({','.join('?' for _ in allowed)}))"""
        params.extend(sorted(allowed))
    lines = []
    pinned: dict[tuple[str, str, str], dict[str, Any]] = {}
    with _READ_LOCK:
        if not db.is_file():
            return result
        with _connection(db) as con:
            rows = con.execute(
                f"""SELECT a.*, c.term, c.sense, r.corpus_revision, r.extraction_version,
                        ROW_NUMBER() OVER (PARTITION BY a.term_key, a.sense_key ORDER BY a.id DESC) AS sense_rank
                    FROM assertions a JOIN concepts c USING (term_key, sense_key) JOIN researches r USING (job_id)
                    WHERE a.term_key IN ({term_slots}) AND a.exclusion IS NULL {sense_clause} {scope_clause}
                    ORDER BY sense_rank, a.id DESC LIMIT ?""", [*params, limit * 2],
            )
            for row in rows:
                refs = {}
                for ev in con.execute("SELECT * FROM evidence_refs WHERE assertion_id = ?", (row["id"],)):
                    rec = json.loads(ev["citation"])
                    digest = hashlib.sha256(rec["text"].encode("utf-8")).hexdigest()
                    if digest != ev["excerpt_hash"] or rec["indexId"] != ev["source_id"] or str(rec["row"]) != ev["row_id"]:
                        refs.clear()
                        break
                    key = (ev["source_id"], ev["row_id"], digest)
                    refs[key] = {**rec, "researchId": row["job_id"], "originalId": ev["local_id"],
                                 "corpusRevision": row["corpus_revision"], "excerptHash": digest,
                                 "extractionVersion": row["extraction_version"], "via": "ontologia"}
                if not refs or len(pinned.keys() | refs.keys()) > limit:
                    continue
                pinned.update(refs)
                claim = CITE_RE.sub("", row["text"]).strip()
                lines.append(f"- **{row['term']} ({row['sense']})**: {claim}")
                result["assertions"].append({"term": row["term"], "acepcao": row["sense"], "text": claim,
                                             "researchId": row["job_id"], "evidence": list(refs.values())})
                if len(lines) == limit:
                    break
    result["summary"] = "\n".join(lines)
    result["excerpts"] = list(pinned.values())
    return result


def ingest_after_done(job_id: str) -> None:
    """Atualiza a memória sem afetar a conclusão da pesquisa."""
    try:
        with _LOCK:
            data = pipeline.read_snapshot(job_id)
            if data and data.get("status") == "done":
                ingest_research(job_id, data)
    except Exception:  # noqa: BLE001
        log.warning("Ontologia Viva: falha ao indexar %s", job_id, exc_info=True)

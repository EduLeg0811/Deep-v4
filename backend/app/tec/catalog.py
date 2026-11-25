"""Base SQLite cumulativa do Catálogo Global TEC (`data/tec_catalog.sqlite3`).

Agrega técnicas de todas as pesquisas concluídas em `reports/` em dois níveis:
- Nível 1 (gratuito, automático em `AFTER_DONE`): bloco `tecnicas_conscienciologia` de cada conceito.
- Nível 2 (enriquecimento sob demanda): inventários e funções TEC (`result.inventarios`).
"""
from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
import threading
import time
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from .. import acepcao, config, pipeline, schema
from ..inventario import FUNCTIONS as TEC_FUNCTIONS
from ..textutil import norm, plain

log = logging.getLogger("deepresearch.tec.catalog")

_LOCK = threading.RLock()
VERSION = 1

SCHEMA_SQL = """
CREATE TABLE meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE researches (
    job_id TEXT PRIMARY KEY,
    term TEXT NOT NULL,
    status_tec TEXT NOT NULL,
    examined INTEGER NOT NULL DEFAULT 0,
    pending INTEGER NOT NULL DEFAULT 0,
    indexed_at REAL NOT NULL
);
CREATE TABLE techniques (
    tech_key TEXT PRIMARY KEY,
    canonical_name TEXT NOT NULL
);
CREATE TABLE technique_aliases (
    tech_key TEXT NOT NULL REFERENCES techniques ON DELETE CASCADE,
    alias_name TEXT NOT NULL,
    excerpt TEXT NOT NULL DEFAULT '',
    job_id TEXT NOT NULL REFERENCES researches ON DELETE CASCADE,
    PRIMARY KEY (tech_key, alias_name)
);
CREATE TABLE technique_concepts (
    job_id TEXT NOT NULL REFERENCES researches ON DELETE CASCADE,
    tech_key TEXT NOT NULL REFERENCES techniques ON DELETE CASCADE,
    term TEXT NOT NULL,
    acepcao TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL DEFAULT '',
    vinculo TEXT NOT NULL DEFAULT '',
    procedimento TEXT NOT NULL DEFAULT '',
    origin TEXT NOT NULL,
    PRIMARY KEY (job_id, tech_key, term, origin)
);
CREATE TABLE tec_occurrences (
    id INTEGER PRIMARY KEY,
    tech_key TEXT NOT NULL REFERENCES techniques ON DELETE CASCADE,
    job_id TEXT NOT NULL REFERENCES researches ON DELETE CASCADE,
    term TEXT NOT NULL,
    funcao TEXT NOT NULL,
    excerto TEXT NOT NULL,
    estado TEXT NOT NULL,
    citation_id TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT '',
    index_id TEXT NOT NULL DEFAULT '',
    row_id TEXT NOT NULL DEFAULT '',
    excerpt_hash TEXT NOT NULL,
    UNIQUE (tech_key, funcao, index_id, row_id, excerpt_hash)
);
CREATE INDEX idx_tc_tech ON technique_concepts (tech_key);
CREATE INDEX idx_tc_job ON technique_concepts (job_id);
CREATE INDEX idx_occ_tech ON tec_occurrences (tech_key, funcao);
CREATE INDEX idx_occ_func ON tec_occurrences (funcao, estado);
CREATE INDEX idx_occ_job ON tec_occurrences (job_id);
"""


def _db_path(path: Path | None) -> Path:
    return path if path is not None else config.TEC_CATALOG_DB


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@contextmanager
def _connection(db: Path, *, create: bool = False) -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(db, timeout=5.0)) as con:
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA synchronous=NORMAL")
        version = con.execute("PRAGMA user_version").fetchone()[0]
        if version == 0 and create and not con.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
            con.executescript(f"BEGIN;{SCHEMA_SQL}PRAGMA user_version={VERSION};COMMIT;")
        elif version != VERSION:
            raise ValueError(f"Esquema TEC {version} incompatível.")
        yield con


def _prune_orphans(con: sqlite3.Connection) -> None:
    con.execute(
        "DELETE FROM techniques WHERE NOT EXISTS ("
        "  SELECT 1 FROM technique_concepts tc WHERE tc.tech_key = techniques.tech_key"
        ") AND NOT EXISTS ("
        "  SELECT 1 FROM tec_occurrences o WHERE o.tech_key = techniques.tech_key"
        ")"
    )


def _remove(con: sqlite3.Connection, job_id: str) -> None:
    con.execute("DELETE FROM researches WHERE job_id = ?", (job_id,))
    _prune_orphans(con)


def clear_all(*, db_path: Path | None = None) -> None:
    db = _db_path(db_path)
    with _LOCK:
        if db.is_file():
            with _connection(db) as con, con:
                con.execute("DELETE FROM researches")
                con.execute("DELETE FROM techniques")


def remove_research(job_id: str, *, db_path: Path | None = None) -> None:
    db = _db_path(db_path)
    with _LOCK:
        if db.is_file():
            with _connection(db) as con, con:
                _remove(con, job_id)


def _tech_state(label: dict[str, Any]) -> str:
    st = str(label.get("estado") or "").strip().lower()
    if st in ("conferida", "incerta", "indisponivel"):
        return st
    return "incerta" if label.get("incerto") else "conferida"


def ingest_research(job_id: str, data: dict[str, Any], *, db_path: Path | None = None) -> dict[str, int]:
    """Ingere técnicas (Nível 1: bloco `tecnicas_conscienciologia`; Nível 2: `inventarios` + funções TEC)."""
    counts = {"techniques": 0, "concepts": 0, "occurrences": 0}
    if not isinstance(data, dict) or data.get("status") != "done":
        return counts
    res = data.get("result") or {}
    if not isinstance(res, dict):
        return counts
    main_term = str(data.get("term") or "").strip()
    settings = data.get("settings") or {}
    blocks = res.get("blocos") or {}
    inventarios = res.get("inventarios") or {}

    # Determina status TEC agregado da pesquisa
    inv_values = [v for v in inventarios.values() if isinstance(v, dict)] if isinstance(inventarios, dict) else []
    examined = sum(int(v.get("examined") or 0) for v in inv_values)
    pending = sum(int(v.get("pending") or 0) for v in inv_values)
    has_tec = any(bool(v.get("tecVersion")) for v in inv_values)
    has_block_items = any(
        bool(((bmap.get("tecnicas_conscienciologia") or {}).get("itens")) if isinstance(bmap, dict) else False)
        for bmap in (blocks.values() if isinstance(blocks, dict) else ())
    )
    if has_tec:
        status_tec = "tec_concluido" if pending == 0 and all(v.get("state") == "concluido" for v in inv_values if v.get("tecVersion")) else "tec_parcial"
    elif inv_values:
        status_tec = "inventario_sem_tec"
    elif has_block_items:
        status_tec = "bloco"
    else:
        status_tec = "sem_tecnicas"

    seen_keys: set[str] = set()
    db = _db_path(db_path)
    with _LOCK:
        db.parent.mkdir(parents=True, exist_ok=True)
        with _connection(db, create=True) as con, con:
            _remove(con, job_id)
            con.execute(
                "INSERT INTO researches (job_id, term, status_tec, examined, pending, indexed_at) VALUES (?, ?, ?, ?, ?, ?)",
                (job_id, main_term, status_tec, examined, pending, time.time()),
            )
            # Nível 1: bloco tecnicas_conscienciologia (custo zero)
            if isinstance(blocks, dict):
                for term, bmap in blocks.items():
                    if not isinstance(bmap, dict):
                        continue
                    blk = bmap.get("tecnicas_conscienciologia")
                    if not isinstance(blk, dict) or "markdown" in blk:
                        continue
                    selected_sense = acepcao.resolved_sense(term, settings, main_term=main_term, result=res) or ""
                    for it in blk.get("itens") or []:
                        if not isinstance(it, dict):
                            continue
                        if it.get("sustentacao") == "indisponivel":
                            continue
                        name = str(it.get("titulo") or "").strip()
                        key = norm(name)
                        if not key:
                            continue
                        con.execute("INSERT OR IGNORE INTO techniques (tech_key, canonical_name) VALUES (?, ?)", (key, name))
                        seen_keys.add(key)
                        con.execute(
                            "INSERT OR REPLACE INTO technique_concepts "
                            "(job_id, tech_key, term, acepcao, role, vinculo, procedimento, origin) "
                            "VALUES (?, ?, ?, ?, ?, ?, '', 'bloco')",
                            (job_id, key, str(term), selected_sense, str(it.get("rotulo") or "").strip(), str(it.get("texto") or "").strip()),
                        )
                        counts["concepts"] += 1

            # Nível 2: inventários e funções TEC
            if isinstance(inventarios, dict):
                for term, inv in inventarios.items():
                    if not isinstance(inv, dict):
                        continue
                    inv_sense = str(inv.get("acepcao") or "").strip()
                    for item in inv.get("itens") or []:
                        if not isinstance(item, dict):
                            continue
                        name = str(item.get("nome") or "").strip()
                        key = norm(name)
                        if not key:
                            continue
                        con.execute("INSERT OR IGNORE INTO techniques (tech_key, canonical_name) VALUES (?, ?)", (key, name))
                        seen_keys.add(key)
                        con.execute(
                            "INSERT OR REPLACE INTO technique_concepts "
                            "(job_id, tech_key, term, acepcao, role, vinculo, procedimento, origin) "
                            "VALUES (?, ?, ?, ?, '', ?, ?, 'inventario')",
                            (job_id, key, str(term), inv_sense, str(item.get("vinculo") or "").strip(), str(item.get("procedimento") or "").strip()),
                        )
                        counts["concepts"] += 1
                        for ev in item.get("evidencias") or []:
                            if not isinstance(ev, dict):
                                continue
                            for alias in ev.get("nomesEquivalentes") or []:
                                if not isinstance(alias, dict):
                                    continue
                                aname = str(alias.get("nome") or "").strip()
                                if aname and norm(aname) != key:
                                    con.execute(
                                        "INSERT OR IGNORE INTO technique_aliases (tech_key, alias_name, excerpt, job_id) "
                                        "VALUES (?, ?, ?, ?)",
                                        (key, aname, str(alias.get("excerto") or "").strip(), job_id),
                                    )
                            for label in ev.get("tec") or []:
                                if not isinstance(label, dict):
                                    continue
                                funcao = str(label.get("funcao") or "").strip().lower()
                                excerto = str(label.get("excerto") or "").strip()
                                if funcao not in TEC_FUNCTIONS or not excerto:
                                    continue
                                estado = _tech_state(label)
                                idx = str(ev.get("indexId") or "").strip().lower()
                                row_id = str(ev.get("row") if ev.get("row") is not None else "")
                                digest = _digest(plain(excerto))
                                cur = con.execute(
                                    "INSERT OR IGNORE INTO tec_occurrences "
                                    "(tech_key, job_id, term, funcao, excerto, estado, citation_id, source, index_id, row_id, excerpt_hash) "
                                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                    (
                                        key, job_id, str(term), funcao, excerto, estado,
                                        str(ev.get("citation") or ""), str(ev.get("source") or idx),
                                        idx, row_id, digest,
                                    ),
                                )
                                if cur.rowcount:
                                    counts["occurrences"] += 1
    counts["techniques"] = len(seen_keys)
    return counts


def ingest_after_done(job_id: str) -> None:
    """Hook leve para `pipeline.AFTER_DONE` e rotas pós-pesquisa."""
    try:
        data = pipeline.read_snapshot(job_id)
        if data:
            ingest_research(job_id, data)
    except Exception:  # noqa: BLE001 — nunca interrompe a conclusão da pesquisa
        log.warning("Catálogo TEC: falha ao ingerir pesquisa %s", job_id, exc_info=True)


def rebuild_all(*, reports_dir: Path | None = None, db_path: Path | None = None) -> dict[str, Any]:
    """Reconstrói atomicamente `tec_catalog.sqlite3` a partir de todas as pesquisas concluídas em `reports/`."""
    root = reports_dir if reports_dir is not None else pipeline.REPORTS_DIR
    db = _db_path(db_path)
    with _LOCK:
        db.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix="tec-catalog-", dir=db.parent) as folder:
            candidate = Path(folder) / "candidate.sqlite3"
            with _connection(candidate, create=True):
                pass
            if root.is_dir():
                for source in sorted(root.iterdir()):
                    snapshot = source / "result.json"
                    if not pipeline._valid_id(source.name) or not snapshot.is_file():
                        continue
                    try:
                        data = json.loads(snapshot.read_text(encoding="utf-8"))
                    except (FileNotFoundError, OSError, json.JSONDecodeError):
                        continue
                    if not (schema.atual(data) or schema.legado(data)) or data.get("status") != "done":
                        continue
                    ingest_research(source.name, data, db_path=candidate)
            with _connection(candidate) as con:
                con.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('bootstrapped', '1')")
                con.commit()
                if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or con.execute("PRAGMA foreign_key_check").fetchone():
                    raise ValueError("Catálogo TEC temporário inválido.")
                con.execute("PRAGMA journal_mode=DELETE")
            candidate.replace(db)
        return stats(db_path=db)


def ensure_initialized(*, reports_dir: Path | None = None, db_path: Path | None = None) -> None:
    db = _db_path(db_path)
    with _LOCK:
        if db.is_file():
            try:
                with _connection(db) as con:
                    row = con.execute("SELECT value FROM meta WHERE key = 'bootstrapped'").fetchone()
                    if row and row[0] == "1":
                        return
            except Exception:  # noqa: BLE001 — esquema antigo ou sem meta: reconstrói
                pass
        rebuild_all(reports_dir=reports_dir, db_path=db)


def stats(*, db_path: Path | None = None) -> dict[str, Any]:
    db = _db_path(db_path)
    empty = {
        "researches": 0, "techniques": 0, "concepts": 0, "occurrences": 0,
        "byFunction": dict.fromkeys(TEC_FUNCTIONS, 0), "updatedAt": None,
    }
    with _LOCK:
        if not db.is_file():
            return empty
        with _connection(db) as con:
            by_fn = dict.fromkeys(TEC_FUNCTIONS, 0)
            for fn, cnt in con.execute("SELECT funcao, COUNT(*) FROM tec_occurrences GROUP BY funcao").fetchall():
                if fn in by_fn:
                    by_fn[fn] = int(cnt)
            return {
                "researches": int(con.execute("SELECT COUNT(*) FROM researches").fetchone()[0]),
                "techniques": int(con.execute("SELECT COUNT(*) FROM techniques").fetchone()[0]),
                "concepts": int(con.execute("SELECT COUNT(DISTINCT term) FROM technique_concepts").fetchone()[0]),
                "occurrences": int(con.execute("SELECT COUNT(*) FROM tec_occurrences").fetchone()[0]),
                "byFunction": by_fn,
                "updatedAt": con.execute("SELECT MAX(indexed_at) FROM researches").fetchone()[0],
            }


def list_techniques(*, q: str = "", funcao: str = "", db_path: Path | None = None) -> list[dict[str, Any]]:
    db = _db_path(db_path)
    q_norm = norm(q)
    fn_clean = funcao.strip().lower()
    with _LOCK:
        if not db.is_file():
            return []
        with _connection(db) as con:
            rows = con.execute("SELECT tech_key, canonical_name FROM techniques ORDER BY canonical_name COLLATE NOCASE").fetchall()
            out: list[dict[str, Any]] = []
            for r in rows:
                tkey = r["tech_key"]
                cname = r["canonical_name"]
                aliases = [a[0] for a in con.execute("SELECT alias_name FROM technique_aliases WHERE tech_key = ?", (tkey,)).fetchall()]
                terms = [t[0] for t in con.execute("SELECT DISTINCT term FROM technique_concepts WHERE tech_key = ? ORDER BY term", (tkey,)).fetchall()]
                funcs = [f[0] for f in con.execute("SELECT DISTINCT funcao FROM tec_occurrences WHERE tech_key = ?", (tkey,)).fetchall()]
                occ_count = int(con.execute("SELECT COUNT(*) FROM tec_occurrences WHERE tech_key = ?", (tkey,)).fetchone()[0])
                if fn_clean and fn_clean not in funcs:
                    continue
                if q_norm:
                    hay = " ".join([tkey, norm(cname), *(norm(a) for a in aliases), *(norm(t) for t in terms)])
                    if q_norm not in hay:
                        continue
                out.append({
                    "key": tkey,
                    "name": cname,
                    "aliases": aliases,
                    "concepts": terms,
                    "conceptCount": len(terms),
                    "functions": [f for f in TEC_FUNCTIONS if f in funcs],
                    "functionCount": len(funcs),
                    "occurrenceCount": occ_count,
                })
            return out


def get_technique(tech_key: str, *, db_path: Path | None = None) -> dict[str, Any] | None:
    db = _db_path(db_path)
    key = norm(tech_key)
    with _LOCK:
        if not db.is_file():
            return None
        with _connection(db) as con:
            row = con.execute("SELECT tech_key, canonical_name FROM techniques WHERE tech_key = ?", (key,)).fetchone()
            if row is None:
                return None
            aliases = [
                {"name": r["alias_name"], "excerpt": r["excerpt"], "jobId": r["job_id"]}
                for r in con.execute("SELECT alias_name, excerpt, job_id FROM technique_aliases WHERE tech_key = ? ORDER BY alias_name", (key,)).fetchall()
            ]
            concepts = [
                {
                    "jobId": r["job_id"], "term": r["term"], "acepcao": r["acepcao"],
                    "role": r["role"], "vinculo": r["vinculo"], "procedimento": r["procedimento"], "origin": r["origin"],
                }
                for r in con.execute(
                    "SELECT job_id, term, acepcao, role, vinculo, procedimento, origin "
                    "FROM technique_concepts WHERE tech_key = ? ORDER BY term, origin",
                    (key,),
                ).fetchall()
            ]
            by_fn: dict[str, list[dict[str, Any]]] = {f: [] for f in TEC_FUNCTIONS}
            for r in con.execute(
                "SELECT id, job_id, term, funcao, excerto, estado, citation_id, source, index_id, row_id "
                "FROM tec_occurrences WHERE tech_key = ? ORDER BY funcao, source, row_id",
                (key,),
            ).fetchall():
                if r["funcao"] in by_fn:
                    by_fn[r["funcao"]].append({
                        "id": r["id"], "jobId": r["job_id"], "term": r["term"], "funcao": r["funcao"],
                        "excerto": r["excerto"], "estado": r["estado"], "citationId": r["citation_id"],
                        "source": r["source"], "indexId": r["index_id"], "row": r["row_id"],
                    })
            missing = [f for f in TEC_FUNCTIONS if not by_fn[f]]
            return {
                "key": row["tech_key"],
                "name": row["canonical_name"],
                "aliases": aliases,
                "concepts": concepts,
                "occurrencesByFunction": by_fn,
                "missingFunctions": missing,
                "coveredCount": len(TEC_FUNCTIONS) - len(missing),
                "totalFunctions": len(TEC_FUNCTIONS),
            }


def list_occurrences(*, funcao: str = "", q: str = "", estado: str = "", limit: int = 200,
                     db_path: Path | None = None) -> list[dict[str, Any]]:
    db = _db_path(db_path)
    fn_clean = funcao.strip().lower()
    st_clean = estado.strip().lower()
    q_norm = norm(q)
    clauses: list[str] = []
    params: list[Any] = []
    if fn_clean:
        clauses.append("o.funcao = ?")
        params.append(fn_clean)
    if st_clean:
        clauses.append("o.estado = ?")
        params.append(st_clean)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with _LOCK:
        if not db.is_file():
            return []
        with _connection(db) as con:
            rows = con.execute(
                f"SELECT o.*, t.canonical_name FROM tec_occurrences o "
                f"JOIN techniques t ON t.tech_key = o.tech_key {where} "
                f"ORDER BY o.funcao, t.canonical_name COLLATE NOCASE, o.id DESC LIMIT ?",
                [*params, max(1, min(limit, 500)) * (3 if q_norm else 1)],
            ).fetchall()
            out: list[dict[str, Any]] = []
            for r in rows:
                if q_norm:
                    hay = " ".join([r["tech_key"], norm(r["canonical_name"]), norm(r["term"]), norm(r["excerto"])])
                    if q_norm not in hay:
                        continue
                out.append({
                    "id": r["id"], "techKey": r["tech_key"], "technique": r["canonical_name"],
                    "jobId": r["job_id"], "term": r["term"], "funcao": r["funcao"],
                    "excerto": r["excerto"], "estado": r["estado"], "citationId": r["citation_id"],
                    "source": r["source"], "indexId": r["index_id"], "row": r["row_id"],
                })
                if len(out) >= limit:
                    break
            return out


def coverage(*, db_path: Path | None = None) -> list[dict[str, Any]]:
    db = _db_path(db_path)
    with _LOCK:
        if not db.is_file():
            return []
        with _connection(db) as con:
            rows = con.execute(
                "SELECT r.job_id, r.term, r.status_tec, r.examined, r.pending, r.indexed_at, "
                "(SELECT COUNT(DISTINCT tc.tech_key) FROM technique_concepts tc WHERE tc.job_id = r.job_id) AS tech_count, "
                "(SELECT COUNT(*) FROM tec_occurrences o WHERE o.job_id = r.job_id) AS occ_count "
                "FROM researches r ORDER BY r.job_id DESC"
            ).fetchall()
            return [
                {
                    "jobId": r["job_id"], "term": r["term"], "statusTec": r["status_tec"],
                    "examined": int(r["examined"]), "pending": int(r["pending"]),
                    "techniquesCount": int(r["tech_count"]), "occurrencesCount": int(r["occ_count"]),
                    "indexedAt": r["indexed_at"],
                }
                for r in rows
            ]

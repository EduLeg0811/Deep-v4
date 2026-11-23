"""Ontologia Viva do Modo BOT (`data/ontology.sqlite3`, Fase 3 — PLANO_MODO_BOT_ONTOLOGICO.md).

Consolida automaticamente definições, afirmações verificadas, arestas tipadas e evidências de cada pesquisa
Deep Research concluída em um índice SQLite local (WAL) consultável em milissegundos pelo BOT.
"""
from __future__ import annotations

import logging
import re
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from .. import config, pipeline
from ..citations import ids_in
from ..textutil import norm, plain

log = logging.getLogger("deepresearch.bot.ontology")

_WRITE_LOCK = threading.Lock()

BLOCK_TO_EDGE: dict[str, str] = {
    "taxologia": "e_tipo_de",
    "desambiguacao": "distingue_de",
    "antonimologia": "opoe_se_a",
    "criteriologia": "exige",
    "efeitologia": "produz",
    "holossomatologia": "atua_em",
    "tecnicas_conscienciologia": "aplica_via",
    "paratecnologia": "aplica_via",
    "relacoes": "relaciona_com",
}

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS concepts (
    id TEXT PRIMARY KEY,
    term TEXT NOT NULL,
    acepcao TEXT NOT NULL DEFAULT '',
    definologia TEXT,
    last_job_id TEXT NOT NULL,
    corpus_revision TEXT,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS assertions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    concept_id TEXT NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    block_id TEXT NOT NULL,
    titulo TEXT NOT NULL,
    texto TEXT NOT NULL,
    tipo TEXT NOT NULL,
    rotulo TEXT DEFAULT '',
    sustentacao TEXT NOT NULL,
    job_id TEXT NOT NULL,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS edges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_concept TEXT NOT NULL,
    relation_type TEXT NOT NULL,
    target_label TEXT NOT NULL,
    target_concept TEXT,
    description TEXT NOT NULL,
    job_id TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evidence_refs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_type TEXT NOT NULL,
    owner_id INTEGER NOT NULL,
    source_id TEXT NOT NULL,
    row_id TEXT NOT NULL,
    cite_label TEXT,
    excerpt TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_assertions_concept_block ON assertions(concept_id, block_id);
CREATE INDEX IF NOT EXISTS idx_assertions_job ON assertions(job_id);
CREATE INDEX IF NOT EXISTS idx_edges_source ON edges(source_concept, relation_type);
CREATE INDEX IF NOT EXISTS idx_edges_target ON edges(target_concept);
CREATE INDEX IF NOT EXISTS idx_edges_job ON edges(job_id);
CREATE INDEX IF NOT EXISTS idx_evidence_owner ON evidence_refs(owner_type, owner_id);
"""


def _slug(term: str) -> str:
    return re.sub(r"[^\w]+", "-", norm(term)).strip("-")[:80] or "conceito"


def _db_path(path: Path | None = None) -> Path:
    return path if path is not None else config.BOT_ONTOLOGY_DB


def _connect(path: Path | None = None) -> sqlite3.Connection:
    db = _db_path(path)
    db.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db, timeout=3.0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript(SCHEMA_SQL)
    return con


def clear_all(*, db_path: Path | None = None) -> None:
    """Remove todos os registros da Ontologia Viva (usado ao limpar o histórico)."""
    db = _db_path(db_path)
    if not db.is_file():
        return
    with _WRITE_LOCK:
        con = _connect(db_path)
        try:
            with con:
                con.execute("DELETE FROM evidence_refs")
                con.execute("DELETE FROM edges")
                con.execute("DELETE FROM assertions")
                con.execute("DELETE FROM concepts")
        finally:
            con.close()


def remove_research(job_id: str, *, db_path: Path | None = None) -> None:
    """Remove registros pertencentes a `job_id` (idempotente)."""
    with _WRITE_LOCK:
        con = _connect(db_path)
        try:
            with con:
                con.execute(
                    "DELETE FROM evidence_refs WHERE owner_type = 'assertion' "
                    "AND owner_id IN (SELECT id FROM assertions WHERE job_id = ?)",
                    (job_id,),
                )
                con.execute(
                    "DELETE FROM evidence_refs WHERE owner_type = 'edge' "
                    "AND owner_id IN (SELECT id FROM edges WHERE job_id = ?)",
                    (job_id,),
                )
                con.execute("DELETE FROM assertions WHERE job_id = ?", (job_id,))
                con.execute("DELETE FROM edges WHERE job_id = ?", (job_id,))
                con.execute(
                    "DELETE FROM concepts WHERE last_job_id = ? "
                    "AND id NOT IN (SELECT DISTINCT concept_id FROM assertions)",
                    (job_id,),
                )
        finally:
            con.close()


def ingest_research(job_id: str, data: dict[str, Any], *, db_path: Path | None = None) -> dict[str, int]:
    """Indexa os blocos verificados e arestas de uma pesquisa concluída na Ontologia Viva."""
    if not isinstance(data, dict) or data.get("status") != "done":
        return {"concepts": 0, "assertions": 0, "edges": 0}
    res = data.get("result") or {}
    blocos_map = res.get("blocos") or {}
    if not isinstance(blocos_map, dict) or not blocos_map:
        return {"concepts": 0, "assertions": 0, "edges": 0}

    st = data.get("settings") or {}
    acep = str(st.get("acepcao") or "").strip()
    corpus_rev = str(res.get("corpusRevision") or "").strip()
    now = time.time()

    # Mapa de citações [T#] -> registro (canon + citations)
    cits: dict[str, dict[str, Any]] = {}
    for item in (res.get("canon") or {}).get("items") or []:
        if isinstance(item, dict) and item.get("id"):
            cits[str(item["id"])] = item
    for item in res.get("citations") or []:
        if isinstance(item, dict) and item.get("id"):
            cits.setdefault(str(item["id"]), item)

    counts = {"concepts": 0, "assertions": 0, "edges": 0}
    with _WRITE_LOCK:
        con = _connect(db_path)
        try:
            with con:
                # Limpa registros anteriores deste mesmo job_id (reindexação idempotente)
                con.execute(
                    "DELETE FROM evidence_refs WHERE owner_type = 'assertion' "
                    "AND owner_id IN (SELECT id FROM assertions WHERE job_id = ?)",
                    (job_id,),
                )
                con.execute(
                    "DELETE FROM evidence_refs WHERE owner_type = 'edge' "
                    "AND owner_id IN (SELECT id FROM edges WHERE job_id = ?)",
                    (job_id,),
                )
                con.execute("DELETE FROM assertions WHERE job_id = ?", (job_id,))
                con.execute("DELETE FROM edges WHERE job_id = ?", (job_id,))

                for concept_term, bmap in blocos_map.items():
                    if not isinstance(bmap, dict):
                        continue
                    cid = _slug(concept_term)
                    def_sint = str((bmap.get("definologia") or {}).get("sintese") or "").strip()
                    if not def_sint:
                        def_sint = str(((res.get("sinteses") or {}).get(concept_term) or {}).get("sintese", {}).get("texto") or "").strip()

                    con.execute(
                        "INSERT INTO concepts (id, term, acepcao, definologia, last_job_id, corpus_revision, updated_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?) "
                        "ON CONFLICT(id) DO UPDATE SET term=excluded.term, acepcao=excluded.acepcao, "
                        "definologia=COALESCE(NULLIF(excluded.definologia, ''), concepts.definologia), "
                        "last_job_id=excluded.last_job_id, corpus_revision=excluded.corpus_revision, "
                        "updated_at=excluded.updated_at",
                        (cid, concept_term, acep if concept_term == data.get("term") else "", def_sint, job_id, corpus_rev, now),
                    )
                    counts["concepts"] += 1

                    for bid, blk in bmap.items():
                        if not isinstance(blk, dict) or "markdown" in blk:
                            continue
                        for it in blk.get("itens") or []:
                            sust = str(it.get("sustentacao") or "conferida")
                            if sust not in ("conferida", "parcial"):
                                continue
                            texto = str(it.get("texto") or "").strip()
                            titulo = str(it.get("titulo") or "").strip()
                            refs = list(dict.fromkeys(it.get("citacoes") or sorted(ids_in(texto))))
                            if not texto or not refs:
                                continue
                            cur = con.execute(
                                "INSERT INTO assertions (concept_id, block_id, titulo, texto, tipo, rotulo, sustentacao, job_id, created_at) "
                                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                (cid, bid, titulo, texto, str(it.get("tipo") or "descricao"),
                                 str(it.get("rotulo") or ""), sust, job_id, now),
                            )
                            aid = int(cur.lastrowid or 0)
                            counts["assertions"] += 1

                            for ref in refs:
                                crec = cits.get(ref)
                                if not crec:
                                    continue
                                con.execute(
                                    "INSERT INTO evidence_refs (owner_type, owner_id, source_id, row_id, cite_label, excerpt) "
                                    "VALUES ('assertion', ?, ?, ?, ?, ?)",
                                    (aid, str(crec.get("indexId") or crec.get("source") or ""),
                                     str(crec.get("row") if crec.get("row") is not None else ""),
                                     f"{crec.get('source') or ''} · {crec.get('title') or ''}".strip(" ·"),
                                     plain(str(crec.get("text") or ""))[:1100]),
                                )

                            edge_type = BLOCK_TO_EDGE.get(bid)
                            if edge_type and titulo:
                                target_slug = _slug(titulo)
                                ecur = con.execute(
                                    "INSERT INTO edges (source_concept, relation_type, target_label, target_concept, description, job_id) "
                                    "VALUES (?, ?, ?, ?, ?, ?)",
                                    (cid, edge_type, titulo, target_slug, texto, job_id),
                                )
                                eid = int(ecur.lastrowid or 0)
                                counts["edges"] += 1
                                for ref in refs[:2]:
                                    crec = cits.get(ref)
                                    if not crec:
                                        continue
                                    con.execute(
                                        "INSERT INTO evidence_refs (owner_type, owner_id, source_id, row_id, cite_label, excerpt) "
                                        "VALUES ('edge', ?, ?, ?, ?, ?)",
                                        (eid, str(crec.get("indexId") or crec.get("source") or ""),
                                         str(crec.get("row") if crec.get("row") is not None else ""),
                                         f"{crec.get('source') or ''} · {crec.get('title') or ''}".strip(" ·"),
                                         plain(str(crec.get("text") or ""))[:1100]),
                                    )
        finally:
            con.close()
    return counts


def rebuild_all(*, reports_dir: Path | None = None, db_path: Path | None = None) -> dict[str, int]:
    """Reindexa a Ontologia Viva a partir de todas as pesquisas concluídas em `reports/`."""
    root = reports_dir if reports_dir is not None else pipeline.REPORTS_DIR
    totals = {"researches": 0, "concepts": 0, "assertions": 0, "edges": 0}
    if not root.is_dir():
        return totals
    for folder in sorted(root.iterdir()):
        if not folder.is_dir() or not (folder / "result.json").is_file():
            continue
        data = pipeline.load_saved(folder.name)
        if not data or data.get("status") != "done":
            continue
        got = ingest_research(folder.name, data, db_path=db_path)
        if got["assertions"] or got["concepts"]:
            totals["researches"] += 1
            totals["concepts"] += got["concepts"]
            totals["assertions"] += got["assertions"]
            totals["edges"] += got["edges"]
    return totals


def stats(*, db_path: Path | None = None) -> dict[str, Any]:
    db = _db_path(db_path)
    if not db.is_file():
        return {"concepts": 0, "assertions": 0, "edges": 0, "evidences": 0, "updatedAt": None}
    con = _connect(db_path)
    try:
        c = con.execute("SELECT COUNT(*), MAX(updated_at) FROM concepts").fetchone()
        a = con.execute("SELECT COUNT(*) FROM assertions").fetchone()[0]
        e = con.execute("SELECT COUNT(*) FROM edges").fetchone()[0]
        ev = con.execute("SELECT COUNT(*) FROM evidence_refs").fetchone()[0]
        return {
            "concepts": int(c[0] or 0),
            "assertions": int(a or 0),
            "edges": int(e or 0),
            "evidences": int(ev or 0),
            "updatedAt": c[1],
        }
    finally:
        con.close()


def query_ontology(concepts: list[str], *, limit: int = 12, db_path: Path | None = None) -> dict[str, Any]:
    """Consulta rápida multi-salto na Ontologia Viva: devolve resumo estruturado e evidências reais."""
    db = _db_path(db_path)
    if not concepts or not db.is_file():
        return {"summary": "", "excerpts": []}
    slugs = list(dict.fromkeys(_slug(c) for c in concepts if c and c.strip()))
    if not slugs:
        return {"summary": "", "excerpts": []}

    con = _connect(db_path)
    try:
        ph = ",".join("?" * len(slugs))
        found_concepts = con.execute(
            f"SELECT id, term, acepcao, definologia FROM concepts WHERE id IN ({ph})",
            slugs,
        ).fetchall()
        if not found_concepts:
            return {"summary": "", "excerpts": []}

        cids = [row["id"] for row in found_concepts]
        cph = ",".join("?" * len(cids))
        assertions = con.execute(
            f"SELECT id, concept_id, block_id, titulo, texto FROM assertions "
            f"WHERE concept_id IN ({cph}) ORDER BY id DESC LIMIT ?",
            [*cids, limit * 2],
        ).fetchall()
        edges = con.execute(
            f"SELECT id, source_concept, relation_type, target_label, description FROM edges "
            f"WHERE source_concept IN ({cph}) OR target_concept IN ({cph}) LIMIT ?",
            [*cids, *cids, limit],
        ).fetchall()

        summary_lines: list[str] = []
        for c in found_concepts:
            head = f"- **{c['term']}**" + (f" ({c['acepcao']})" if c["acepcao"] else "")
            if c["definologia"]:
                head += f": {c['definologia']}"
            summary_lines.append(head)
        for e in edges[:8]:
            summary_lines.append(f"- Relação ontológica ({e['source_concept']} --{e['relation_type']}--> {e['target_label']}): {e['description']}")

        aids = [row["id"] for row in assertions[:limit]]
        excerpts: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()
        if aids:
            aph = ",".join("?" * len(aids))
            evs = con.execute(
                f"SELECT source_id, row_id, cite_label, excerpt FROM evidence_refs "
                f"WHERE owner_type = 'assertion' AND owner_id IN ({aph})",
                aids,
            ).fetchall()
            for ev in evs:
                key = (str(ev["source_id"]), str(ev["row_id"]))
                if not ev["excerpt"] or key in seen:
                    continue
                seen.add(key)
                row_val: Any = int(ev["row_id"]) if str(ev["row_id"]).isdigit() else ev["row_id"]
                excerpts.append({
                    "indexId": str(ev["source_id"]).lower(),
                    "source": str(ev["cite_label"] or ev["source_id"]).split(" · ")[0],
                    "title": str(ev["cite_label"] or "").partition(" · ")[2],
                    "row": row_val,
                    "text": str(ev["excerpt"]),
                    "via": "ontologia",
                })
                if len(excerpts) >= limit:
                    break

        return {
            "summary": "\n".join(summary_lines[:16]),
            "excerpts": excerpts,
        }
    finally:
        con.close()


def ingest_after_done(job_id: str) -> None:
    """Hook de `pipeline.AFTER_DONE`: indexa pesquisa concluída sem nunca bloquear nem falhar o pipeline."""
    try:
        data = pipeline.load_saved(job_id)
        if data and data.get("status") == "done":
            ingest_research(job_id, data)
    except Exception:  # noqa: BLE001
        log.warning("Ontologia Viva: falha ao indexar %s", job_id, exc_info=True)

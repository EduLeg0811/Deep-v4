"""O banco SQLite local da memória do BOT (`bot/ontology.py`) e do catálogo TEC (`tec/catalog.py`): a conexão com o
esquema conferido, o esvaziamento e a retirada de uma pesquisa."""
from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Banco:
    schema_sql: str
    version: int
    mismatch: Callable[[int], Exception]  # o erro de um arquivo com outro esquema (a versão encontrada)
    lock: threading.RLock
    tables: tuple[str, ...]  # as tabelas que `clear_all` esvazia (as demais caem pelas chaves estrangeiras)
    remove: Callable[[sqlite3.Connection, str], None]  # retira uma pesquisa e o que ficou sem ela

    @contextmanager
    def connection(self, db: Path, *, create: bool = False) -> Iterator[sqlite3.Connection]:
        """Abre `db`; com `create`, cria o esquema num arquivo vazio. Outra versão de esquema: `mismatch`."""
        with closing(sqlite3.connect(db, timeout=5.0)) as con:
            con.row_factory = sqlite3.Row
            con.execute("PRAGMA foreign_keys=ON")
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("PRAGMA synchronous=NORMAL")
            version = con.execute("PRAGMA user_version").fetchone()[0]
            if version == 0 and create and not con.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                con.executescript(f"BEGIN;{self.schema_sql}PRAGMA user_version={self.version};COMMIT;")
            elif version != self.version:
                raise self.mismatch(version)
            yield con

    def clear_all(self, db: Path) -> None:
        with self.lock:
            if db.is_file():
                with self.connection(db) as con, con:
                    for table in self.tables:
                        con.execute(f"DELETE FROM {table}")

    def remove_research(self, db: Path, job_id: str) -> None:
        with self.lock:
            if db.is_file():
                with self.connection(db) as con, con:
                    self.remove(con, job_id)

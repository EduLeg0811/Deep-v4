"""Persistência de pesquisas e revisão das gravações concorrentes."""
from __future__ import annotations

import json
import re
import shutil
import threading
import time
from pathlib import Path
from typing import Any

from .storage import write_json_atomic

JOB_ID_PATTERN = r"^\d{8}-\d{6}-[0-9a-f]{6}$"
_LOCKS = tuple(threading.RLock() for _ in range(64))
_GENERATION_LOCKS = tuple(threading.Lock() for _ in range(64))


class MissingResearch(FileNotFoundError):
    pass


class RevisionConflict(RuntimeError):
    pass


def lock(job_id: str) -> threading.RLock:
    return _LOCKS[hash(job_id) % len(_LOCKS)]


def generation_lock(job_id: str) -> threading.Lock:
    """Serializa gerações do mesmo conjunto editorial sem impedir a exclusão."""
    return _GENERATION_LOCKS[hash(job_id) % len(_GENERATION_LOCKS)]


class ResearchStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    def path(self, job_id: str) -> Path:
        if not re.fullmatch(JOB_ID_PATTERN, job_id):
            raise MissingResearch(job_id)
        return self.root / job_id / "result.json"

    def read(self, job_id: str) -> dict[str, Any] | None:
        try:
            data = json.loads(self.path(job_id).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    def save(self, job_id: str, data: dict[str, Any], *, create: bool = False,
             expected: int | None = None) -> None:
        with lock(job_id):
            current = self.read(job_id)
            if current is None and not create:
                raise MissingResearch(job_id)
            revision = int((current or {}).get("revision") or 0)
            if expected is not None and expected != revision:
                raise RevisionConflict(job_id)
            write_json_atomic(self.path(job_id), {**data, "revision": revision + 1}, indent=1)

    def delete(self, job_id: str) -> bool:
        with lock(job_id):
            folder = self.path(job_id).parent
            if folder.is_dir() and folder.resolve().parent == self.root.resolve():
                shutil.rmtree(folder)
                return True
            return False

    def append_attempt(self, job_id: str, row: dict[str, Any], *, active: bool = False) -> None:
        with lock(job_id):
            path = self.path(job_id)
            if not active and not path.is_file():
                return
            path.parent.mkdir(parents=True, exist_ok=True)
            with (path.parent / "usage-attempts.jsonl").open("a", encoding="utf-8") as handle:
                handle.write(json.dumps({**row, "at": time.time()}, ensure_ascii=False) + "\n")

    def attempts(self, job_id: str) -> list[dict[str, Any]]:
        with lock(job_id):
            try:
                lines = (self.path(job_id).parent / "usage-attempts.jsonl").read_text(encoding="utf-8").splitlines()
            except OSError:
                return []
        rows = []
        for line in lines:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and row.get("attemptId"):
                rows.append(row)
        return rows

"""Persistência atômica de sessões do Modo BOT (`data/chats/<chat_id>.json`)."""
from __future__ import annotations

import json
import re
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from .. import config
from ..storage import write_json_atomic

CHAT_ID_PATTERN = r"^\d{8}-\d{6}-[0-9a-f]{6}$"
_LOCKS = tuple(threading.RLock() for _ in range(32))


class MissingChat(FileNotFoundError):
    pass


def chat_lock(chat_id: str) -> threading.RLock:
    return _LOCKS[hash(chat_id) % len(_LOCKS)]


def new_chat_id() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]


def valid_chat_id(chat_id: str) -> bool:
    return bool(chat_id) and re.fullmatch(CHAT_ID_PATTERN, chat_id) is not None


class ChatStore:
    def __init__(self, root: Path | None = None) -> None:
        self._root = root

    @property
    def root(self) -> Path:
        return self._root if self._root is not None else config.BOT_CHATS_DIR

    def path(self, chat_id: str) -> Path:
        if not valid_chat_id(chat_id):
            raise MissingChat(chat_id)
        return self.root / f"{chat_id}.json"

    def read(self, chat_id: str) -> dict[str, Any] | None:
        try:
            data = json.loads(self.path(chat_id).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    def save(self, chat_id: str, data: dict[str, Any]) -> dict[str, Any]:
        with chat_lock(chat_id):
            path = self.path(chat_id)
            now = datetime.now().isoformat(timespec="seconds")
            payload = {**data, "id": chat_id, "updatedAt": now}
            payload.setdefault("createdAt", now)
            write_json_atomic(path, payload, indent=1)
            return payload

    def delete(self, chat_id: str) -> bool:
        with chat_lock(chat_id):
            try:
                path = self.path(chat_id)
            except MissingChat:
                return False
            if path.is_file() and path.resolve().parent == self.root.resolve():
                path.unlink()
                return True
            return False

    def list(self, research_id: str | None = None) -> list[dict[str, Any]]:
        if not self.root.is_dir():
            return []
        items: list[dict[str, Any]] = []
        for p in sorted(self.root.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
            if not valid_chat_id(p.stem):
                continue
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(data, dict):
                continue
            rids = data.get("researchIds") or []
            if research_id and research_id not in rids:
                continue
            msgs = data.get("messages") or []
            items.append({
                "id": data.get("id") or p.stem,
                "title": data.get("title") or "Nova conversa",
                "mode": data.get("mode") or ("research" if rids else "open"),
                "researchIds": rids,
                "sources": data.get("sources") or [],
                "terms": data.get("terms") or [],
                "style": data.get("style") or "analitico",
                "model": data.get("model") or "",
                "effort": data.get("effort") or "",
                "messageCount": len(msgs),
                "totalCost": round(float(data.get("totalCost") or 0.0), 6),
                "createdAt": data.get("createdAt") or "",
                "updatedAt": data.get("updatedAt") or "",
            })
        return items


def store() -> ChatStore:
    return ChatStore()

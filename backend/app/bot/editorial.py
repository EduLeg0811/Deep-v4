"""Relatos editoriais vinculados a afirmações e trechos preservados do BOT."""
from __future__ import annotations

import json
import threading
from datetime import UTC, datetime
from hashlib import sha256
from typing import Any

from .. import config
from ..citations import CITE_RE
from ..storage import write_json_atomic
from ..textutil import plain

_LOCK = threading.Lock()


def passage_key(rec: dict[str, Any]) -> tuple[str, str, str, str]:
    text = " ".join(plain(str(rec.get("text") or "")).split())
    return (str(rec.get("indexId") or "").lower(), str(rec.get("row") if rec.get("row") is not None else ""),
            str(rec.get("corpusRevision") or ""), sha256(text.encode()).hexdigest())


def _read() -> dict:
    path = config.BOT_CHATS_DIR / "editorial.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def submit(chat: dict, citations: list[dict], index: int, claim_id: str | None, reason: str, alternative: str) -> dict:
    messages = chat["messages"]
    if index >= len(messages) or messages[index].get("role") != "assistant":
        raise LookupError("Resposta ausente.")
    message = messages[index]
    claim = next((item for item in message.get("publishedClaims") or [] if item["id"] == claim_id), None)
    if claim_id and claim is None:
        raise LookupError("Afirmação ausente.")
    refs = set((claim or message).get("citations") or [])
    passages = [rec for rec in citations if rec["id"] in refs]
    statement = str((claim or {"text": message["content"]})["text"])
    question = next((item["content"] for item in reversed(messages[:index]) if item.get("role") == "user"), "")
    scope = message.get("sourcesUsed") or chat.get("sources") or []
    senses = message.get("acepcoes") or []
    key = sha256(json.dumps([question, CITE_RE.sub("", statement).strip(), sorted(scope), sorted(senses),
                             sorted({passage_key(p) for p in passages}), reason], ensure_ascii=False).encode()).hexdigest()
    with _LOCK:
        records = _read()
        if key not in records:
            records[key] = {
                "id": key, "chatId": chat["id"], "messageIndex": index,
                "version": message.get("responseVersion") or "legado", "question": question,
                "statement": statement, "evidence": passages, "scope": scope, "acepcoes": senses,
                "reason": reason, "alternative": alternative, "status": "pendente",
                "createdAt": datetime.now(UTC).isoformat(),
            }
            write_json_atomic(config.BOT_CHATS_DIR / "editorial.json", records, indent=2)
        return records[key]


def list_reports(chat_id: str | None = None) -> list[dict]:
    with _LOCK:
        return [record for record in _read().values() if chat_id is None or record["chatId"] == chat_id]


def review(report_id: str, status: str, note: str) -> dict:
    with _LOCK:
        records = _read()
        record = records[report_id]
        entry = {"status": status, "note": note, "at": datetime.now(UTC).isoformat()}
        record["status"] = status
        record.setdefault("reviews", []).append(entry)
        if status == "aprovado":
            record["regression"] = {
                "id": report_id, "question": record["question"], "scope": record["scope"],
                "acepcoes": record["acepcoes"], "previousStatement": record["statement"],
                "previousEvidence": [passage_key(p) for p in record["evidence"]],
                "expected": note, "suggestedPassage": record["alternative"],
            }
        write_json_atomic(config.BOT_CHATS_DIR / "editorial.json", records, indent=2)
        return record

"""Rotas FastAPI isoladas do Modo BOT (`/api/bot/...`)."""
from __future__ import annotations

import asyncio
import json
import queue
import threading
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Path
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ..config import MODELS, effort_ok, role_model
from .context import MAX_RESEARCHES, build_session_context
from .engine import run_turn
from .prompts import BotStyle
from .store import CHAT_ID_PATTERN, store as chat_store

router = APIRouter(prefix="/api/bot", tags=["bot"])
ChatId = Annotated[str, Path(pattern=CHAT_ID_PATTERN)]


class CreateSessionRequest(BaseModel):
    researchIds: list[str] = Field(min_length=1, max_length=MAX_RESEARCHES)
    style: BotStyle = "analitico"
    model: str | None = None
    effort: str | None = None
    title: str = Field(default="", max_length=120)


class SendMessageRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    style: BotStyle | None = None
    model: str | None = None
    effort: str | None = None
    stream: bool = True


def _validate_model(model: str | None, effort: str | None) -> tuple[str, str]:
    default_model, default_effort = role_model({}, "raciocinio")
    m = model or default_model
    e = effort or default_effort
    if m not in MODELS:
        raise HTTPException(400, f"Modelo inválido. Use: {', '.join(MODELS)}")
    if not effort_ok(m, e):
        raise HTTPException(400, f"Esforço de raciocínio inválido para {m}: {e}.")
    return m, e


@router.post("/sessions")
def create_session(payload: CreateSessionRequest) -> dict[str, Any]:
    model, effort = _validate_model(payload.model, payload.effort)
    try:
        ctx = build_session_context(payload.researchIds)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from None
    from .store import new_chat_id

    cid = new_chat_id()
    saved = chat_store().save(cid, {
        "title": payload.title.strip() or f"Conversa · {', '.join(ctx.terms[:2])}",
        "researchIds": ctx.research_ids,
        "terms": ctx.terms,
        "style": payload.style,
        "model": model,
        "effort": effort,
        "messages": [],
        "totalCost": 0.0,
    })
    return {"session": saved, "citations": []}


@router.get("/sessions")
def list_sessions(researchId: str | None = None) -> dict[str, Any]:
    return {"items": chat_store().list(research_id=researchId)}


@router.get("/sessions/{chat_id}")
def get_session(chat_id: ChatId) -> dict[str, Any]:
    session = chat_store().read(chat_id)
    if session is None:
        raise HTTPException(404, "Conversa não encontrada.")
    exported: list[dict[str, Any]] = []
    try:
        ctx = build_session_context(session.get("researchIds") or [])
        used = {cid for m in session.get("messages") or [] for cid in (m.get("citations") or [])}
        exported = [ctx.by_id[cid] for cid in sorted(used, key=lambda x: int(x[1:]) if x[1:].isdigit() else 9999)
                    if cid in ctx.by_id]
    except ValueError:
        exported = []
    return {"session": session, "citations": exported}


@router.delete("/sessions/{chat_id}")
def delete_session(chat_id: ChatId) -> dict[str, Any]:
    return {"ok": chat_store().delete(chat_id)}


@router.post("/sessions/{chat_id}/messages")
async def send_message(chat_id: ChatId, payload: SendMessageRequest) -> Any:
    session = chat_store().read(chat_id)
    if session is None:
        raise HTTPException(404, "Conversa não encontrada.")
    model, effort = _validate_model(payload.model or session.get("model"), payload.effort or session.get("effort"))

    if not payload.stream:
        try:
            return await asyncio.to_thread(
                run_turn, chat_id, payload.question, style=payload.style, model=model, effort=effort,
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(502, f"Falha ao responder: {exc}") from exc

    events_q: queue.Queue[tuple[str, Any] | None] = queue.Queue()

    def worker() -> None:
        try:
            res = run_turn(
                chat_id,
                payload.question,
                style=payload.style,
                model=model,
                effort=effort,
                on_status=lambda msg: events_q.put(("status", {"message": msg})),
            )
            events_q.put(("done", res))
        except Exception as exc:  # noqa: BLE001
            events_q.put(("error", {"detail": str(exc)}))
        finally:
            events_q.put(None)

    threading.Thread(target=worker, name=f"bot-{chat_id[-6:]}", daemon=True).start()

    async def stream():
        while True:
            item = await asyncio.to_thread(events_q.get)
            if item is None:
                break
            ev, data = item
            yield f"event: {ev}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

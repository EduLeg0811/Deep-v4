"""Rotas FastAPI isoladas do Modo BOT (`/api/bot/...`)."""
from __future__ import annotations

import asyncio
import io
import json
import queue
import threading
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Path
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

from .. import acepcao, fontes, mainserver as ms
from ..config import MODELS, active_template, effort_ok, role_model
from . import editorial
from .benchmark import append_log, clear_logs, log_path, log_stats, read_logs, runner as benchmark_runner
from .compare import VectorStoreMode, run_compare, run_judge
from .engine import in_scope, run_turn
from .mini_funnel import BOT_DEFAULT_SOURCES
from .prompts import BotStyle
from .store import CHAT_ID_PATTERN, store as chat_store

router = APIRouter(prefix="/api/bot", tags=["bot"])
ChatId = Annotated[str, Path(pattern=CHAT_ID_PATTERN)]


class CreateSessionRequest(BaseModel):
    sources: list[str] = Field(default_factory=list, max_length=80)
    acepcao: str | None = Field(default=None, max_length=320)
    style: BotStyle = "analitico"
    model: str | None = None
    effort: str | None = None
    title: str = Field(default="", max_length=120)


class SendMessageRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    style: BotStyle | None = None
    model: str | None = None
    effort: str | None = None
    lexLimit: int | None = Field(default=None, ge=10, le=200)
    semLimit: int | None = Field(default=None, ge=10, le=200)
    candidateBudget: int | None = Field(default=None, ge=20, le=250)
    resultLimit: int | None = Field(default=None, ge=6, le=80)
    minRelevance: float | None = Field(default=None, ge=0.5, le=9.0)
    stream: bool = True


class EditorialReportRequest(BaseModel):
    messageIndex: int = Field(ge=0)
    claimId: str | None = Field(default=None, max_length=64)
    reason: Literal["fonte_inadequada", "sentido_trocado", "item_omitido"]
    alternative: str = Field(default="", max_length=4000)


class EditorialReviewRequest(BaseModel):
    status: Literal["aprovado", "recusado"]
    note: str = Field(min_length=1, max_length=4000)


class CompareHistoryItem(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=12000)


class CompareRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    history: list[CompareHistoryItem] = Field(default_factory=list, max_length=20)
    model: str | None = None
    effort: str | None = None
    vectorStore: VectorStoreMode = "default"
    vectorMaxResults: int = Field(default=24, ge=1, le=50)


class JudgeRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    botAnswer: str = Field(min_length=1, max_length=30000)
    standardAnswer: str = Field(min_length=1, max_length=30000)
    model: str | None = None
    effort: str | None = None


class BenchmarkLogRequest(BaseModel):
    origin: Literal["manual", "batch"] = "manual"
    question: str = Field(min_length=1, max_length=2000)
    style: BotStyle = "analitico"
    sources: list[str] = Field(default_factory=list, max_length=80)
    bot: dict[str, Any] = Field(default_factory=dict)
    standard: dict[str, Any] = Field(default_factory=dict)
    judge: dict[str, Any] | None = None


class BenchmarkStartRequest(BaseModel):
    count: int = Field(default=5, ge=1, le=20)
    sources: list[str] = Field(default_factory=list, max_length=80)
    styles: list[BotStyle] = Field(default_factory=lambda: ["analitico", "enciclopedico", "autopesquisa"])
    vectorStores: list[VectorStoreMode] = Field(default_factory=lambda: ["default"])
    botModel: str | None = None
    botEffort: str | None = None
    compareModel: str | None = None
    compareEffort: str | None = None
    runJudge: bool = True
    grid: bool = False  # grade 2×2: Vector Store × Mini-Funil cruzado com prompt padrão × Grounded


def _validate_model(model: str | None, effort: str | None) -> tuple[str, str]:
    default_model, default_effort = role_model({}, "raciocinio")
    m = model or default_model
    e = effort or default_effort
    if m not in MODELS:
        raise HTTPException(400, f"Modelo inválido. Use: {', '.join(MODELS)}")
    if not effort_ok(m, e):
        raise HTTPException(400, f"Esforço de raciocínio inválido para {m}: {e}.")
    return m, e


def _selecao(sources: list[str]) -> list[str]:
    """As fontes pedidas, validadas no catálogo; lista vazia = as fontes padrão do BOT."""
    if not sources:
        return []
    try:
        return fontes.validar(sources)
    except fontes.SelecaoFontes as exc:
        raise HTTPException(422, exc.detalhe()) from None
    except ms.SERVICE_ERRORS as exc:
        raise HTTPException(502, f"Catálogo de fontes indisponível: {exc}") from exc


def _fontes_da_sessao(chat_id: str, session: dict[str, Any]) -> dict[str, Any]:
    """A conversa com as fontes nos IDs oficiais: os antigos de correspondência clara trocados uma vez (e a conversa
    regravada); a Enciclopédia antiga (`ec`, `ec_authors`) pede uma nova conversa, com nova seleção."""
    old = [str(s) for s in session.get("sources") or []]
    new, retiradas = fontes.migrar(old)
    if retiradas:
        raise HTTPException(409, {"motivo": "retirada", "ids": retiradas, "mensagem":
                                  "Esta conversa usa a Enciclopédia anterior, que não está mais disponível. Abra uma "
                                  "conversa nova e escolha as fontes de novo; a Enciclopédia agora é a Seleta."})
    if new != old:
        session = chat_store().save(chat_id, {**session, "sources": new})
    return session


@router.post("/sessions")
def create_session(payload: CreateSessionRequest) -> dict[str, Any]:
    from .store import new_chat_id

    model, effort = _validate_model(payload.model, payload.effort)
    sources = _selecao(payload.sources)
    cid = new_chat_id()
    saved = chat_store().save(cid, {
        "title": payload.title.strip() or "Conversa aberta",
        "mode": "open",
        "sources": sources,
        "acepcao": payload.acepcao.strip() if payload.acepcao is not None else None,
        "terms": [],
        "style": payload.style,
        "model": model,
        "effort": effort,
        "messages": [],
        "liveCitations": [],
        "totalCost": 0.0,
    })
    return {"session": saved, "citations": []}


@router.get("/sessions")
def list_sessions() -> dict[str, Any]:
    return {"items": chat_store().list()}


@router.get("/sessions/{chat_id}")
def get_session(chat_id: ChatId) -> dict[str, Any]:
    session = chat_store().read(chat_id)
    if session is None:
        raise HTTPException(404, "Conversa não encontrada.")
    by_id = {str(rec["id"]): rec for rec in session.get("liveCitations") or [] if isinstance(rec, dict) and rec.get("id")}
    used = {cid for m in session.get("messages") or [] for cid in (*(m.get("citations") or []), *(m.get("retrievedIds") or []))}
    session_sources = session.get("sources") or []
    scope_st = {"sources": session_sources} if session_sources else {}
    allowed = set(acepcao.resolve_scope(scope_st, default_sources=list(BOT_DEFAULT_SOURCES))["sources"])
    exported = [by_id[cid] for cid in sorted(used, key=lambda x: int(x[1:]) if x[1:].isdigit() else 9999)
                if cid in by_id and in_scope(by_id[cid], allowed)]
    return {"session": session, "citations": exported}


@router.delete("/sessions/{chat_id}")
def delete_session(chat_id: ChatId) -> dict[str, Any]:
    return {"ok": chat_store().delete(chat_id)}


@router.post("/sessions/{chat_id}/editorial")
def post_editorial(chat_id: ChatId, payload: EditorialReportRequest) -> dict[str, Any]:
    chat = get_session(chat_id)
    try:
        return editorial.submit(chat["session"], chat["citations"], payload.messageIndex,
                                payload.claimId, payload.reason, payload.alternative.strip())
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from None


@router.get("/editorial")
def get_editorial(chatId: str | None = None) -> dict[str, Any]:
    return {"items": editorial.list_reports(chatId)}


@router.patch("/editorial/{report_id}")
def patch_editorial(report_id: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$")],
                    payload: EditorialReviewRequest) -> dict[str, Any]:
    if not payload.note.strip():
        raise HTTPException(400, "Informe o parecer.")
    try:
        return editorial.review(report_id, payload.status, payload.note.strip())
    except KeyError:
        raise HTTPException(404, "Relato editorial ausente.") from None


@router.get("/sessions/{chat_id}/docx")
def export_session_docx(chat_id: ChatId) -> Response:
    """Exporta a conversa do BOT e os trechos citados `[T#]` para um documento Word (.docx)."""
    import docx

    payload = get_session(chat_id)
    session = payload["session"]
    citations = payload["citations"]
    tpl = active_template("caderno")
    doc = docx.Document(str(tpl)) if tpl.is_file() else docx.Document()
    # Limpa corpo do template preservando estilos, cabeçalho e rodapé
    for p in list(doc.paragraphs):
        p._element.getparent().remove(p._element)
    doc.add_heading(str(session.get("title") or "Conversa com o BOT"), level=1)
    terms = session.get("terms") or []
    meta_bits = [
        f"Estilo: {session.get('style') or 'analitico'}",
        *(["Conceitos: " + ", ".join(terms)] if terms else []),
        *(["Obras: " + ", ".join(session["sources"])] if session.get("sources") else []),
        f"Atualizado em: {session.get('updatedAt') or ''}",
    ]
    doc.add_paragraph(" · ".join(b for b in meta_bits if b))

    for msg in session.get("messages") or []:
        role = "Pergunta" if msg.get("role") == "user" else "Resposta"
        doc.add_heading(role, level=2)
        for para in str(msg.get("content") or "").split("\n\n"):
            if para.strip():
                doc.add_paragraph(para.strip())

    if citations:
        doc.add_heading("Trechos citados do corpus", level=2)
        for cit in citations:
            header = f"[{cit.get('id')}] " + " · ".join(
                str(x) for x in (cit.get("source"), cit.get("title")) if x
            )
            p = doc.add_paragraph()
            p.add_run(header).bold = True
            doc.add_paragraph(str(cit.get("text") or ""))

    buf = io.BytesIO()
    doc.save(buf)
    filename = f"conversa-bot-{chat_id}.docx"
    return Response(
        buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/compare")
async def post_compare(payload: CompareRequest) -> dict[str, Any]:
    model, effort = _validate_model(payload.model, payload.effort)
    try:
        return await asyncio.to_thread(
            run_compare,
            payload.question,
            history=[m.model_dump() for m in payload.history],
            model=model,
            effort=effort,
            vector_store_mode=payload.vectorStore,
            vector_max_results=payload.vectorMaxResults,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    except Exception as exc:
        raise HTTPException(502, f"Falha na Responses API: {exc}") from exc


@router.post("/judge")
async def post_judge(payload: JudgeRequest) -> dict[str, Any]:
    model, effort = _validate_model(payload.model, payload.effort)
    try:
        return await asyncio.to_thread(
            run_judge,
            payload.question,
            bot_answer=payload.botAnswer,
            standard_answer=payload.standardAnswer,
            model=model,
            effort=effort,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    except Exception as exc:
        raise HTTPException(502, f"Falha ao avaliar respostas: {exc}") from exc


@router.get("/benchmark/status")
def get_benchmark_status() -> dict[str, Any]:
    return benchmark_runner.status()


@router.get("/benchmark/logs")
def get_benchmark_logs(limit: int = 30) -> dict[str, Any]:
    return {"stats": log_stats(), "items": read_logs(limit=max(1, min(200, limit)))}


@router.get("/benchmark/logs/download")
def download_benchmark_logs() -> Response:
    target = log_path()
    content = target.read_text(encoding="utf-8") if target.is_file() else ""
    return Response(
        content,
        media_type="application/x-ndjson; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="bot_benchmark_log.jsonl"'},
    )


@router.post("/benchmark/log")
def post_benchmark_log(payload: BenchmarkLogRequest) -> dict[str, Any]:
    saved = append_log(payload.model_dump())
    return {"ok": True, "entry": saved, "stats": log_stats()}


@router.delete("/benchmark/logs")
def delete_benchmark_logs() -> dict[str, Any]:
    removed = clear_logs()
    return {"ok": True, "removed": removed, "stats": log_stats()}


@router.post("/benchmark/start")
def post_benchmark_start(payload: BenchmarkStartRequest) -> dict[str, Any]:
    b_model, b_effort = _validate_model(payload.botModel, payload.botEffort)
    c_model, c_effort = _validate_model(payload.compareModel or b_model, payload.compareEffort or b_effort)
    return benchmark_runner.start(
        count=payload.count,
        sources=_selecao(payload.sources) or None,
        styles=payload.styles,
        vector_stores=payload.vectorStores,
        bot_model=b_model,
        bot_effort=b_effort,
        compare_model=c_model,
        compare_effort=c_effort,
        run_judge_flag=payload.runJudge,
        grid=payload.grid,
    )


@router.post("/benchmark/cancel")
def post_benchmark_cancel() -> dict[str, Any]:
    return {"ok": True, "job": benchmark_runner.cancel()}


@router.post("/sessions/{chat_id}/messages")
async def send_message(chat_id: ChatId, payload: SendMessageRequest) -> Any:
    session = chat_store().read(chat_id)
    if session is None:
        raise HTTPException(404, "Conversa não encontrada.")
    _fontes_da_sessao(chat_id, session)
    model, effort = _validate_model(payload.model or session.get("model"), payload.effort or session.get("effort"))

    funnel_cfg = {
        k: v for k, v in (
            ("lexLimit", payload.lexLimit),
            ("semLimit", payload.semLimit),
            ("candidateBudget", payload.candidateBudget),
            ("resultLimit", payload.resultLimit),
            ("minRelevance", payload.minRelevance),
        ) if v is not None
    } or None

    if not payload.stream:
        try:
            return await asyncio.to_thread(
                run_turn, chat_id, payload.question, style=payload.style, model=model, effort=effort,
                funnel_cfg=funnel_cfg,
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        except Exception as exc:
            raise HTTPException(502, f"Falha ao responder: {exc}") from exc

    events_q: queue.Queue[tuple[str, Any] | None] = queue.Queue()
    cancel_ev = threading.Event()

    class _BotStreamCancelled(RuntimeError):
        pass

    def _check_abort() -> None:
        if cancel_ev.is_set():
            raise _BotStreamCancelled("Conexão SSE encerrada pelo cliente.")

    def worker() -> None:
        import contextvars

        def _run_in_ctx() -> dict[str, Any]:
            ms.set_cancel_check(_check_abort)
            return run_turn(
                chat_id,
                payload.question,
                style=payload.style,
                model=model,
                effort=effort,
                funnel_cfg=funnel_cfg,
                on_status=lambda msg: events_q.put(("status", {"message": msg})) if not cancel_ev.is_set() else None,
            )

        try:
            res = contextvars.copy_context().run(_run_in_ctx)
            if not cancel_ev.is_set():
                events_q.put(("done", res))
        except _BotStreamCancelled:
            pass
        except Exception as exc:  # noqa: BLE001
            if not cancel_ev.is_set():
                events_q.put(("error", {"detail": str(exc)}))
        finally:
            events_q.put(None)

    threading.Thread(target=worker, name=f"bot-{chat_id[-6:]}", daemon=True).start()

    async def stream():
        try:
            while True:
                item = await asyncio.to_thread(events_q.get)
                if item is None:
                    break
                ev, data = item
                yield f"event: {ev}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
        finally:
            cancel_ev.set()

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

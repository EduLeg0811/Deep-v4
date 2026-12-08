"""API do DeepResearch (porta 8020). Orquestra o MainServer (porta 8000).

Aqui só a montagem: o app, a subida, a guarda de origem e host, e as rotas de cada módulo `routes_*`."""
from __future__ import annotations

import contextlib
import logging
import re
import threading

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import __version__, pipeline, routes_research, routes_sistema
from .config import BOT_ENABLED, TEC_ENABLED
from .research_store import generation_lock, lock as _lock
from .routes_caderno import build_router as _build_caderno_router
from .routes_corpus import build_router as _build_corpus_router
from .routes_graph import build_router as _build_graph_router
from .routes_template import build_router as _build_template_router
from .routes_research import DOCX_STALE, decisions_cache_mode, docx_ready, refresh_outputs, save_revision, saved_for_update

logging.basicConfig(level=logging.INFO, format="%(levelname)s:%(name)s:%(message)s")
log = logging.getLogger("deepresearch")


def _warm_vocab() -> None:
    """1.5.000: o vocabulário do corpus (a família pelo radical da porteira) carrega em segundo plano ao subir, para a
    primeira porteira não esperar (~10 s). Sem o MainServer, nada: a família fica só com o tesauro."""
    def warm() -> None:
        try:
            from . import contagens

            contagens.warm_vocab()
        except Exception:  # noqa: BLE001
            log.info("Vocabulário do corpus não carregado na subida (MainServer fora do ar?)")

    threading.Thread(target=warm, name="warm-vocab", daemon=True).start()


@contextlib.asynccontextmanager
async def _lifespan(_app: FastAPI):
    recovered = pipeline.recover_interrupted_jobs()
    if recovered:
        log.info("Checkpoints interrompidos recuperados na subida: %d", recovered)
    _warm_vocab()
    yield


app = FastAPI(title="DeepResearch", version=__version__, lifespan=_lifespan)

# Só a própria máquina: o backend inicia pesquisas (gasta IA), apaga e abre arquivos. Uma página de outro
# site aberta no navegador não pode chamá-lo — nem com requisições "simples", que o CORS não bloqueia.
_LOCAL_ORIGIN = r"https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?"
app.add_middleware(
    CORSMiddleware, allow_origin_regex=_LOCAL_ORIGIN, allow_methods=["*"], allow_headers=["*"], allow_credentials=True
)


# Host próprio: barra o "DNS rebinding" (site externo apontando seu domínio para 127.0.0.1), cujos GETs
# do mesmo site nem enviam Origin. "testserver" é o host do TestClient.
_LOCAL_HOST = r"(localhost|127\.0\.0\.1|\[::1\]|testserver)(:\d+)?"


@app.middleware("http")
async def local_only(request: Request, call_next):
    origin = request.headers.get("origin")
    if origin and not re.fullmatch(_LOCAL_ORIGIN, origin):
        return JSONResponse({"detail": "Origem não permitida."}, status_code=403)
    if not re.fullmatch(_LOCAL_HOST, request.headers.get("host", ""), re.I):
        return JSONResponse({"detail": "Host não permitido."}, status_code=403)
    return await call_next(request)


if BOT_ENABLED:
    from .bot.ontology import ingest_after_done as _ingest_ontology
    from .bot.routes import router as _bot_router

    app.include_router(_bot_router)
    pipeline.AFTER_DONE.append(_ingest_ontology)

if TEC_ENABLED:
    from .tec import ingest_after_done as _ingest_tec, router as _tec_router

    app.include_router(_tec_router)
    pipeline.AFTER_DONE.append(_ingest_tec)


app.include_router(routes_sistema.router)
app.include_router(_build_corpus_router())
app.include_router(routes_research.router)

app.include_router(_build_caderno_router(
    generation_lock=generation_lock,
    file_lock=_lock,
    saved_for_update=saved_for_update,
    save_revision=save_revision,
    refresh_outputs=refresh_outputs,
    docx_stale_name=DOCX_STALE,
))
app.include_router(_build_template_router(docx_ready=docx_ready))

_graph_router, _prefetch_graph, _graph_saver = _build_graph_router(
    file_lock=_lock,
    saved_for_update=saved_for_update,
    save_revision=save_revision,
    refresh_outputs=refresh_outputs,
    decisions_cache=decisions_cache_mode,
    docx_stale_name=DOCX_STALE,
)
app.include_router(_graph_router)
pipeline.AFTER_DONE.append(_prefetch_graph)

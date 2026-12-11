"""Application factory: builds the FastAPI app and its services.

Run locally:  uv run uvicorn app.main:app --reload
API docs:     http://localhost:8000/docs
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from qdrant_client import QdrantClient
from sqlalchemy import text

from app.api import admin, auth, chat, documents
from app.core.config import Settings, get_settings
from app.core.db import make_engine, make_session_factory
from app.core.security import RateLimiter
from app.ingestion.pipeline import recover_interrupted
from app.llm.embeddings import Embedder, FastEmbedEmbedder
from app.llm.providers import LLMProvider, build_provider
from app.rag.vector_store import VectorStore
from app.services import Services
from app.storage import LocalFileStorage

log = logging.getLogger("nora")


def build_services(
    settings: Settings,
    *,
    embedder: Embedder | None = None,
    llm: LLMProvider | None = None,
    qdrant: QdrantClient | None = None,
) -> Services:
    engine = make_engine(settings.database_url)
    embedder = embedder or FastEmbedEmbedder(
        settings.embedding_model, cache_dir=settings.embedding_cache_dir
    )
    if qdrant is None:
        qdrant = (
            QdrantClient(url=settings.qdrant_url)
            if settings.qdrant_url
            else QdrantClient(path=settings.qdrant_path)
        )
    return Services(
        settings=settings,
        session_factory=make_session_factory(engine),
        embedder=embedder,
        vector_store=VectorStore(qdrant, settings.qdrant_collection, embedder.dimension),
        llm=llm or build_provider(settings),
        storage=LocalFileStorage(settings.files_dir),
        login_limiter=RateLimiter(settings.login_rate_per_minute),
        chat_limiter=RateLimiter(settings.chat_rate_per_minute),
    )


def create_app(services: Services | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if app.state.services is None:
            app.state.services = build_services(get_settings())
        svc: Services = app.state.services
        app.state.settings = svc.settings
        app.state.session_factory = svc.session_factory
        recovered = recover_interrupted(svc)
        if recovered:
            log.warning("%d interrupted document versions marked as error", recovered)
        yield

    settings = services.settings if services else get_settings()
    app = FastAPI(
        title="NORA API",
        description="Network of Organizational Resources & Assistance — HR knowledge assistant",
        version="0.1.0",
        lifespan=lifespan,
        # Interactive docs are handy in development; hide them in production.
        docs_url=None if settings.environment == "production" else "/docs",
        redoc_url=None,
        openapi_url=None if settings.environment == "production" else "/openapi.json",
    )
    app.state.services = services

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.exception_handler(Exception)
    async def unhandled(_: Request, exc: Exception):
        # Log the details, but never send stack traces or internals to the client.
        log.exception("unhandled error", exc_info=exc)
        return JSONResponse({"detail": "Erro interno"}, status_code=500)

    @app.get("/health", tags=["health"])
    def health(request: Request):
        svc: Services = request.app.state.services
        checks = {}
        try:
            with svc.session_factory() as db:
                db.execute(text("SELECT 1"))
            checks["database"] = "ok"
        except Exception:
            checks["database"] = "error"
        try:
            svc.vector_store.search([0.0] * svc.vector_store.dimension, ["health"], 1)
            checks["vector_store"] = "ok"
        except Exception:
            checks["vector_store"] = "error"
        ok = all(v == "ok" for v in checks.values())
        return JSONResponse({"status": "ok" if ok else "degraded", **checks}, 200 if ok else 503)

    for router in (auth.router, documents.router, chat.router, admin.router):
        app.include_router(router)
    return app


app = create_app()

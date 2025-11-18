"""FastAPI application factory."""

from __future__ import annotations

import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api import admin, auth, chat, health
from app.cache import close_redis
from app.config import get_settings
from app.db.session import dispose_engine
from app.logging import configure_logging, get_logger
from app.metrics import record_request, render_latest

log = get_logger(__name__)
STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    settings = get_settings()

    # Fail fast: never serve production traffic with shipped default secrets.
    if settings.is_production and settings.insecure_defaults:
        raise RuntimeError(
            "Refusing to start in production with default secrets: "
            f"{', '.join(settings.insecure_defaults)}. Set them to real values."
        )

    log.info(
        "startup",
        env=settings.app_env,
        llm_provider=settings.llm_provider,
        embedding_provider=settings.embedding_provider,
        auth_enabled=settings.auth_enabled,
    )
    yield
    await dispose_engine()
    await close_redis()
    log.info("shutdown")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging()

    app = FastAPI(
        title="AI Customer Support Agent",
        version=__version__,
        description=(
            "Multi-channel AI support agent: tool calling over Postgres, RAG over "
            "help docs, confidence-based human handoff, conversation memory, rate "
            "limiting, and an admin dashboard."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list or ["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def bind_request_context(request: Request, call_next):  # type: ignore[no-untyped-def]
        request_id = request.headers.get("X-Request-ID", uuid.uuid4().hex[:12])
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id, path=request.url.path)
        start = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id

        if settings.metrics_enabled:
            # Label by the route template, not the raw path, to keep cardinality
            # bounded (e.g. /admin/conversations/{conversation_id}).
            route = request.scope.get("route")
            template = getattr(route, "path", None) or "unmatched"
            record_request(request.method, template, response.status_code,
                           time.perf_counter() - start)
        return response

    @app.get("/metrics", include_in_schema=False)
    async def metrics() -> Response:
        payload, content_type = render_latest()
        return Response(content=payload, media_type=content_type)

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(chat.router)
    app.include_router(admin.router)

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

        @app.get("/", include_in_schema=False)
        async def index() -> RedirectResponse:
            return RedirectResponse(url="/static/index.html")

        @app.get("/admin", include_in_schema=False)
        async def admin_ui() -> RedirectResponse:
            return RedirectResponse(url="/static/admin.html")

    return app


app = create_app()

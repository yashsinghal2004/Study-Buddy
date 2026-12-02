"""FastAPI application factory: wiring only. Behaviour lives in routers/, services and domain."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import APIRouter, Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from study_buddy import __version__
from study_buddy.api.deps import require_api_key
from study_buddy.api.errors import install_error_handlers
from study_buddy.api.middleware import install_middleware
from study_buddy.api.routers import account, documents, health, progress, quizzes
from study_buddy.api.routers import auth as auth_router
from study_buddy.bootstrap import build_container
from study_buddy.config import Settings, get_settings
from study_buddy.observability.logging import configure_logging
from study_buddy.observability.tracing import setup_tracing
from study_buddy.services import StudyBuddyService

log = logging.getLogger("study_buddy.api")


def create_app(
    settings: Settings | None = None, service: StudyBuddyService | None = None
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_json)
    holder: dict[str, Any] = {}

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = settings
        if service is not None:
            app.state.service = service
        else:
            container = build_container(settings)
            holder["repo"] = container.repo
            app.state.service = container.service
            app.state.auth = container.auth
        app.state.repo = holder.get("repo")
        log.info(
            "startup complete",
            extra={"provider": settings.llm_provider, "auth": settings.auth_enabled},
        )
        yield
        if "repo" in holder:
            holder["repo"].dispose()

    app = FastAPI(
        title="Study Buddy API",
        version=__version__,
        description="RAG-grounded quiz generation with grading and spaced repetition.",
        lifespan=lifespan,
    )
    setup_tracing(settings.otel_endpoint, settings.otel_service_name, app)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["*"],
            allow_headers=["*"],
        )
    install_middleware(app, settings)
    install_error_handlers(app)

    app.include_router(health.router)
    v1 = APIRouter(prefix="/v1", dependencies=[Depends(require_api_key)])
    v1.include_router(account.router)
    if settings.auth_enabled:
        v1.include_router(auth_router.router)
    for module in (documents, quizzes, progress):
        v1.include_router(module.router)
    app.include_router(v1)
    return app

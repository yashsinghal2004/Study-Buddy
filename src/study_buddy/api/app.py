"""FastAPI application factory."""

import logging
import secrets
import time
import uuid
from collections import defaultdict, deque
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, File, Header, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from study_buddy import __version__
from study_buddy.api.schemas import GradeRequest, QuizCreated, QuizPublic
from study_buddy.config import Settings, get_settings
from study_buddy.domain.models import GradeResult
from study_buddy.exceptions import StudyBuddyError, UnauthorizedError
from study_buddy.llm.factory import build_llm
from study_buddy.observability import metrics
from study_buddy.observability.logging import configure_logging, request_id_var
from study_buddy.persistence.repository import DocumentInfo, Repository, TopicProgress
from study_buddy.rag.retrieval import Embedder
from study_buddy.services import QuizRequest, StudyBuddyService

log = logging.getLogger("study_buddy.api")
_OPEN_PATHS = {"/health/live", "/health/ready", "/metrics", "/docs", "/openapi.json", "/redoc"}


def _build_embedder(settings: Settings) -> Embedder | None:
    if not settings.embedding_model:
        return None
    from study_buddy.rag.embedding import FastEmbedEmbedder

    return FastEmbedEmbedder(settings.embedding_model)


def create_app(
    settings: Settings | None = None, service: StudyBuddyService | None = None
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_json)
    repo_holder: dict[str, Repository] = {}

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if service is not None:
            app.state.service = service
        else:
            repo = Repository(settings.database_url)
            repo_holder["repo"] = repo
            app.state.service = StudyBuddyService(
                settings=settings,
                llm=build_llm(settings),
                repo=repo,
                embedder=_build_embedder(settings),
            )
        app.state.repo = repo_holder.get("repo")
        log.info("startup complete", extra={"provider": settings.llm_provider})
        yield
        if "repo" in repo_holder:
            repo_holder["repo"].dispose()

    app = FastAPI(
        title="Study Buddy API",
        version=__version__,
        description="RAG-grounded quiz generation with grading and spaced repetition.",
        lifespan=lifespan,
    )
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    # -- middleware ---------------------------------------------------------------------------
    hits: dict[str, deque[float]] = defaultdict(deque)

    @app.middleware("http")
    async def observe(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        token = request_id_var.set(rid)
        start = time.perf_counter()
        try:
            if request.url.path not in _OPEN_PATHS:
                client = request.client.host if request.client else "unknown"
                window = hits[client]
                now = time.monotonic()
                while window and now - window[0] > 60:
                    window.popleft()
                if len(window) >= settings.rate_limit_per_minute:
                    return _error("rate_limited", "Too many requests.", 429, rid)
                window.append(now)
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        elapsed = time.perf_counter() - start
        route = getattr(request.scope.get("route"), "path", "unmatched")
        metrics.HTTP_REQUESTS.labels(request.method, route, response.status_code).inc()
        metrics.HTTP_LATENCY.labels(request.method, route).observe(elapsed)
        response.headers["x-request-id"] = rid
        log.info(
            "request",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "ms": round(elapsed * 1000, 1),
                "request_id": rid,
            },
        )
        return response

    @app.exception_handler(StudyBuddyError)
    async def handle_domain_error(_: Request, exc: StudyBuddyError) -> JSONResponse:
        return _error(exc.code, str(exc), exc.status_code, request_id_var.get())

    # -- routes -------------------------------------------------------------------------------
    def svc(request: Request) -> StudyBuddyService:
        return request.app.state.service

    def require_api_key(x_api_key: Annotated[str | None, Header()] = None) -> None:
        expected = settings.api_key
        if expected is None:
            return
        if x_api_key is None or not secrets.compare_digest(
            x_api_key.encode(), expected.get_secret_value().encode()
        ):
            raise UnauthorizedError("Missing or invalid API key.")

    ServiceDep = Annotated[StudyBuddyService, Depends(svc)]  # noqa: N806

    @app.get("/health/live", tags=["ops"])
    async def live() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.get("/health/ready", tags=["ops"])
    async def ready(request: Request) -> JSONResponse:
        repo: Repository | None = request.app.state.repo
        try:
            if repo is not None:
                repo.ping()
        except Exception:
            log.exception("readiness check failed")
            return JSONResponse({"status": "unavailable"}, status_code=503)
        return JSONResponse({"status": "ready"})

    @app.get("/metrics", tags=["ops"], include_in_schema=False)
    async def prometheus() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    v1 = APIRouter(prefix="/v1", dependencies=[Depends(require_api_key)])

    @v1.post("/documents", response_model=DocumentInfo, status_code=201, tags=["documents"])
    async def upload_document(
        service: ServiceDep, file: Annotated[UploadFile, File()]
    ) -> DocumentInfo:
        limit = settings.max_upload_mb * 1024 * 1024
        data = await file.read(limit + 1)
        return await service.ingest_document(file.filename or "upload.txt", data)

    @v1.get("/documents", response_model=list[DocumentInfo], tags=["documents"])
    async def list_documents(service: ServiceDep) -> list[DocumentInfo]:
        return await service.list_documents()

    @v1.post("/quizzes", response_model=QuizCreated, status_code=201, tags=["quizzes"])
    async def create_quiz(body: QuizRequest, service: ServiceDep) -> QuizCreated:
        outcome = await service.create_quiz(body)
        return QuizCreated(
            quiz=QuizPublic.from_quiz(outcome.quiz), stats=outcome.stats, warnings=outcome.warnings
        )

    @v1.get("/quizzes/{quiz_id}", response_model=QuizPublic, tags=["quizzes"])
    async def get_quiz(quiz_id: str, service: ServiceDep) -> QuizPublic:
        return QuizPublic.from_quiz(await service.get_quiz(quiz_id))

    @v1.post("/quizzes/{quiz_id}/grade", response_model=GradeResult, tags=["quizzes"])
    async def grade_quiz(quiz_id: str, body: GradeRequest, service: ServiceDep) -> GradeResult:
        return await service.grade(quiz_id, body.answers)

    @v1.get("/progress", response_model=list[TopicProgress], tags=["learning"])
    async def progress(service: ServiceDep) -> list[TopicProgress]:
        return await service.progress()

    app.include_router(v1)
    app.state.started_at = datetime.now(UTC)
    return app


def _error(code: str, message: str, status: int, request_id: str) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code, "message": message, "request_id": request_id}}, status_code=status
    )

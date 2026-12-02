"""One error envelope for every failure: {"error": {"code", "message", "request_id"}}."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from study_buddy.exceptions import StudyBuddyError
from study_buddy.observability.logging import request_id_var


def error_response(code: str, message: str, status: int, request_id: str) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code, "message": message, "request_id": request_id}}, status_code=status
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(StudyBuddyError)
    async def handle_domain_error(_: Request, exc: StudyBuddyError) -> JSONResponse:
        return error_response(exc.code, str(exc), exc.status_code, request_id_var.get())

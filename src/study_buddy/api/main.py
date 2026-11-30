"""ASGI entrypoint: `uvicorn study_buddy.api.main:app` or the `study-buddy-api` script."""

from __future__ import annotations

import os

import uvicorn

from study_buddy.api.app import create_app

app = create_app()


def run() -> None:
    uvicorn.run(
        "study_buddy.api.main:app",
        host=os.getenv("HOST", "0.0.0.0"),  # noqa: S104 - container-friendly default
        port=int(os.getenv("PORT", "8000")),
        log_config=None,
    )

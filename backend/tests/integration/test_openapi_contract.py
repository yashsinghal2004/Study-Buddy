from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load_exporter():  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(
        "export_openapi", ROOT / "scripts/export_openapi.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_committed_openapi_matches_the_code() -> None:
    """The frontend's generated types come from openapi.json: it must never drift from the API."""
    exporter = _load_exporter()
    committed = (ROOT / "openapi.json").read_text(encoding="utf-8")
    assert committed == exporter.build_schema(), "run `make openapi` and commit the result"


def test_contract_exposes_what_the_frontend_needs() -> None:
    import json

    spec = json.loads((ROOT / "openapi.json").read_text(encoding="utf-8"))
    for path in ("/v1/me", "/v1/config", "/v1/quizzes", "/v1/quizzes/stream", "/v1/account/delete"):
        assert path in spec["paths"], path
    for schema in (
        "QuizPublic",
        "QuizSummary",
        "GradeResult",
        "TopicProgress",
        "Me",
        "PublicConfig",
    ):
        assert schema in spec["components"]["schemas"], schema

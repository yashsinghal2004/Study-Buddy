from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect

from study_buddy.config import Settings
from study_buddy.llm.fake import FakeLLM
from study_buddy.persistence.repository import Base, Repository
from study_buddy.services import StudyBuddyService

ROOT = Path(__file__).resolve().parents[2]
NOTES = "Photosynthesis converts light energy into chemical energy inside the chloroplast."


def _alembic_config(url: str):  # type: ignore[no-untyped-def]
    from alembic.config import Config

    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def test_alembic_head_matches_models(tmp_path: Path) -> None:
    """The migration chain must produce exactly the schema the ORM expects (no drift)."""
    pytest.importorskip("alembic")
    from alembic import command
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    url = f"sqlite:///{tmp_path / 'migrated.db'}"
    command.upgrade(_alembic_config(url), "head")
    engine = create_engine(url)
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []
    assert set(Base.metadata.tables) <= set(inspect(engine).get_table_names())

    repo = Repository(url, create_schema=False)  # app runs against the migrated schema
    repo.create_user("u1", "x@example.com", "hash")
    assert repo.get_user_by_email("x@example.com") is not None
    repo.dispose()


def test_downgrade_is_reversible(tmp_path: Path) -> None:
    pytest.importorskip("alembic")
    from alembic import command

    url = f"sqlite:///{tmp_path / 'down.db'}"
    cfg = _alembic_config(url)
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    assert set(inspect(create_engine(url)).get_table_names()) <= {"alembic_version"}


async def test_mcp_tools_are_read_only_and_user_scoped(settings: Settings) -> None:
    pytest.importorskip("mcp")
    from study_buddy.mcp_server import build_server, resolve_user

    repo = Repository(settings.database_url)
    service = StudyBuddyService(settings=settings, llm=FakeLLM(), repo=repo)
    owner = resolve_user(settings, None)
    info = await service.ingest_document(owner, "bio.txt", NOTES.encode())
    server = build_server(service, owner)

    tools = {t.name: t for t in await server.list_tools()}
    assert set(tools) == {"list_documents", "search_notes", "get_due_topics", "get_progress"}
    for t in tools.values():  # the SDK exposes camelCase (v1) or snake_case (v2) attributes
        hint = t.annotations
        assert hint is not None
        assert getattr(hint, "read_only_hint", None) or getattr(hint, "readOnlyHint", None)

    result = await server.call_tool(
        "search_notes", {"document_id": info.id, "query": "chloroplast"}
    )
    assert "chloroplast" in str(result).lower()

    stranger = build_server(service, "someone-else")
    with pytest.raises(Exception, match="Error executing tool"):
        await stranger.call_tool("search_notes", {"document_id": info.id, "query": "chloroplast"})
    repo.dispose()


def test_mcp_identity_requires_token_when_auth_enabled(settings: Settings) -> None:
    from study_buddy.auth import security
    from study_buddy.exceptions import ConfigurationError
    from study_buddy.mcp_server import resolve_user

    secure = Settings.model_validate(
        {**settings.model_dump(), "auth_enabled": True, "jwt_secret": "k" * 40}
    )
    with pytest.raises(ConfigurationError):
        resolve_user(secure, None)
    token = security.issue_token("u42", "k" * 40, 5)
    assert resolve_user(secure, token) == "u42"

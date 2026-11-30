from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from study_buddy.api.app import create_app
from study_buddy.config import Settings


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="test",
        llm_provider="fake",
        llm_retry_wait_s=0,
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        rate_limit_per_minute=1000,
    )


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.fixture
def make_settings(settings: Settings) -> Callable[..., Settings]:
    """Return a validated copy of the test settings with overrides applied."""

    def _make(**overrides: object) -> Settings:
        return Settings.model_validate({**settings.model_dump(), **overrides})

    return _make

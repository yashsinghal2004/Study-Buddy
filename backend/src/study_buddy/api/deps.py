"""Request-scoped dependencies shared by the routers."""

from __future__ import annotations

import asyncio
import secrets
from typing import Annotated

from fastapi import Depends, Header, Request

from study_buddy.auth import security
from study_buddy.auth.service import AuthService
from study_buddy.config import Settings
from study_buddy.exceptions import UnauthorizedError
from study_buddy.persistence.repository import Repository
from study_buddy.services import StudyBuddyService


def get_settings_dep(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_service(request: Request) -> StudyBuddyService:
    service: StudyBuddyService = request.app.state.service
    return service


def get_auth_service(request: Request) -> AuthService:
    auth: AuthService = request.app.state.auth
    return auth


def require_api_key(
    settings: Annotated[Settings, Depends(get_settings_dep)],
    x_api_key: Annotated[str | None, Header()] = None,
) -> None:
    expected = settings.api_key
    if expected is None:
        return
    if x_api_key is None or not secrets.compare_digest(
        x_api_key.encode(), expected.get_secret_value().encode()
    ):
        raise UnauthorizedError("Missing or invalid API key.")


async def current_user(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings_dep)],
    authorization: Annotated[str | None, Header()] = None,
) -> str:
    """The acting user. With AUTH_ENABLED=false everyone is the single user "public"."""
    if not settings.auth_enabled:
        return security.PUBLIC_USER
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token or settings.jwt_secret is None:
        raise UnauthorizedError("Missing bearer token.")
    user_id = security.decode_token(token, settings.jwt_secret.get_secret_value())
    repo: Repository | None = request.app.state.repo
    if repo is not None and not await asyncio.to_thread(repo.user_exists, user_id):
        raise UnauthorizedError("Account no longer exists.")
    return user_id


SettingsDep = Annotated[Settings, Depends(get_settings_dep)]
ServiceDep = Annotated[StudyBuddyService, Depends(get_service)]
AuthDep = Annotated[AuthService, Depends(get_auth_service)]
UserDep = Annotated[str, Depends(current_user)]

"""Credentials endpoints. Only mounted when AUTH_ENABLED=true."""

from __future__ import annotations

from fastapi import APIRouter, Response

from study_buddy.api.deps import AuthDep, SettingsDep, UserDep
from study_buddy.auth.service import Credentials, PasswordChange, TokenResponse
from study_buddy.exceptions import UnauthorizedError

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=TokenResponse, status_code=201)
async def register(body: Credentials, auth: AuthDep, settings: SettingsDep) -> TokenResponse:
    if not settings.allow_registration:
        raise UnauthorizedError("Registration is disabled.")
    return await auth.register(body)


@router.post("/login", response_model=TokenResponse)
async def login(body: Credentials, auth: AuthDep) -> TokenResponse:
    return await auth.login(body)


@router.post("/password", status_code=204)
async def change_password(body: PasswordChange, auth: AuthDep, user: UserDep) -> Response:
    await auth.change_password(user, body)
    return Response(status_code=204)

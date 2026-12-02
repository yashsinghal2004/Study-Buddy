"""Who am I, what does this deployment support, and erase my data."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response

from study_buddy.api.deps import ServiceDep, SettingsDep, UserDep
from study_buddy.api.schemas import Me, PublicConfig
from study_buddy.auth.service import AuthService, PasswordConfirm
from study_buddy.exceptions import ConflictError

router = APIRouter(tags=["account"])


@router.get("/config", response_model=PublicConfig)
async def public_config(settings: SettingsDep) -> PublicConfig:
    """Lets a client decide between a login screen and going straight into the app."""
    return PublicConfig(
        auth_enabled=settings.auth_enabled,
        allow_registration=settings.allow_registration and settings.auth_enabled,
    )


@router.get("/me", response_model=Me)
async def me(request: Request, user: UserDep, settings: SettingsDep) -> Me:
    email = None
    if settings.auth_enabled:
        auth: AuthService = request.app.state.auth
        email = await auth.email_of(user)
    return Me(user_id=user, email=email, auth_enabled=settings.auth_enabled)


@router.post("/account/delete", status_code=204)
async def delete_account(
    body: PasswordConfirm,
    request: Request,
    user: UserDep,
    service: ServiceDep,
    settings: SettingsDep,
) -> Response:
    """Permanently erase the account and all of its notes, quizzes and history."""
    if not settings.auth_enabled:
        raise ConflictError("There are no accounts in single-user mode.")
    auth: AuthService = request.app.state.auth
    await auth.confirm_password(user, body.password)
    await service.purge_user(user)
    return Response(status_code=204)

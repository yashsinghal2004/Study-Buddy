"""Registration and login."""

from __future__ import annotations

import asyncio
import re
from uuid import uuid4

from pydantic import BaseModel, Field

from study_buddy.auth import security
from study_buddy.config import Settings
from study_buddy.exceptions import UnauthorizedError
from study_buddy.observability import metrics
from study_buddy.persistence.repository import Repository

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Credentials(BaseModel):
    email: str = Field(min_length=5, max_length=254, pattern=_EMAIL_RE.pattern)
    password: str = Field(min_length=10, max_length=128)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)


class PasswordConfirm(BaseModel):
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105 - OAuth2 token type, not a secret
    expires_in: int


class AuthService:
    def __init__(self, settings: Settings, repo: Repository) -> None:
        self._s = settings
        self._repo = repo

    def _token(self, user_id: str) -> TokenResponse:
        assert self._s.jwt_secret is not None
        return TokenResponse(
            access_token=security.issue_token(
                user_id, self._s.jwt_secret.get_secret_value(), self._s.jwt_ttl_minutes
            ),
            expires_in=self._s.jwt_ttl_minutes * 60,
        )

    async def register(self, creds: Credentials) -> TokenResponse:
        user_id = uuid4().hex[:12]
        hashed = await asyncio.to_thread(security.hash_password, creds.password)
        await asyncio.to_thread(
            self._repo.create_user, user_id, creds.email.strip().casefold(), hashed
        )
        metrics.AUTH_EVENTS.labels("registered").inc()
        return self._token(user_id)

    async def login(self, creds: Credentials) -> TokenResponse:
        user = await asyncio.to_thread(self._repo.get_user_by_email, creds.email.strip().casefold())
        ok = await asyncio.to_thread(
            security.verify_password, creds.password, user.password_hash if user else None
        )
        if not (user and ok):
            metrics.AUTH_EVENTS.labels("login_failed").inc()
            raise UnauthorizedError("Invalid email or password.")
        metrics.AUTH_EVENTS.labels("login_ok").inc()
        return self._token(user.id)

    async def confirm_password(self, user_id: str, password: str) -> None:
        """Re-authenticate before sensitive actions (change password, delete account)."""
        user = await asyncio.to_thread(self._repo.get_user, user_id)
        ok = await asyncio.to_thread(
            security.verify_password, password, user.password_hash if user else None
        )
        if not (user and ok):
            metrics.AUTH_EVENTS.labels("reauth_failed").inc()
            raise UnauthorizedError("Password is incorrect.")

    async def change_password(self, user_id: str, change: PasswordChange) -> None:
        await self.confirm_password(user_id, change.current_password)
        hashed = await asyncio.to_thread(security.hash_password, change.new_password)
        await asyncio.to_thread(self._repo.update_password, user_id, hashed)
        metrics.AUTH_EVENTS.labels("password_changed").inc()

    async def email_of(self, user_id: str) -> str | None:
        user = await asyncio.to_thread(self._repo.get_user, user_id)
        return user.email if user else None

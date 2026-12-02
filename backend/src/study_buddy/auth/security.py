"""Password hashing (stdlib scrypt) and JWT issue/verify."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import time

import jwt

from study_buddy.exceptions import UnauthorizedError

PUBLIC_USER = "public"
_ALG = "HS256"
_N, _R, _P = 2**14, 8, 1


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(digest).decode()


def verify_password(password: str, stored: str | None) -> bool:
    """Constant-work verify; a missing user is checked against a dummy hash (no timing oracle)."""
    if not stored:
        stored = _DUMMY
    try:
        _, salt_b64, digest_b64 = stored.split("$")
        salt, expected = base64.b64decode(salt_b64), base64.b64decode(digest_b64)
    except ValueError:
        return False
    actual = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P)
    return hmac.compare_digest(actual, expected) and stored is not _DUMMY


_DUMMY = hash_password("not-a-real-password")


def issue_token(user_id: str, secret: str, ttl_minutes: int) -> str:
    now = int(time.time())
    return jwt.encode(
        {"sub": user_id, "iat": now, "exp": now + ttl_minutes * 60}, secret, algorithm=_ALG
    )


def decode_token(token: str, secret: str) -> str:
    try:
        claims = jwt.decode(token, secret, algorithms=[_ALG], options={"require": ["sub", "exp"]})
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("Invalid or expired token.") from exc
    return str(claims["sub"])

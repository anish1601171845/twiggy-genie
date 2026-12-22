"""Short-lived JWT access tokens. Refresh tokens are opaque, hashed and rotated (see user_service)."""
from __future__ import annotations

import secrets
from datetime import timedelta

import jwt

from app.config import get_settings
from app.errors import CommerceError
from app.utils.clock import now_utc

ISSUER = "twiggy-genie"
AUDIENCE = "twiggy-api"


def create_access_token(user_id: str, minutes: int | None = None, scope: str = "user") -> str:
    s = get_settings()
    now = now_utc()
    payload = {
        "sub": user_id,
        "iss": ISSUER,
        "aud": AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=minutes or s.access_token_expire_minutes)).timestamp()),
        "jti": secrets.token_urlsafe(12),
        "scope": scope,
    }
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    s = get_settings()
    try:
        return jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm], audience=AUDIENCE, issuer=ISSUER,
                          options={"require": ["exp", "sub", "iat"]})
    except jwt.ExpiredSignatureError as exc:
        raise CommerceError("UNAUTHORIZED", "Access token expired.") from exc
    except jwt.PyJWTError as exc:
        raise CommerceError("UNAUTHORIZED", "Invalid access token.") from exc


def bearer_from_header(value: str | None) -> str:
    if not value or not value.lower().startswith("bearer "):
        raise CommerceError("UNAUTHORIZED", "Missing bearer token.")
    token = value[7:].strip()
    if not token or len(token) > 4096:
        raise CommerceError("UNAUTHORIZED", "Invalid bearer token.")
    return token

"""Signed session tokens for web-chat identity.

The web channel used to trust a ``user_id`` sent in the request body, which let
any client read or continue *any* conversation by guessing an id. Instead, the
server now mints a short-lived, signed session token (JWT, HS256) bound to a
server-generated subject. The subject — not the request body — is the identity
every downstream step keys on, so a client can only ever act as itself.

This is deliberately lightweight (anonymous sessions, no user store): it closes
the impersonation hole for a portfolio demo while leaving a clean seam to drop
in real user authentication (OIDC, magic links, etc.) later — mint the token
after *your* login instead of anonymously.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass

import jwt

from app.config import Settings

ALGORITHM = "HS256"
TOKEN_TYPE = "session"


class InvalidToken(Exception):
    """Raised when a session token is missing, malformed, or expired."""


@dataclass
class Session:
    token: str
    subject: str
    expires_in: int


def new_subject() -> str:
    """A fresh, unguessable identity for an anonymous web session."""
    return f"web-{uuid.uuid4().hex}"


def mint_session(settings: Settings, subject: str | None = None) -> Session:
    subject = subject or new_subject()
    ttl = settings.session_ttl_seconds
    now = int(time.time())
    payload = {
        "sub": subject,
        "typ": TOKEN_TYPE,
        "iat": now,
        "exp": now + ttl,
    }
    token = jwt.encode(payload, settings.auth_secret, algorithm=ALGORITHM)
    return Session(token=token, subject=subject, expires_in=ttl)


def verify_session(settings: Settings, token: str) -> str:
    """Return the subject of a valid token, or raise :class:`InvalidToken`."""
    try:
        payload = jwt.decode(token, settings.auth_secret, algorithms=[ALGORITHM])
    except jwt.PyJWTError as exc:  # expired, bad signature, malformed
        raise InvalidToken(str(exc)) from exc
    if payload.get("typ") != TOKEN_TYPE:
        raise InvalidToken("wrong token type")
    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject:
        raise InvalidToken("missing subject")
    return subject

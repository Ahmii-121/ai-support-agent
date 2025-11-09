"""Shared FastAPI dependencies: auth, rate limiting, client identity."""

from __future__ import annotations

import hmac

from fastapi import Depends, Header, HTTPException, Request, status

from app.auth import InvalidToken, verify_session
from app.config import Settings, get_settings
from app.ratelimit import check_rate_limit


async def verify_admin(
    x_admin_token: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> None:
    # Constant-time compare so a wrong token can't be recovered by timing.
    if not x_admin_token or not hmac.compare_digest(x_admin_token, settings.admin_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid admin token.",
        )


async def get_identity(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> str | None:
    """Resolve the authenticated subject from the session token.

    Returns the token subject when auth is enabled (401 if the token is
    missing or invalid), or ``None`` when auth is disabled — in which case the
    caller falls back to the client-supplied id. The subject, never the request
    body, is what downstream code uses as the conversation identity.
    """
    if not settings.auth_enabled:
        return None

    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer session token. POST /auth/session to obtain one.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return verify_session(settings, token.strip())
    except InvalidToken as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid session token: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


async def enforce_rate_limit(request: Request, identity: str) -> None:
    """Raise 429 with Retry-After when the identity has exceeded its quota."""
    result = await check_rate_limit(identity)
    # Surface standard rate-limit headers to the client.
    request.state.rate_limit = result
    if not result.allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please slow down.",
            headers={
                "Retry-After": str(result.retry_after),
                "X-RateLimit-Limit": str(result.limit),
                "X-RateLimit-Remaining": "0",
            },
        )

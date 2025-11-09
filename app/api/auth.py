"""Session endpoint: mint a signed token that binds a web-chat identity.

The browser widget calls this once on load and presents the returned token as
``Authorization: Bearer <token>`` on ``/chat`` (and ``?token=`` on the
WebSocket). Because the subject is generated and signed server-side, a client
can only ever act as the identity inside its own token — it cannot claim
another user's id by editing a request body.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.api.deps import enforce_rate_limit
from app.api.schemas import SessionResponse
from app.auth import mint_session
from app.config import Settings, get_settings

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/session", response_model=SessionResponse, summary="Start an anonymous session")
async def create_session(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> SessionResponse:
    # Rate-limit token minting per client IP so it can't be used to churn
    # identities around the per-identity chat limit.
    client_ip = request.client.host if request.client else "unknown"
    await enforce_rate_limit(request, f"auth:{client_ip}")

    session = mint_session(settings)
    return SessionResponse(
        token=session.token,
        expires_in=session.expires_in,
        user_id=session.subject,
    )

"""Chat endpoints: REST for request/response, WebSocket for live chat.

Both go through the same channel adapter + support pipeline, so the WebSocket
and REST paths can never answer differently.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.exceptions import HTTPException

from app.api.deps import enforce_rate_limit, get_identity
from app.api.schemas import ChatRequest, ChatResponse
from app.auth import InvalidToken, verify_session
from app.channels import get_channel
from app.config import get_settings
from app.db.session import session_scope
from app.logging import get_logger
from app.ratelimit import check_rate_limit
from app.services.support import handle_inbound

log = get_logger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])


async def _process(
    request: Request,
    channel_name: str,
    payload: dict[str, Any],
    identity: str | None,
) -> dict[str, Any]:
    channel = get_channel(channel_name)
    # When authenticated, the token subject is the identity — never the body.
    if identity is not None:
        payload = {**payload, "user_id": identity}
    try:
        inbound = channel.parse_inbound(payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    identity = f"{channel.name}:{inbound.external_user_id}"
    await enforce_rate_limit(request, identity)

    async with session_scope() as session:
        out = await handle_inbound(session, inbound)
    return channel.render_outbound(out)


def _apply_rate_headers(request: Request, response: Response) -> None:
    rl = getattr(request.state, "rate_limit", None)
    if rl is not None:
        response.headers["X-RateLimit-Limit"] = str(rl.limit)
        response.headers["X-RateLimit-Remaining"] = str(rl.remaining)


@router.post("", response_model=ChatResponse, summary="Send a web-chat message")
async def chat_web(
    body: ChatRequest,
    request: Request,
    response: Response,
    identity: str | None = Depends(get_identity),
) -> dict[str, Any]:
    result = await _process(request, "web", body.model_dump(), identity)
    _apply_rate_headers(request, response)
    return result


@router.post("/{channel}", response_model=ChatResponse, summary="Send a message on a channel")
async def chat_channel(
    channel: str,
    request: Request,
    response: Response,
    identity: str | None = Depends(get_identity),
) -> dict[str, Any]:
    payload = await request.json()
    result = await _process(request, channel, payload, identity)
    _apply_rate_headers(request, response)
    return result


@router.websocket("/ws")
async def chat_ws(websocket: WebSocket) -> None:
    await websocket.accept()
    channel = get_channel("web")
    settings = get_settings()

    # Authenticate the socket up front from ?token=… (browsers can't set
    # headers on a WebSocket). The subject is pinned for the whole connection.
    subject: str | None = None
    if settings.auth_enabled:
        token = websocket.query_params.get("token", "")
        try:
            subject = verify_session(settings, token.strip())
        except InvalidToken as exc:
            await websocket.send_json({"error": "unauthorized", "detail": str(exc)})
            await websocket.close(code=4401)
            return

    try:
        while True:
            payload = await websocket.receive_json()
            if subject is not None:
                payload = {**payload, "user_id": subject}
            try:
                inbound = channel.parse_inbound(payload)
            except ValueError as exc:
                await websocket.send_json({"error": str(exc)})
                continue

            identity = f"{channel.name}:{inbound.external_user_id}"
            rl = await check_rate_limit(identity)
            if not rl.allowed:
                await websocket.send_json(
                    {"error": "rate_limited", "retry_after": rl.retry_after}
                )
                continue

            async with session_scope() as session:
                out = await handle_inbound(session, inbound)
            await websocket.send_json(channel.render_outbound(out))
    except WebSocketDisconnect:
        log.info("ws_disconnect")

"""Web chat channel (REST + WebSocket).

Payload shape: ``{"user_id": "...", "message": "..."}``. ``user_id`` is any
stable client identifier (a browser-session id for anonymous chat, or a real
user id once authenticated).
"""

from __future__ import annotations

from typing import Any

from app.channels.base import Channel, InboundMessage


class WebChannel(Channel):
    name = "web"

    def parse_inbound(self, payload: dict[str, Any]) -> InboundMessage:
        user_id = str(payload.get("user_id") or "").strip()
        text = str(payload.get("message") or "").strip()
        if not user_id:
            raise ValueError("web channel payload requires a non-empty 'user_id'")
        if not text:
            raise ValueError("web channel payload requires a non-empty 'message'")
        return InboundMessage(
            channel=self.name,
            external_user_id=user_id,
            text=text,
            metadata={k: v for k, v in payload.items() if k not in {"user_id", "message"}},
        )

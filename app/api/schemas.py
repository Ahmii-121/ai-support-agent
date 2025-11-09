"""Pydantic request/response models for the API (and OpenAPI docs)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    user_id: str | None = Field(
        default=None,
        description=(
            "Ignored when auth is enabled — identity comes from the session token. "
            "Used only as the identity when AUTH_ENABLED=false."
        ),
        examples=["user-42"],
    )
    message: str = Field(
        ..., description="The customer's message.", examples=["Where is order 1001?"]
    )


class SessionResponse(BaseModel):
    token: str = Field(description="Bearer session token for /chat and /chat/ws.")
    token_type: str = "bearer"
    expires_in: int = Field(description="Token lifetime in seconds.")
    user_id: str = Field(description="The session subject this token is bound to.")


class SourceRef(BaseModel):
    title: str
    source: str
    score: float


class ChatResponse(BaseModel):
    conversation_id: str
    channel: str
    reply: str
    handoff: bool
    confidence: float
    used_tools: list[str]
    sources: list[SourceRef]


class HealthResponse(BaseModel):
    status: str
    checks: dict[str, str]


class HandoffTicketOut(BaseModel):
    id: str
    conversation_id: str
    reason: str
    confidence: float
    status: str
    created_at: str | None
    resolved_at: str | None


class MessageOut(BaseModel):
    role: str
    content: str
    meta: dict[str, Any]
    created_at: str | None


class ConversationSummary(BaseModel):
    id: str
    channel: str
    external_user_id: str
    status: str
    message_count: int
    updated_at: str | None


class ConversationDetail(ConversationSummary):
    messages: list[MessageOut]


class StatsResponse(BaseModel):
    conversations: int
    open_handoffs: int
    messages: int
    handoff_rate: float

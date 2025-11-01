"""Conversation memory: create/fetch conversations and persist turns.

This is the durable half of the agent's memory — every user and assistant
message is stored, so a conversation can be resumed on any channel and the
admin dashboard can replay it. The hot-path short-term memory (recent turns)
is assembled from here; Redis is used only for ephemeral rate-limit state.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Conversation, Message


async def get_or_create_conversation(
    session: AsyncSession, channel: str, external_user_id: str
) -> Conversation:
    result = await session.execute(
        select(Conversation).where(
            Conversation.channel == channel,
            Conversation.external_user_id == external_user_id,
            Conversation.status != "closed",
        )
    )
    conversation = result.scalars().first()
    if conversation is None:
        conversation = Conversation(channel=channel, external_user_id=external_user_id)
        session.add(conversation)
        await session.flush()
    return conversation


async def get_conversation(
    session: AsyncSession, conversation_id: uuid.UUID
) -> Conversation | None:
    return await session.get(Conversation, conversation_id)


async def add_message(
    session: AsyncSession,
    conversation_id: uuid.UUID,
    role: str,
    content: str,
    meta: dict[str, Any] | None = None,
) -> Message:
    message = Message(
        conversation_id=conversation_id,
        role=role,
        content=content,
        meta=meta or {},
    )
    session.add(message)
    await session.flush()
    return message


async def get_recent_messages(
    session: AsyncSession, conversation_id: uuid.UUID, limit: int = 20
) -> list[Message]:
    """Return the last ``limit`` user/assistant messages in chronological order."""
    result = await session.execute(
        select(Message)
        .where(
            Message.conversation_id == conversation_id,
            Message.role.in_(["user", "assistant"]),
        )
        .order_by(Message.created_at.desc())
        .limit(limit)
    )
    messages = list(result.scalars().all())
    messages.reverse()
    return messages


async def set_status(
    session: AsyncSession, conversation_id: uuid.UUID, status: str
) -> None:
    conversation = await session.get(Conversation, conversation_id)
    if conversation is not None:
        conversation.status = status

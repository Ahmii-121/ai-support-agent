"""The support pipeline: the one place memory, the agent, and handoff meet.

Every channel funnels an ``InboundMessage`` through ``handle_inbound``:

1. resolve (or open) the conversation for this user + channel,
2. load recent turns as short-term memory,
3. persist the user's message,
4. run the agent,
5. persist the assistant's reply (with confidence, tools, sources),
6. open a handoff ticket and flip the conversation to ``handoff`` when the
   agent was not confident.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.agent import run_agent
from app.channels.base import InboundMessage, OutboundMessage
from app.config import get_settings
from app.logging import get_logger
from app.metrics import record_turn
from app.services import conversation as convo_service
from app.services import handoff as handoff_service

log = get_logger(__name__)

# How many prior turns to feed the agent as short-term memory.
HISTORY_WINDOW = 20


async def handle_inbound(session: AsyncSession, inbound: InboundMessage) -> OutboundMessage:
    settings = get_settings()

    conversation = await convo_service.get_or_create_conversation(
        session, inbound.channel, inbound.external_user_id
    )

    # Load prior turns *before* storing the new one.
    prior = await convo_service.get_recent_messages(
        session, conversation.id, limit=HISTORY_WINDOW
    )
    history = [(m.role, m.content) for m in prior]

    await convo_service.add_message(session, conversation.id, "user", inbound.text)

    result = await run_agent(
        session,
        user_text=inbound.text,
        history=history,
        settings=settings,
    )

    await convo_service.add_message(
        session,
        conversation.id,
        "assistant",
        result.answer,
        meta={
            "confidence": result.confidence,
            "used_tools": result.used_tools,
            "sources": result.sources,
            "handoff": result.handoff,
        },
    )

    if result.handoff:
        await convo_service.set_status(session, conversation.id, "handoff")
        await handoff_service.create_handoff(
            session,
            conversation.id,
            reason=result.handoff_reason or "Low confidence.",
            confidence=result.confidence,
        )
        log.info(
            "handoff_opened",
            conversation_id=str(conversation.id),
            channel=inbound.channel,
            confidence=result.confidence,
        )

    record_turn(
        channel=inbound.channel,
        confidence=result.confidence,
        handoff=result.handoff,
        used_tools=result.used_tools,
    )

    log.info(
        "message_handled",
        conversation_id=str(conversation.id),
        channel=inbound.channel,
        confidence=result.confidence,
        used_tools=result.used_tools,
        handoff=result.handoff,
    )

    return OutboundMessage(
        conversation_id=str(conversation.id),
        text=result.answer,
        handoff=result.handoff,
        confidence=result.confidence,
        used_tools=result.used_tools,
        sources=result.sources,
    )

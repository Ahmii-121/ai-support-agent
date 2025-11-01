"""Human-handoff tickets."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import HandoffTicket


def _serialize(ticket: HandoffTicket) -> dict[str, Any]:
    return {
        "id": str(ticket.id),
        "conversation_id": str(ticket.conversation_id),
        "reason": ticket.reason,
        "confidence": float(ticket.confidence),
        "status": ticket.status,
        "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
        "resolved_at": ticket.resolved_at.isoformat() if ticket.resolved_at else None,
    }


async def create_handoff(
    session: AsyncSession,
    conversation_id: uuid.UUID,
    reason: str,
    confidence: float,
) -> dict[str, Any]:
    ticket = HandoffTicket(
        conversation_id=conversation_id,
        reason=reason,
        confidence=round(confidence, 3),
    )
    session.add(ticket)
    await session.flush()
    return _serialize(ticket)


async def list_tickets(
    session: AsyncSession, status: str | None = None, limit: int = 100
) -> list[dict[str, Any]]:
    stmt = select(HandoffTicket).order_by(HandoffTicket.created_at.desc()).limit(limit)
    if status:
        stmt = stmt.where(HandoffTicket.status == status)
    result = await session.execute(stmt)
    return [_serialize(t) for t in result.scalars().all()]


async def resolve_ticket(
    session: AsyncSession, ticket_id: uuid.UUID
) -> dict[str, Any] | None:
    ticket = await session.get(HandoffTicket, ticket_id)
    if ticket is None:
        return None
    ticket.status = "resolved"
    ticket.resolved_at = datetime.now(UTC)
    await session.flush()
    return _serialize(ticket)

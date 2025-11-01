"""Admin dashboard API: conversations, handoff queue, and stats.

All endpoints require the ``X-Admin-Token`` header (see ``verify_admin``).
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select

from app.api.deps import verify_admin
from app.api.schemas import (
    ConversationDetail,
    ConversationSummary,
    HandoffTicketOut,
    MessageOut,
    StatsResponse,
)
from app.db.models import Conversation, HandoffTicket, Message
from app.db.session import session_scope
from app.services import handoff as handoff_service

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(verify_admin)])


@router.get("/stats", response_model=StatsResponse)
async def stats() -> StatsResponse:
    async with session_scope() as session:
        conversations = await session.scalar(select(func.count()).select_from(Conversation))
        messages = await session.scalar(select(func.count()).select_from(Message))
        open_handoffs = await session.scalar(
            select(func.count())
            .select_from(HandoffTicket)
            .where(HandoffTicket.status == "open")
        )
        handoff_convos = await session.scalar(
            select(func.count())
            .select_from(Conversation)
            .where(Conversation.status == "handoff")
        )
    conversations = conversations or 0
    handoff_rate = round((handoff_convos or 0) / conversations, 4) if conversations else 0.0
    return StatsResponse(
        conversations=conversations,
        messages=messages or 0,
        open_handoffs=open_handoffs or 0,
        handoff_rate=handoff_rate,
    )


@router.get("/conversations", response_model=list[ConversationSummary])
async def list_conversations(
    status: str | None = Query(default=None),
    limit: int = Query(default=50, le=200),
) -> list[ConversationSummary]:
    async with session_scope() as session:
        count_subq = (
            select(Message.conversation_id, func.count().label("n"))
            .group_by(Message.conversation_id)
            .subquery()
        )
        stmt = (
            select(Conversation, func.coalesce(count_subq.c.n, 0))
            .outerjoin(count_subq, count_subq.c.conversation_id == Conversation.id)
            .order_by(Conversation.updated_at.desc())
            .limit(limit)
        )
        if status:
            stmt = stmt.where(Conversation.status == status)
        rows = (await session.execute(stmt)).all()

        return [
            ConversationSummary(
                id=str(c.id),
                channel=c.channel,
                external_user_id=c.external_user_id,
                status=c.status,
                message_count=int(n),
                updated_at=c.updated_at.isoformat() if c.updated_at else None,
            )
            for c, n in rows
        ]


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(conversation_id: uuid.UUID) -> ConversationDetail:
    async with session_scope() as session:
        conversation = await session.get(Conversation, conversation_id)
        if conversation is None:
            raise HTTPException(status_code=404, detail="Conversation not found.")
        msgs = (
            await session.execute(
                select(Message)
                .where(Message.conversation_id == conversation_id)
                .order_by(Message.created_at.asc())
            )
        ).scalars().all()

        return ConversationDetail(
            id=str(conversation.id),
            channel=conversation.channel,
            external_user_id=conversation.external_user_id,
            status=conversation.status,
            message_count=len(msgs),
            updated_at=conversation.updated_at.isoformat() if conversation.updated_at else None,
            messages=[
                MessageOut(
                    role=m.role,
                    content=m.content,
                    meta=m.meta,
                    created_at=m.created_at.isoformat() if m.created_at else None,
                )
                for m in msgs
            ],
        )


@router.get("/handoffs", response_model=list[HandoffTicketOut])
async def list_handoffs(
    status: str | None = Query(default="open"),
    limit: int = Query(default=100, le=500),
) -> list[HandoffTicketOut]:
    async with session_scope() as session:
        tickets = await handoff_service.list_tickets(session, status=status, limit=limit)
    return [HandoffTicketOut(**t) for t in tickets]


@router.post("/handoffs/{ticket_id}/resolve", response_model=HandoffTicketOut)
async def resolve_handoff(ticket_id: uuid.UUID) -> HandoffTicketOut:
    async with session_scope() as session:
        ticket = await handoff_service.resolve_ticket(session, ticket_id)
        if ticket is None:
            raise HTTPException(status_code=404, detail="Ticket not found.")
    return HandoffTicketOut(**ticket)

"""Order lookups."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import Account, Order


def _serialize(order: Order) -> dict[str, Any]:
    return {
        "order_number": order.order_number,
        "status": order.status,
        "total_amount": float(order.total_amount),
        "currency": order.currency,
        "tracking_number": order.tracking_number,
        "items": order.items,
        "created_at": order.created_at.isoformat() if order.created_at else None,
    }


async def get_order_by_number(
    session: AsyncSession, order_number: str
) -> dict[str, Any] | None:
    normalized = order_number.strip().lstrip("#")
    result = await session.execute(
        select(Order).where(Order.order_number == normalized)
    )
    order = result.scalar_one_or_none()
    return _serialize(order) if order else None


async def get_orders_for_email(
    session: AsyncSession, email: str
) -> list[dict[str, Any]]:
    result = await session.execute(
        select(Order)
        .join(Account)
        .where(Account.email == email.strip().lower())
        .order_by(Order.created_at.desc())
        .options(selectinload(Order.account))
    )
    return [_serialize(o) for o in result.scalars().all()]

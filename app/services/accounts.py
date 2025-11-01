"""Account lookups."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Account


def _serialize(account: Account) -> dict[str, Any]:
    return {
        "id": str(account.id),
        "email": account.email,
        "name": account.name,
        "plan": account.plan,
        "status": account.status,
    }


async def get_account_by_email(session: AsyncSession, email: str) -> dict[str, Any] | None:
    result = await session.execute(
        select(Account).where(Account.email == email.strip().lower())
    )
    account = result.scalar_one_or_none()
    return _serialize(account) if account else None

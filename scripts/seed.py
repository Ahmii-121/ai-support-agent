"""Seed demo accounts/orders and (re)build the help-doc index.

Idempotent: business data is only inserted when the tables are empty, while the
document index is always rebuilt so doc edits take effect on restart.
"""

from __future__ import annotations

import asyncio

from sqlalchemy import func, select

from app.db.models import Account, Order
from app.db.session import dispose_engine, session_scope
from app.logging import get_logger
from app.rag.ingest import ingest_help_docs

log = get_logger(__name__)

ACCOUNTS = [
    {"email": "alice@example.com", "name": "Alice Nguyen", "plan": "pro", "status": "active"},
    {"email": "bob@example.com", "name": "Bob Martinez", "plan": "free", "status": "active"},
    {"email": "carol@example.com", "name": "Carol Smith", "plan": "business", "status": "active"},
    {"email": "dan@example.com", "name": "Dan Okafor", "plan": "free", "status": "suspended"},
]

# order_number -> order fields (account_email ties it to an account above)
ORDERS = [
    {
        "order_number": "1001", "account_email": "alice@example.com", "status": "shipped",
        "total_amount": 89.97, "tracking_number": "TRK1Z001", "currency": "USD",
        "items": [{"sku": "WID-1", "name": "Widget Pro", "qty": 1, "price": 59.99},
                  {"sku": "CBL-2", "name": "USB-C Cable", "qty": 2, "price": 14.99}],
    },
    {
        "order_number": "1002", "account_email": "alice@example.com", "status": "processing",
        "total_amount": 24.99, "tracking_number": None, "currency": "USD",
        "items": [{"sku": "CSE-3", "name": "Carry Case", "qty": 1, "price": 24.99}],
    },
    {
        "order_number": "1003", "account_email": "bob@example.com", "status": "delivered",
        "total_amount": 149.00, "tracking_number": "TRK1Z003", "currency": "USD",
        "items": [{"sku": "HUB-9", "name": "Docking Hub", "qty": 1, "price": 149.00}],
    },
    {
        "order_number": "2001", "account_email": "carol@example.com", "status": "cancelled",
        "total_amount": 299.00, "tracking_number": None, "currency": "USD",
        "items": [{"sku": "MON-4", "name": "27\" Monitor", "qty": 1, "price": 299.00}],
    },
]


async def seed_all() -> None:
    async with session_scope() as session:
        existing = await session.scalar(select(func.count()).select_from(Account))
        if not existing:
            accounts: dict[str, Account] = {}
            for data in ACCOUNTS:
                account = Account(**data)
                session.add(account)
                accounts[data["email"]] = account
            await session.flush()

            for data in ORDERS:
                email = data.pop("account_email")
                session.add(Order(account_id=accounts[email].id, **data))
            await session.flush()
            log.info("seeded_business_data", accounts=len(ACCOUNTS), orders=len(ORDERS))
        else:
            log.info("business_data_present_skipping_seed", accounts=existing)

        chunks = await ingest_help_docs(session)
        log.info("seed_complete", doc_chunks=chunks)

    await dispose_engine()


if __name__ == "__main__":
    asyncio.run(seed_all())

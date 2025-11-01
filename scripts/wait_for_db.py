"""Block until Postgres accepts connections (bounded retry)."""

from __future__ import annotations

import asyncio
import sys

from sqlalchemy import text

from app.db.session import dispose_engine, get_engine
from app.logging import get_logger

log = get_logger(__name__)


async def wait(max_attempts: int = 30, delay: float = 1.0) -> None:
    engine = get_engine()
    for attempt in range(1, max_attempts + 1):
        try:
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            log.info("db_ready", attempt=attempt)
            await dispose_engine()
            return
        except Exception as exc:  # noqa: BLE001
            log.warning("db_not_ready", attempt=attempt, error=str(exc))
            await asyncio.sleep(delay)
    await dispose_engine()
    log.error("db_unreachable", attempts=max_attempts)
    sys.exit(1)


if __name__ == "__main__":
    asyncio.run(wait())

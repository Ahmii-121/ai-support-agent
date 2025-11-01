from __future__ import annotations

import pytest

from app.ratelimit import check_rate_limit


@pytest.mark.asyncio
async def test_allows_up_to_limit_then_blocks(fake_redis):
    identity = "web:user-1"
    # Limit is 3 per conftest.
    results = [await check_rate_limit(identity, client=fake_redis) for _ in range(3)]
    assert all(r.allowed for r in results)
    assert results[-1].remaining == 0

    blocked = await check_rate_limit(identity, client=fake_redis)
    assert not blocked.allowed
    assert blocked.retry_after >= 1


@pytest.mark.asyncio
async def test_separate_identities_have_separate_budgets(fake_redis):
    a = await check_rate_limit("web:a", client=fake_redis)
    b = await check_rate_limit("web:b", client=fake_redis)
    assert a.allowed and b.allowed
    assert a.remaining == 2 and b.remaining == 2


@pytest.mark.asyncio
async def test_disabled_limiter_always_allows(fake_redis, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    from app.config import get_settings

    get_settings.cache_clear()
    for _ in range(10):
        r = await check_rate_limit("web:x", client=fake_redis)
        assert r.allowed

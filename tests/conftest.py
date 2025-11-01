"""Shared pytest fixtures.

Unit tests run with no external services: the ``fake`` LLM + embedding
providers, and an in-memory fake Redis. Integration tests (``@pytest.mark
.integration``) need a live Postgres + Redis and are skipped unless
``RUN_INTEGRATION=1``.
"""

from __future__ import annotations

import os

import fakeredis.aioredis
import pytest


def _clear_caches() -> None:
    from app import cache, llm
    from app.agent import graph
    from app.config import get_settings
    from app.embeddings import get_embedder

    get_settings.cache_clear()
    llm.get_chat_model.cache_clear()
    get_embedder.cache_clear()
    graph.build_graph.cache_clear()
    cache._client = None


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Default every test to the offline, deterministic providers."""
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "fake")
    monkeypatch.setenv("EMBEDDING_DIM", "384")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_REQUESTS", "3")
    monkeypatch.setenv("RATE_LIMIT_WINDOW_SECONDS", "60")
    monkeypatch.setenv("HANDOFF_CONFIDENCE_THRESHOLD", "0.45")
    monkeypatch.setenv("ADMIN_TOKEN", "test-token")
    _clear_caches()
    yield
    _clear_caches()


@pytest.fixture
def fake_redis(monkeypatch: pytest.MonkeyPatch) -> fakeredis.aioredis.FakeRedis:
    client = fakeredis.aioredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr("app.cache.get_redis", lambda: client)
    return client


def requires_integration() -> bool:
    return os.getenv("RUN_INTEGRATION") == "1"


_skip_unless_integration = pytest.mark.skipif(
    not requires_integration(),
    reason="integration test; set RUN_INTEGRATION=1 with Postgres + Redis available",
)


def integration(fn):
    """Mark a test as integration: selectable via ``-m integration`` and
    skipped unless RUN_INTEGRATION=1."""
    return pytest.mark.integration(_skip_unless_integration(fn))

"""End-to-end agent behaviour with a mocked data layer (no DB needed).

The LLM and embeddings are the deterministic fakes; the DB-touching functions
are monkeypatched so we exercise the full graph — routing, tool execution,
confidence accumulation, and the handoff decision — in isolation.
"""

from __future__ import annotations

import pytest

from app.agent import run_agent
from app.rag.store import RetrievedChunk

_SESSION = object()  # dispatch forwards this to the (patched) data functions


@pytest.fixture
def patch_data(monkeypatch: pytest.MonkeyPatch):
    state: dict = {"order": None, "account": None, "chunks": []}

    async def fake_order(session, order_number):
        return state["order"]

    async def fake_account(session, email):
        return state["account"]

    async def fake_search(session, query, top_k=4):
        return state["chunks"]

    monkeypatch.setattr("app.services.orders.get_order_by_number", fake_order)
    monkeypatch.setattr("app.services.accounts.get_account_by_email", fake_account)
    monkeypatch.setattr("app.rag.store.search", fake_search)
    return state


@pytest.mark.asyncio
async def test_order_lookup_found_answers_without_handoff(patch_data):
    patch_data["order"] = {
        "order_number": "1001",
        "status": "shipped",
        "tracking_number": "TRK1Z001",
    }
    result = await run_agent(_SESSION, user_text="What's the status of order 1001?")
    assert "lookup_order" in result.used_tools
    assert result.handoff is False
    assert "shipped" in result.answer.lower()
    assert result.confidence >= 0.9


@pytest.mark.asyncio
async def test_unknown_order_triggers_handoff(patch_data):
    patch_data["order"] = None
    result = await run_agent(_SESSION, user_text="Where is my order 9999?")
    assert "lookup_order" in result.used_tools
    assert result.handoff is True
    assert result.handoff_reason


@pytest.mark.asyncio
async def test_account_lookup_found(patch_data):
    patch_data["account"] = {"email": "alice@example.com", "plan": "pro", "status": "active"}
    result = await run_agent(_SESSION, user_text="What plan is alice@example.com on?")
    assert "lookup_account" in result.used_tools
    assert result.handoff is False
    assert "pro" in result.answer.lower()


@pytest.mark.asyncio
async def test_docs_high_confidence_answers(patch_data):
    patch_data["chunks"] = [
        RetrievedChunk(
            title="Returns — Return policy",
            source="returns.md",
            content="You can return most items within 30 days of delivery.",
            score=0.88,
        )
    ]
    result = await run_agent(_SESSION, user_text="How many days do I have to return something?")
    assert "search_docs" in result.used_tools
    assert result.handoff is False
    assert "30 days" in result.answer.lower()
    assert result.sources and result.sources[0]["source"] == "returns.md"


@pytest.mark.asyncio
async def test_docs_low_confidence_triggers_handoff(patch_data):
    patch_data["chunks"] = [
        RetrievedChunk(title="Unrelated", source="x.md", content="Something off-topic.", score=0.2)
    ]
    result = await run_agent(_SESSION, user_text="Do you offer carbon-neutral shipping to Mars?")
    assert "search_docs" in result.used_tools
    assert result.handoff is True


@pytest.mark.asyncio
async def test_no_docs_found_triggers_handoff(patch_data):
    patch_data["chunks"] = []
    result = await run_agent(_SESSION, user_text="What is your policy on time travel?")
    assert result.handoff is True

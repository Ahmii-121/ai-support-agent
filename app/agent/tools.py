"""Agent tools.

Two concerns are separated on purpose:

* **Schemas** (``TOOLS``) are LangChain tool objects used only to tell the LLM
  what it can call and with which arguments. They are never executed directly —
  their bodies raise — so the schema and the implementation can't drift into
  two behaviours.
* **Dispatch** (``dispatch``) is the real async implementation, run by the
  graph's tool node with a live DB session. It returns both the text the model
  sees and a *confidence* signal the graph uses to decide on human handoff.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from langchain_core.tools import tool
from sqlalchemy.ext.asyncio import AsyncSession

from app.rag import store as rag_store
from app.services import accounts as account_service
from app.services import orders as order_service

# Confidence assigned to a definitive factual lookup (record found).
FOUND_CONFIDENCE = 1.0
# Confidence when a lookup ran but found nothing — a strong handoff signal.
NOT_FOUND_CONFIDENCE = 0.1


@dataclass
class ToolResult:
    content: str
    confidence: float
    sources: list[dict[str, Any]] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# Schemas (for binding to the LLM only).
# --------------------------------------------------------------------------- #
@tool
def lookup_order(order_number: str) -> str:
    """Look up an order's status, tracking number, items and total by its order number (e.g. "1001")."""  # noqa: E501
    raise NotImplementedError  # executed by the graph tool node


@tool
def lookup_account(email: str) -> str:
    """Look up a customer's account — their plan and status — by email address."""
    raise NotImplementedError


@tool
def search_docs(query: str) -> str:
    """Search the help-center knowledge base for policies and how-to answers (shipping, returns, billing, warranty)."""  # noqa: E501
    raise NotImplementedError


TOOLS = [lookup_order, lookup_account, search_docs]
TOOL_NAMES = {t.name for t in TOOLS}


# --------------------------------------------------------------------------- #
# Dispatch (real execution).
# --------------------------------------------------------------------------- #
async def dispatch(
    name: str,
    args: dict[str, Any],
    session: AsyncSession,
    *,
    top_k: int = 4,
) -> ToolResult:
    if name == "lookup_order":
        return await _lookup_order(args, session)
    if name == "lookup_account":
        return await _lookup_account(args, session)
    if name == "search_docs":
        return await _search_docs(args, session, top_k=top_k)
    return ToolResult(content=f"Unknown tool: {name}", confidence=NOT_FOUND_CONFIDENCE)


async def _lookup_order(args: dict[str, Any], session: AsyncSession) -> ToolResult:
    order_number = str(args.get("order_number", "")).strip()
    if not order_number:
        return ToolResult(
            content="No order number was provided. Ask the customer for their order number.",
            confidence=NOT_FOUND_CONFIDENCE,
        )
    order = await order_service.get_order_by_number(session, order_number)
    if order is None:
        return ToolResult(
            content=f"No order found with number {order_number}.",
            confidence=NOT_FOUND_CONFIDENCE,
        )
    return ToolResult(content=json.dumps(order), confidence=FOUND_CONFIDENCE)


async def _lookup_account(args: dict[str, Any], session: AsyncSession) -> ToolResult:
    email = str(args.get("email", "")).strip()
    if not email:
        return ToolResult(
            content="No email was provided. Ask the customer for the email on their account.",
            confidence=NOT_FOUND_CONFIDENCE,
        )
    account = await account_service.get_account_by_email(session, email)
    if account is None:
        return ToolResult(
            content=f"No account found for {email}.",
            confidence=NOT_FOUND_CONFIDENCE,
        )
    return ToolResult(content=json.dumps(account), confidence=FOUND_CONFIDENCE)


async def _search_docs(
    args: dict[str, Any], session: AsyncSession, *, top_k: int
) -> ToolResult:
    query = str(args.get("query", "")).strip()
    if not query:
        return ToolResult(content="No query provided.", confidence=NOT_FOUND_CONFIDENCE)

    chunks = await rag_store.search(session, query, top_k=top_k)
    if not chunks:
        return ToolResult(
            content="The knowledge base returned no relevant articles.",
            confidence=0.0,
        )

    rendered = "\n\n".join(f"[{c.title}]\n{c.content}" for c in chunks)
    sources = [{"title": c.title, "source": c.source, "score": c.score} for c in chunks]
    # Confidence is the best single-chunk similarity.
    confidence = max(c.score for c in chunks)
    return ToolResult(content=rendered, confidence=confidence, sources=sources)

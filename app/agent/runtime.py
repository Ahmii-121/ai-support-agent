"""Run the agent graph for one user turn and return a structured result."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.graph import build_graph
from app.agent.prompts import HANDOFF_MESSAGE
from app.agent.tools import TOOLS
from app.config import Settings, get_settings
from app.llm import get_chat_model


@dataclass
class AgentResult:
    answer: str
    handoff: bool
    handoff_reason: str
    confidence: float
    used_tools: list[str]
    sources: list[dict[str, Any]] = field(default_factory=list)


def _to_lc_messages(history: list[tuple[str, str]]) -> list[BaseMessage]:
    """Convert stored (role, content) turns into LangChain messages."""
    messages: list[BaseMessage] = []
    for role, content in history:
        if role == "user":
            messages.append(HumanMessage(content=content))
        elif role == "assistant":
            messages.append(AIMessage(content=content))
    return messages


def _dedupe_sources(sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[str, str]] = set()
    out: list[dict[str, Any]] = []
    for s in sources:
        key = (s.get("source", ""), s.get("title", ""))
        if key not in seen:
            seen.add(key)
            out.append(s)
    return out


async def run_agent(
    session: AsyncSession,
    *,
    user_text: str,
    history: list[tuple[str, str]] | None = None,
    settings: Settings | None = None,
) -> AgentResult:
    settings = settings or get_settings()
    history = history or []

    messages = [*_to_lc_messages(history), HumanMessage(content=user_text)]

    initial: dict[str, Any] = {
        "messages": messages,
        "steps": 0,
        "max_steps": settings.agent_max_steps,
        "threshold": settings.handoff_confidence_threshold,
        "top_k": settings.rag_top_k,
        "confidence": 0.0,
        "used_tools": [],
        "sources": [],
        "handoff": False,
        "handoff_reason": "",
    }

    config = {
        "configurable": {
            "session": session,
            "model": get_chat_model().bind_tools(TOOLS),
        }
    }

    graph = build_graph()
    final_state = await graph.ainvoke(initial, config=config)

    # The user-facing answer is the last assistant text turn.
    answer = ""
    for message in reversed(final_state["messages"]):
        if not isinstance(message, AIMessage):
            continue
        if isinstance(message.content, str) and message.content.strip():
            answer = message.content
            break

    handoff = bool(final_state["handoff"])
    if handoff:
        # Append the human-handoff note; keep any partial answer as a lead-in.
        answer = f"{answer}\n\n{HANDOFF_MESSAGE}".strip() if answer else HANDOFF_MESSAGE

    return AgentResult(
        answer=answer or "I'm sorry, I didn't catch that — could you rephrase?",
        handoff=handoff,
        handoff_reason=final_state["handoff_reason"],
        confidence=float(final_state["confidence"]),
        used_tools=final_state["used_tools"],
        sources=_dedupe_sources(final_state["sources"]),
    )

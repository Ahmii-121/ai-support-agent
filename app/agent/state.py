"""Graph state for the support agent."""

from __future__ import annotations

from typing import Annotated, Any, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    steps: int
    max_steps: int
    threshold: float
    top_k: int
    confidence: float
    used_tools: list[str]
    sources: list[dict[str, Any]]
    handoff: bool
    handoff_reason: str

"""A deterministic, tool-aware chat model.

It needs no API key and no network, yet it still exercises the full agent:
it decides which tool to call from simple heuristics, then composes an answer
from the tool results. This is what the test suite and the offline demo use,
and it keeps CI fast and free.
"""

from __future__ import annotations

import re
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

_ORDER_RE = re.compile(r"#?\b(\d{3,})\b")
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


class FakeChatModel(BaseChatModel):
    """Rule-based stand-in for a real tool-calling LLM."""

    tool_names: list[str] = []

    @property
    def _llm_type(self) -> str:
        return "fake"

    def bind_tools(self, tools: list[Any], **kwargs: Any) -> FakeChatModel:
        names = []
        for t in tools:
            name = getattr(t, "name", None)
            if name is None and isinstance(t, dict):
                name = t.get("name")
            if name:
                names.append(name)
        return self.model_copy(update={"tool_names": names})

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        message = self._respond(messages)
        return ChatResult(generations=[ChatGeneration(message=message)])

    # ------------------------------------------------------------------ #
    def _respond(self, messages: list[BaseMessage]) -> AIMessage:
        # If the most recent messages are tool results, write the final answer.
        if messages and isinstance(messages[-1], ToolMessage):
            return self._final_answer(messages)
        return self._decide(messages)

    def _latest_question(self, messages: list[BaseMessage]) -> str:
        for m in reversed(messages):
            if isinstance(m, HumanMessage):
                return m.content if isinstance(m.content, str) else str(m.content)
        return ""

    def _decide(self, messages: list[BaseMessage]) -> AIMessage:
        question = self._latest_question(messages)

        if not self.tool_names:
            return AIMessage(content=self._plain_reply(question))

        # Already called a tool this turn? Don't loop — answer from what we have.
        if any(isinstance(m, ToolMessage) for m in messages[-4:]):
            return self._final_answer(messages)

        order_match = _ORDER_RE.search(question)
        email_match = _EMAIL_RE.search(question)

        # Only reach for a specific-record lookup when we actually have an
        # identifier; otherwise it is a general/policy question for the docs.
        if "lookup_order" in self.tool_names and order_match:
            return self._tool_call("lookup_order", {"order_number": order_match.group(1)})

        if "lookup_account" in self.tool_names and email_match:
            return self._tool_call("lookup_account", {"email": email_match.group(0)})

        if "search_docs" in self.tool_names:
            return self._tool_call("search_docs", {"query": question})

        return AIMessage(content=self._plain_reply(question))

    def _tool_call(self, name: str, args: dict[str, Any]) -> AIMessage:
        return AIMessage(
            content="",
            tool_calls=[{"name": name, "args": args, "id": f"call_{name}"}],
        )

    def _final_answer(self, messages: list[BaseMessage]) -> AIMessage:
        tool_outputs = [m.content for m in messages if isinstance(m, ToolMessage)]
        question = self._latest_question(messages)
        joined = "\n".join(c if isinstance(c, str) else str(c) for c in tool_outputs)

        if not joined.strip():
            return AIMessage(content=self._plain_reply(question))

        return AIMessage(
            content=(
                "Based on what I found:\n\n"
                f"{joined.strip()}\n\n"
                "Let me know if that answers your question or if you'd like more detail."
            )
        )

    @staticmethod
    def _plain_reply(question: str) -> str:
        if not question.strip():
            return "Hi! How can I help you today?"
        return (
            "Thanks for reaching out. I can help with orders, your account, and "
            "questions about our products and policies. Could you share a little "
            "more detail so I can point you to the right answer?"
        )

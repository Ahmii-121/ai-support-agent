"""The LangGraph state machine.

    START ──▶ agent ──(tool calls & budget left)──▶ tools ──▶ agent
                 │
                 └──(no tool calls / budget spent)──▶ finalize ──▶ END

* **agent** asks the LLM what to do next (answer, or call tools).
* **tools** runs the requested tools against the DB and records a confidence
  signal per call.
* **finalize** turns the accumulated signals into a single decision: answer, or
  hand off to a human when confidence is below the configured threshold.
"""

from __future__ import annotations

from functools import lru_cache

from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph

from app.agent.prompts import SYSTEM_PROMPT
from app.agent.state import AgentState
from app.agent.tools import TOOLS, dispatch
from app.config import get_settings
from app.llm import get_chat_model
from app.metrics import record_llm_usage

# Confidence used for answers produced without consulting any tool
# (greetings, clarifying chit-chat) so they are not needlessly handed off.
NO_TOOL_CONFIDENCE = 0.7


def _bound_model():  # type: ignore[no-untyped-def]
    return get_chat_model().bind_tools(TOOLS)


async def agent_node(state: AgentState, config: dict) -> dict:
    model = config.get("configurable", {}).get("model") or _bound_model()
    messages = [SystemMessage(content=SYSTEM_PROMPT), *state["messages"]]
    response = await model.ainvoke(messages)
    record_llm_usage(response, get_settings())
    return {"messages": [response], "steps": state["steps"] + 1}


async def tools_node(state: AgentState, config: dict) -> dict:
    session = config["configurable"]["session"]
    top_k = state["top_k"]
    last = state["messages"][-1]

    tool_messages: list[ToolMessage] = []
    used = list(state["used_tools"])
    sources = list(state["sources"])
    best = state["confidence"]

    for call in last.tool_calls:  # type: ignore[union-attr]
        result = await dispatch(call["name"], call["args"], session, top_k=top_k)
        used.append(call["name"])
        sources.extend(result.sources)
        best = max(best, result.confidence)
        tool_messages.append(
            ToolMessage(
                content=result.content,
                tool_call_id=call["id"],
                name=call["name"],
                additional_kwargs={"confidence": result.confidence},
            )
        )

    return {
        "messages": tool_messages,
        "used_tools": used,
        "sources": sources,
        "confidence": best,
    }


def _route_after_agent(state: AgentState) -> str:
    last = state["messages"][-1]
    has_tool_calls = isinstance(last, AIMessage) and bool(
        getattr(last, "tool_calls", None)
    )
    if has_tool_calls and state["steps"] < state["max_steps"]:
        return "tools"
    return "finalize"


async def finalize_node(state: AgentState) -> dict:
    last = state["messages"][-1]
    used = state["used_tools"]

    # The model still wanted tools but we hit the step budget: don't ship a
    # half-finished turn — hand off.
    unresolved = isinstance(last, AIMessage) and bool(getattr(last, "tool_calls", None))

    # Answers produced without any tool get a neutral confidence so greetings
    # and small talk aren't needlessly handed off.
    effective = state["confidence"] if used else NO_TOOL_CONFIDENCE

    handoff = unresolved or effective < state["threshold"]

    reason = ""
    if handoff:
        if unresolved:
            reason = "Exceeded the tool-call budget without reaching an answer."
        elif used:
            reason = (
                f"Low confidence ({effective:.2f} < {state['threshold']:.2f}): the "
                "lookups and knowledge base did not confidently cover the request."
            )
        else:
            reason = "No supporting information was available to answer confidently."

    return {
        "confidence": round(effective, 4),
        "handoff": handoff,
        "handoff_reason": reason,
    }


@lru_cache
def build_graph():  # type: ignore[no-untyped-def]
    graph = StateGraph(AgentState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", tools_node)
    graph.add_node("finalize", finalize_node)

    graph.add_edge(START, "agent")
    graph.add_conditional_edges(
        "agent", _route_after_agent, {"tools": "tools", "finalize": "finalize"}
    )
    graph.add_edge("tools", "agent")
    graph.add_edge("finalize", END)

    return graph.compile()

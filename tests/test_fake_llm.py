from __future__ import annotations

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.agent.tools import TOOLS
from app.llm.fake import FakeChatModel


def _model() -> FakeChatModel:
    return FakeChatModel().bind_tools(TOOLS)


def test_bind_tools_captures_names():
    model = _model()
    assert set(model.tool_names) == {"lookup_order", "lookup_account", "search_docs"}


def test_order_number_routes_to_order_lookup():
    model = _model()
    out = model.invoke([HumanMessage(content="status of order 1001?")])
    assert isinstance(out, AIMessage)
    assert out.tool_calls[0]["name"] == "lookup_order"
    assert out.tool_calls[0]["args"]["order_number"] == "1001"


def test_email_routes_to_account_lookup():
    model = _model()
    out = model.invoke([HumanMessage(content="what plan is alice@example.com on?")])
    assert out.tool_calls[0]["name"] == "lookup_account"
    assert out.tool_calls[0]["args"]["email"] == "alice@example.com"


def test_policy_question_routes_to_search_docs():
    model = _model()
    out = model.invoke([HumanMessage(content="how many days to return something?")])
    assert out.tool_calls[0]["name"] == "search_docs"


def test_final_answer_uses_tool_output():
    model = _model()
    out = model.invoke(
        [
            HumanMessage(content="status of order 1001?"),
            AIMessage(content="", tool_calls=[{"name": "lookup_order", "args": {}, "id": "x"}]),
            ToolMessage(content='{"status": "shipped"}', tool_call_id="x", name="lookup_order"),
        ]
    )
    assert "shipped" in out.content
    assert not out.tool_calls

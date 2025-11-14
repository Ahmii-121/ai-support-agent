"""Prometheus metrics and token/cost accounting.

Everything here is a no-op cost at import time and cheap at runtime. The HTTP
layer records request counts and latency; the agent records turns, tool calls,
handoffs, confidence, and — for real LLM providers that report usage — token
counts and an estimated dollar cost derived from the configured price table.

Scrape the exposition at ``GET /metrics``. In production put that endpoint
behind your network boundary (it is unauthenticated, as scrapers expect).
"""

from __future__ import annotations

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from app.config import Settings
from app.logging import get_logger

log = get_logger(__name__)

# ---- HTTP ---------------------------------------------------------------
HTTP_REQUESTS = Counter(
    "http_requests_total",
    "HTTP requests by method, route template, and status.",
    ["method", "path", "status"],
)
HTTP_LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency by method and route template.",
    ["method", "path"],
)

# ---- Agent --------------------------------------------------------------
AGENT_TURNS = Counter("agent_turns_total", "Agent turns handled, by channel.", ["channel"])
AGENT_HANDOFFS = Counter(
    "agent_handoffs_total", "Turns escalated to a human, by channel.", ["channel"]
)
AGENT_TOOL_CALLS = Counter(
    "agent_tool_calls_total", "Tool invocations, by tool name.", ["tool"]
)
AGENT_CONFIDENCE = Histogram(
    "agent_confidence",
    "Final per-turn confidence.",
    buckets=(0.1, 0.2, 0.3, 0.45, 0.6, 0.75, 0.9, 1.0),
)

# ---- LLM usage ----------------------------------------------------------
LLM_TOKENS = Counter(
    "llm_tokens_total",
    "LLM tokens, by provider, model, and kind (input/output).",
    ["provider", "model", "kind"],
)
LLM_COST_USD = Counter(
    "llm_cost_usd_total",
    "Estimated LLM spend in USD, by provider and model.",
    ["provider", "model"],
)


def record_request(method: str, path: str, status: int, duration: float) -> None:
    HTTP_REQUESTS.labels(method=method, path=path, status=str(status)).inc()
    HTTP_LATENCY.labels(method=method, path=path).observe(duration)


def record_turn(*, channel: str, confidence: float, handoff: bool, used_tools: list[str]) -> None:
    AGENT_TURNS.labels(channel=channel).inc()
    AGENT_CONFIDENCE.observe(confidence)
    if handoff:
        AGENT_HANDOFFS.labels(channel=channel).inc()
    for tool in used_tools:
        AGENT_TOOL_CALLS.labels(tool=tool).inc()


def record_llm_usage(response: object, settings: Settings) -> None:
    """Record token counts + estimated cost from a LangChain AI message.

    Real providers populate ``usage_metadata``; the fake model does not, so this
    is a no-op offline. Cost is only non-zero when prices are configured.
    """
    usage = getattr(response, "usage_metadata", None)
    if not usage:
        return
    provider, model = settings.llm_provider, settings.llm_model
    input_tokens = int(usage.get("input_tokens", 0) or 0)
    output_tokens = int(usage.get("output_tokens", 0) or 0)
    if input_tokens:
        LLM_TOKENS.labels(provider=provider, model=model, kind="input").inc(input_tokens)
    if output_tokens:
        LLM_TOKENS.labels(provider=provider, model=model, kind="output").inc(output_tokens)

    cost = (
        input_tokens * settings.llm_price_input_per_mtok
        + output_tokens * settings.llm_price_output_per_mtok
    ) / 1_000_000
    if cost:
        LLM_COST_USD.labels(provider=provider, model=model).inc(cost)

    log.info(
        "llm_usage",
        provider=provider,
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cost_usd=round(cost, 6),
    )


def render_latest() -> tuple[bytes, str]:
    """The current metrics exposition and its content type."""
    return generate_latest(), CONTENT_TYPE_LATEST

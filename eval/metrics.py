"""Grading logic for the evaluation harness."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.agent import AgentResult


@dataclass
class ItemGrade:
    id: str
    passed: bool
    failures: list[str] = field(default_factory=list)
    confidence: float = 0.0
    used_tools: list[str] = field(default_factory=list)
    handoff: bool = False


def grade(item_id: str, expect: dict[str, Any], result: AgentResult) -> ItemGrade:
    failures: list[str] = []

    expected_tools = expect.get("used_tools")
    if expected_tools is not None:
        missing = set(expected_tools) - set(result.used_tools)
        if missing:
            failures.append(f"missing tools {sorted(missing)} (got {result.used_tools})")

    if "handoff" in expect and bool(expect["handoff"]) != result.handoff:
        failures.append(f"handoff expected {expect['handoff']}, got {result.handoff}")

    needles = expect.get("answer_contains_any")
    if needles:
        answer = result.answer.lower()
        if not any(str(n).lower() in answer for n in needles):
            failures.append(f"answer missing any of {needles}")

    if "min_confidence" in expect and result.confidence < float(expect["min_confidence"]):
        failures.append(
            f"confidence {result.confidence:.2f} < {float(expect['min_confidence']):.2f}"
        )

    return ItemGrade(
        id=item_id,
        passed=not failures,
        failures=failures,
        confidence=result.confidence,
        used_tools=result.used_tools,
        handoff=result.handoff,
    )


def summarize(grades: list[ItemGrade]) -> dict[str, Any]:
    total = len(grades)
    passed = sum(1 for g in grades if g.passed)
    return {
        "total": total,
        "passed": passed,
        "failed": total - passed,
        "accuracy": round(passed / total, 4) if total else 0.0,
    }

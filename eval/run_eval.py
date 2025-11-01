"""Run the evaluation set through the agent and report accuracy.

Requires a migrated + seeded database (``make migrate seed``) and whatever LLM
/ embedding providers are configured. Exits non-zero when accuracy falls below
``EVAL_MIN_ACCURACY`` (default 0.80) so it can gate CI.

    python -m eval.run_eval
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path
from typing import Any

import yaml

from app.agent import run_agent
from app.db.session import dispose_engine, session_scope
from eval.metrics import ItemGrade, grade, summarize

DATASET = Path(__file__).parent / "dataset.yaml"


def load_dataset() -> list[dict[str, Any]]:
    return yaml.safe_load(DATASET.read_text(encoding="utf-8"))


async def run() -> int:
    from app.config import get_settings

    settings = get_settings()
    if settings.embedding_provider == "fake":
        print(
            "\n⚠  EMBEDDING_PROVIDER=fake — the hashing embedder is not semantic, so "
            "knowledge-base (RAG) items will score low and may hand off. Run with "
            "EMBEDDING_PROVIDER=local (or openai/voyage) for a representative score."
        )

    items = load_dataset()
    grades: list[ItemGrade] = []

    # Each item is an independent, single-turn conversation.
    for item in items:
        async with session_scope() as session:
            result = await run_agent(session, user_text=item["question"])
        grades.append(grade(item["id"], item.get("expect", {}), result))

    await dispose_engine()

    print("\nEvaluation results")
    print("=" * 72)
    for g in grades:
        mark = "✓" if g.passed else "✗"
        tools = ",".join(g.used_tools) or "-"
        print(f"  {mark}  {g.id:<18} conf={g.confidence:0.2f} tools=[{tools}] handoff={g.handoff}")
        for f in g.failures:
            print(f"         ↳ {f}")

    summary = summarize(grades)
    print("-" * 72)
    print(
        f"  accuracy {summary['accuracy']*100:0.1f}%  "
        f"({summary['passed']}/{summary['total']} passed)"
    )

    min_accuracy = float(os.getenv("EVAL_MIN_ACCURACY", "0.80"))
    if summary["accuracy"] < min_accuracy:
        print(f"\nFAIL: accuracy below threshold ({min_accuracy*100:0.0f}%)")
        return 1
    print(f"\nPASS: accuracy meets threshold ({min_accuracy*100:0.0f}%)")
    return 0


def main() -> None:
    sys.exit(asyncio.run(run()))


if __name__ == "__main__":
    main()

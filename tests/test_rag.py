from __future__ import annotations

from app.rag.ingest import _split_sections


def test_split_sections_prefixes_title():
    md = "# Returns & Refunds\n\n## Return policy\nYou can return within 30 days.\n"
    chunks = _split_sections(md)
    assert len(chunks) == 1
    heading, body = chunks[0]
    assert heading == "Returns & Refunds — Return policy"
    assert "30 days" in body


def test_split_sections_multiple_sections():
    md = (
        "# Shipping\n\n## Costs\nFree over $50.\n\n"
        "## Tracking\nEvery order has a tracking number.\n"
    )
    chunks = _split_sections(md)
    headings = [h for h, _ in chunks]
    assert headings == ["Shipping — Costs", "Shipping — Tracking"]


def test_split_sections_skips_empty_bodies():
    md = "# Title\n\n## Empty\n\n## Real\nContent here.\n"
    chunks = _split_sections(md)
    assert [h for h, _ in chunks] == ["Title — Real"]

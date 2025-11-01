from __future__ import annotations

import math

from app.embeddings.fake import FakeEmbedder


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def test_fake_embedder_is_deterministic():
    emb = FakeEmbedder(dim=384)
    v1 = emb.embed_query("where is my order")
    v2 = emb.embed_query("where is my order")
    assert v1 == v2
    assert len(v1) == 384


def test_fake_embedder_is_normalized():
    emb = FakeEmbedder(dim=128)
    v = emb.embed_query("return policy refund window")
    assert math.isclose(math.sqrt(sum(x * x for x in v)), 1.0, rel_tol=1e-6)


def test_similar_text_scores_higher_than_unrelated():
    emb = FakeEmbedder(dim=512)
    query = emb.embed_query("how do I return an item for a refund")
    related = emb.embed_query("returns and refunds policy for items")
    unrelated = emb.embed_query("overnight shipping costs and tracking")
    assert _cosine(query, related) > _cosine(query, unrelated)

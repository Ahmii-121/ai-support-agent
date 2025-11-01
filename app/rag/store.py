"""Vector search over the ``documents`` table using pgvector cosine distance."""

from __future__ import annotations

from dataclasses import dataclass

import anyio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Document
from app.embeddings import get_embedder


@dataclass
class RetrievedChunk:
    title: str
    source: str
    content: str
    score: float  # cosine similarity in [0, 1]; higher is better


async def embed_query(text: str) -> list[float]:
    embedder = get_embedder()
    # Embedding is CPU-bound/blocking (local models); keep the event loop free.
    return await anyio.to_thread.run_sync(embedder.embed_query, text)


async def search(
    session: AsyncSession, query: str, top_k: int = 4
) -> list[RetrievedChunk]:
    query_vec = await embed_query(query)
    distance = Document.embedding.cosine_distance(query_vec)
    stmt = (
        select(Document, distance.label("distance"))
        .order_by(distance.asc())
        .limit(top_k)
    )
    result = await session.execute(stmt)

    chunks: list[RetrievedChunk] = []
    for document, dist in result.all():
        # cosine_distance = 1 - cosine_similarity
        similarity = max(0.0, min(1.0, 1.0 - float(dist)))
        chunks.append(
            RetrievedChunk(
                title=document.title,
                source=document.source,
                content=document.content,
                score=round(similarity, 4),
            )
        )
    return chunks

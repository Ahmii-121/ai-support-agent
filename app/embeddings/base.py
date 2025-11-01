"""Embedder interface shared by every provider."""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class Embedder(Protocol):
    dim: int

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of documents for indexing."""
        ...

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query for retrieval."""
        ...

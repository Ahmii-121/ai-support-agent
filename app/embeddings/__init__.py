"""Provider-agnostic text embeddings.

All embedders expose the same tiny interface (``embed_documents`` /
``embed_query`` / ``dim``), so the RAG layer is provider-independent. The
default ``local`` provider (fastembed) and the ``fake`` provider both run with
no API key, so retrieval works offline.
"""

from __future__ import annotations

from functools import lru_cache

from app.config import Settings, get_settings
from app.embeddings.base import Embedder
from app.embeddings.fake import FakeEmbedder


def _build(settings: Settings) -> Embedder:
    provider = settings.embedding_provider
    dim = settings.embedding_dim

    if provider == "fake":
        return FakeEmbedder(dim=dim)

    if provider == "local":
        from app.embeddings.local import LocalEmbedder

        return LocalEmbedder(model_name=settings.embedding_model, dim=dim)

    if provider == "openai":
        from app.embeddings.remote import OpenAIEmbedder

        if not settings.openai_api_key:
            raise RuntimeError("EMBEDDING_PROVIDER=openai requires OPENAI_API_KEY")
        return OpenAIEmbedder(
            model=settings.embedding_model, dim=dim, api_key=settings.openai_api_key
        )

    if provider == "voyage":
        from app.embeddings.remote import VoyageEmbedder

        if not settings.voyage_api_key:
            raise RuntimeError("EMBEDDING_PROVIDER=voyage requires VOYAGE_API_KEY")
        return VoyageEmbedder(
            model=settings.embedding_model, dim=dim, api_key=settings.voyage_api_key
        )

    raise ValueError(f"Unknown embedding provider: {provider!r}")


@lru_cache
def get_embedder() -> Embedder:
    return _build(get_settings())


__all__ = ["get_embedder", "Embedder", "FakeEmbedder"]

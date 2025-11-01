"""Hosted embedding providers (OpenAI, Voyage AI) over plain HTTP.

Kept dependency-light on purpose: a single ``httpx`` call each, so adding a
provider never drags in a heavy SDK. ``dim`` is requested from the API where
the model supports it (OpenAI text-embedding-3), otherwise it must match the
model's native dimension.
"""

from __future__ import annotations

import httpx


class _HTTPEmbedder:
    url: str
    api_key: str
    model: str
    dim: int

    def _post(self, payload: dict) -> list[list[float]]:
        headers = {"Authorization": f"Bearer {self.api_key}"}
        with httpx.Client(timeout=30) as client:
            resp = client.post(self.url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()["data"]
        return [item["embedding"] for item in data]


class OpenAIEmbedder(_HTTPEmbedder):
    def __init__(self, model: str, dim: int, api_key: str) -> None:
        self.model = model or "text-embedding-3-small"
        self.dim = dim
        self.api_key = api_key
        self.url = "https://api.openai.com/v1/embeddings"

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._post({"model": self.model, "input": texts, "dimensions": self.dim})

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


class VoyageEmbedder(_HTTPEmbedder):
    def __init__(self, model: str, dim: int, api_key: str) -> None:
        self.model = model or "voyage-3-lite"
        self.dim = dim
        self.api_key = api_key
        self.url = "https://api.voyageai.com/v1/embeddings"

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._post({"model": self.model, "input": texts})

    def embed_query(self, text: str) -> list[float]:
        return self._post({"model": self.model, "input": [text], "input_type": "query"})[0]

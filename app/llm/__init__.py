"""Provider-agnostic LLM access.

``get_chat_model`` returns a LangChain ``BaseChatModel`` for whichever provider
is configured. Because every provider is wrapped in the same interface, the
agent graph is written once and runs against Claude, OpenAI, or the local fake
without changes.
"""

from __future__ import annotations

from functools import lru_cache

from langchain_core.language_models import BaseChatModel

from app.config import Settings, get_settings
from app.llm.fake import FakeChatModel


def _build(settings: Settings) -> BaseChatModel:
    provider = settings.llm_provider

    if provider == "fake":
        return FakeChatModel()

    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        if not settings.anthropic_api_key:
            raise RuntimeError("LLM_PROVIDER=anthropic requires ANTHROPIC_API_KEY")
        return ChatAnthropic(
            model=settings.llm_model,
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
            api_key=settings.anthropic_api_key,
            timeout=30,
        )

    if provider == "openai":
        from langchain_openai import ChatOpenAI

        if not settings.openai_api_key:
            raise RuntimeError("LLM_PROVIDER=openai requires OPENAI_API_KEY")
        return ChatOpenAI(
            model=settings.llm_model,
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
            api_key=settings.openai_api_key,
            timeout=30,
        )

    raise ValueError(f"Unknown LLM provider: {provider!r}")


@lru_cache
def get_chat_model() -> BaseChatModel:
    return _build(get_settings())


__all__ = ["get_chat_model", "FakeChatModel"]

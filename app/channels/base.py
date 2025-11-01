"""Channel interface and the normalised message types."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class InboundMessage:
    channel: str
    external_user_id: str
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class OutboundMessage:
    conversation_id: str
    text: str
    handoff: bool
    confidence: float
    used_tools: list[str] = field(default_factory=list)
    sources: list[dict[str, Any]] = field(default_factory=list)


class Channel(ABC):
    """Adapter between a transport and the agent pipeline."""

    name: str

    @abstractmethod
    def parse_inbound(self, payload: dict[str, Any]) -> InboundMessage:
        """Turn a raw transport payload into a normalised InboundMessage."""

    def render_outbound(self, out: OutboundMessage) -> dict[str, Any]:
        """Default JSON rendering; override for transport-specific shapes."""
        return {
            "conversation_id": out.conversation_id,
            "channel": self.name,
            "reply": out.text,
            "handoff": out.handoff,
            "confidence": out.confidence,
            "used_tools": out.used_tools,
            "sources": out.sources,
        }

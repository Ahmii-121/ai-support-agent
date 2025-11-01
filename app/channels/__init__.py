"""Channel adapters.

A *channel* normalises an inbound transport payload (web chat today; WhatsApp
or email tomorrow) into a common ``InboundMessage``, and renders the agent's
``OutboundMessage`` back into that transport's shape. The agent pipeline is
written against these two types only, so adding a channel means adding one
adapter — no changes to the agent, memory, or API logic.
"""

from app.channels.base import Channel, InboundMessage, OutboundMessage
from app.channels.registry import get_channel, list_channels, register_channel

__all__ = [
    "Channel",
    "InboundMessage",
    "OutboundMessage",
    "get_channel",
    "list_channels",
    "register_channel",
]

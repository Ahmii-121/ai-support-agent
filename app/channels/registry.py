"""Registry of available channels.

Register new channels (WhatsApp, email, …) here and they become available to
the API without further wiring. Each new channel is one ``Channel`` subclass
plus one ``register_channel`` call.
"""

from __future__ import annotations

from app.channels.base import Channel
from app.channels.web import WebChannel

_REGISTRY: dict[str, Channel] = {}


def register_channel(channel: Channel) -> None:
    _REGISTRY[channel.name] = channel


def get_channel(name: str) -> Channel:
    try:
        return _REGISTRY[name]
    except KeyError:
        raise KeyError(f"Unknown channel: {name!r}. Registered: {list(_REGISTRY)}") from None


def list_channels() -> list[str]:
    return sorted(_REGISTRY)


# Register built-in channels.
register_channel(WebChannel())

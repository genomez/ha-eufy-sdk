"""Deliver bridge messages internally without recorder-visible bus traffic."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.dispatcher import (
    async_dispatcher_connect,
    async_dispatcher_send,
)

from .const import DOMAIN, EVENT_TYPE

if TYPE_CHECKING:
    from collections.abc import Callable

_BRIDGE_SIGNAL = f"{DOMAIN}_bridge_message"


@callback
def async_listen_bridge_event(
    hass: HomeAssistant,
    listener: Callable[[Event], None],
    *,
    event_filter: Callable[[dict[str, Any]], bool] | None = None,
    entry_id: str | None = None,
) -> Callable[[], None]:
    """Subscribe to internal events, optionally scoped to one config entry."""

    @callback
    def handle_event(event: Event, source_entry_id: str | None) -> None:
        if entry_id is not None and entry_id != source_entry_id:
            return
        if event_filter is None or event_filter(event.data):
            listener(event)

    return async_dispatcher_connect(hass, _BRIDGE_SIGNAL, handle_event)


@callback
def async_dispatch_bridge_event(
    hass: HomeAssistant, data: dict[str, Any], *, entry_id: str | None = None
) -> None:
    """Schedule internal consumers independently of the public event allowlist."""
    async_dispatcher_send(hass, _BRIDGE_SIGNAL, Event(EVENT_TYPE, data), entry_id)

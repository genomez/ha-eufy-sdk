"""
The eufy_sdk integration — talks to a ha-eufy-sdk bridge over WebSocket.

https://github.com/mega-yfue/ha-eufy-sdk
"""

from __future__ import annotations

from copy import deepcopy
from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.const import Platform
from homeassistant.core import callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_call_later
from homeassistant.loader import async_get_loaded_integration

from .alarm_logic import PHASE_STOPPED
from .alarm_sync import alarm_event_serial, apply_alarm_event, clear_alarm
from .api import (
    EufySdkApiClient,
    EufySdkApiClientAuthenticationError,
    EufySdkApiClientCommunicationError,
)
from .arming_sync import apply_arming_mode_event
from .audit_visibility import register_audit_release_service
from .bridge_events import async_dispatch_bridge_event
from .const import (
    ALARM_AUTO_CLEAR_SECONDS,
    CONF_HOST,
    CONF_LEGACY_DOORBELL_PRESSED,
    CONF_POLL_INTERVAL,
    CONF_PORT,
    CONF_RECORDINGS_ENABLED,
    CONF_SOC_REFRESH,
    DEFAULT_POLL_INTERVAL_MIN,
    DEFAULT_SOC_REFRESH_SEC,
    DOMAIN,
    EVENT_TYPE,
    LIGHT_SAFETY_OPTIONS,
    LOGGER,
    MAX_DOORBELL_EVENT_IDS,
)
from .coordinator import EufySdkDataUpdateCoordinator
from .data import EufySdkData
from .firmware_metadata import apply_metadata_event, sync_firmware_registry
from .guard_confirmation import GuardNotifications
from .late_properties import LatePropertyDiscovery
from .light_schedule import register_schedule_service
from .person_identification import PersonIdentifications
from .property_entities import async_reconcile_property_entities
from .property_sync import apply_observation_event, apply_property_event
from .pushmap import DOORBELL_EVENT, PUBLIC_BUS_EVENTS
from .recordings import RecordingRuntime
from .recordings_http import async_register_view

if TYPE_CHECKING:
    from collections.abc import Callable
    from datetime import datetime

    from homeassistant.core import CALLBACK_TYPE, HomeAssistant

    from .data import EufySdkConfigEntry

# A stuck bridge must fail setup well before Home Assistant's startup stage limit.
_MAX_PROPERTY_TRANSPORT_FAILURES = 3

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.SWITCH,
    Platform.SELECT,
    Platform.NUMBER,
    Platform.CAMERA,
    Platform.BUTTON,
    Platform.IMAGE,
    Platform.EVENT,
    Platform.LIGHT,
    Platform.LOCK,
    Platform.ALARM_CONTROL_PANEL,
    Platform.SIREN,
]


async def _async_fetch_initial_properties(
    client: EufySdkApiClient, devices: dict[str, dict]
) -> dict[str, list[dict]]:
    """Retry transport failures once, but give up early when the bridge is stuck."""
    properties: dict[str, list[dict]] = {}
    failures = 0
    pending = [sn for sn, device in devices.items() if not device.get("error")]
    for _ in range(2):
        if not pending:
            break
        current, pending = pending, []
        for sn in current:
            try:
                properties[sn] = await client.get_properties(sn)
            except EufySdkApiClientAuthenticationError:
                message = "Bridge session unavailable during property discovery"
                raise ConfigEntryNotReady(message) from None
            except EufySdkApiClientCommunicationError as error:
                failures += 1
                if failures >= _MAX_PROPERTY_TRANSPORT_FAILURES:
                    message = "Bridge did not deliver device properties"
                    raise ConfigEntryNotReady(message) from error
                pending.append(sn)
            except Exception:  # noqa: BLE001 - keep per-device failures isolated
                LOGGER.warning(
                    "could not fetch device properties [properties_unavailable]"
                )
    if pending:
        message = "Bridge did not deliver device properties"
        raise ConfigEntryNotReady(message)
    return properties


def _alarm_lifecycle(
    hass: HomeAssistant,
    entry: EufySdkConfigEntry,
    coordinator: EufySdkDataUpdateCoordinator,
) -> Callable[[dict], None]:
    """
    Build the handler that folds a station's `alarm` pushes into its live state.

    The hub pushes a stop when it silences its alarm from the app, the keypad or
    itself, but NOT when a triggered duration simply runs out — so every start also
    arms a fallback that clears the flags after ALARM_AUTO_CLEAR_SECONDS unless a
    stop (or a new start, which re-arms it) gets there first.
    """
    timers: dict[str, CALLBACK_TYPE] = {}

    def on_alarm(evt: dict) -> None:
        phase = apply_alarm_event(coordinator, evt)
        serial = alarm_event_serial(evt)
        if phase is None or not serial:
            return
        if (cancel := timers.pop(serial, None)) is not None:
            cancel()
        if phase == PHASE_STOPPED:
            return

        @callback
        def _auto_clear(_now: datetime, sn: str = serial) -> None:
            timers.pop(sn, None)
            clear_alarm(coordinator, sn)

        timers[serial] = async_call_later(hass, ALARM_AUTO_CLEAR_SECONDS, _auto_clear)

    def _cancel_all() -> None:
        for cancel in timers.values():
            cancel()
        timers.clear()

    entry.async_on_unload(_cancel_all)
    return on_alarm


async def async_setup_entry(hass: HomeAssistant, entry: EufySdkConfigEntry) -> bool:  # noqa: C901, PLR0915 - independent platform event handlers
    """Set up eufy_sdk from a config entry."""
    poll_min = entry.options.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL_MIN)
    coordinator = EufySdkDataUpdateCoordinator(
        hass=hass,
        logger=LOGGER,
        name=DOMAIN,
        # HA reads the bridge at the same cadence the bridge polls the cloud.
        update_interval=timedelta(minutes=poll_min),
        config_entry=entry,
    )
    coordinator.defer_firmware_registry = True
    guard_notifications = GuardNotifications(hass, entry.options, entry)
    coordinator._light_safety_controllers = set()  # noqa: SLF001

    # Deliver bridge messages internally and selected events to automations; recover
    # fast when the bridge comes back. A bridge restart drops the WS and fails one
    # coordinator poll, marking every entity `unavailable`; without a nudge they stay
    # that way (and detections don't show) until the next poll, up to `poll_min` minutes
    # later. So refresh the coordinator immediately on the bridge's `ready` broadcast
    # (sent on every boot) and on a WS reconnect.
    def _refresh_now() -> None:
        hass.async_create_task(coordinator.async_request_refresh())

    def _stop_recovery() -> None:
        coordinator._clear_fast_retry(stop=True)  # noqa: SLF001

    entry.async_on_unload(_stop_recovery)
    entry.async_on_unload(guard_notifications.close)
    on_alarm = _alarm_lifecycle(hass, entry, coordinator)
    coordinator.person_identifications = PersonIdentifications(hass, entry.entry_id)
    entry.async_on_unload(coordinator.person_identifications.close)
    doorbell_event_ids: dict[tuple[str, str], None] = {}
    recordings: RecordingRuntime | None = None

    def _sync_recordings() -> None:
        """Reconcile media source discovery after every capability advertisement."""
        nonlocal recordings
        capability = getattr(client, "recordings_capability", None)
        enabled = entry.options.get(CONF_RECORDINGS_ENABLED, True) and isinstance(
            capability, dict
        )
        if recordings is not None and (
            not enabled or recordings.scope not in (None, capability.get("scopeId"))
        ):
            recordings.close()
            recordings = None
        if enabled and recordings is None:
            recordings = RecordingRuntime(client)
        entry.runtime_data.recordings = recordings

    def _close_recordings() -> None:
        if recordings is not None:
            recordings.close()

    entry.async_on_unload(_close_recordings)

    def _on_event(evt: dict) -> None:  # noqa: C901, PLR0912, PLR0915 - explicit bridge event dispatch
        if evt.get("event") == "personIdentified":
            coordinator.person_identifications.apply(evt)
            return
        # Every connection starts with hello, whichever path opened it.
        if evt.get("event") in ("hello", "ready") and runtime.property_discovery:
            runtime.property_discovery.restart()
        if evt.get("event") in ("hello", "recordings.capability"):
            _sync_recordings()
            if evt["event"] == "recordings.capability":
                return
        if evt.get("event") == "recordings.changed":
            if recordings is not None:
                recordings.changed(evt)
            _sync_recordings()
            return
        if evt.get("event") == DOORBELL_EVENT:
            serial, event_id = evt.get("deviceSn"), evt.get("eventId")
            if (
                isinstance(serial, str)
                and serial
                and isinstance(event_id, str)
                and event_id.strip()
            ):
                key = (serial, event_id)
                if key in doorbell_event_ids:
                    return
                doorbell_event_ids[key] = None
                if len(doorbell_event_ids) > MAX_DOORBELL_EVENT_IDS:
                    doorbell_event_ids.pop(next(iter(doorbell_event_ids)))
            # Identity-less pulses may be genuine repeats; never time-filter them.
        if evt.get("event") == "guardConfirmation":
            guard_notifications.apply(evt)
            coordinator.async_update_listeners()
        coordinator.apply_command_health_event(evt)
        if evt.get("event") == "cameraHealth":
            coordinator.apply_camera_health_event(evt)
        if evt.get("event") == "deviceMetadata":
            apply_metadata_event(coordinator, evt)
        async_dispatch_bridge_event(hass, evt, entry_id=entry.entry_id)
        if evt.get("event") in PUBLIC_BUS_EVENTS:
            hass.bus.async_fire(EVENT_TYPE, evt)
        event = evt.get("event")
        # Pushes can arrive before the first device snapshot. Keep internal delivery,
        # but do not mutate a cache that is not loaded yet.
        if coordinator.data is None and event in (
            "contactState",
            "armingModeChanged",
            "alarm",
        ):
            return
        if event == "contactState":
            sn = evt.get("deviceSn") or evt.get("sn")
            if sn and sn in coordinator.data and "open" in evt:
                coordinator.data[sn].setdefault("state", {})["contact"] = bool(
                    evt.get("open")
                )
                coordinator.async_update_listeners()
        elif event == "armingModeChanged":
            serial = evt.get("deviceSn") or evt.get("sn")
            if "mode" in evt:
                apply_arming_mode_event(coordinator, evt)
            elif serial and serial in coordinator.data:
                coordinator.request_state_refresh()
        elif event == "propertiesObserved":
            if apply_observation_event(coordinator, evt):
                coordinator.request_recovery_refresh()
        elif event == "propertyChanged":
            if "value" in evt:
                apply_property_event(coordinator, evt)
            else:
                serial = evt.get("deviceSn") or evt.get("sn")
                name = evt.get("property")
                if (
                    isinstance(serial, str)
                    and serial in (coordinator.data or {})
                    and isinstance(name, str)
                    and name
                ):
                    coordinator.request_state_refresh()
        elif event == "alarm":
            on_alarm(evt)
        elif event == "ready":
            coordinator.reset_camera_health()
            _refresh_now()

    def _on_reconnect() -> None:
        """Drop camera evidence from the retired transport before refreshing."""
        coordinator.reset_camera_health()
        if recordings is not None:
            recordings.reset()
        _refresh_now()

    client = EufySdkApiClient(
        host=entry.data[CONF_HOST],
        port=entry.data[CONF_PORT],
        session=async_get_clientsession(hass),
        on_event=_on_event,
        on_reconnect=_on_reconnect,
    )
    runtime = entry.runtime_data = EufySdkData(
        client=client,
        integration=async_get_loaded_integration(hass, entry.domain),
        coordinator=coordinator,
        guard_notifications=guard_notifications,
        options_snapshot=deepcopy(dict(entry.options)),
        entry_data_snapshot=deepcopy(dict(entry.data)),
    )

    try:
        await coordinator.async_config_entry_first_refresh()
        discovery = LatePropertyDiscovery(hass, entry)
        runtime.properties = await _async_fetch_initial_properties(
            client, coordinator.data
        )
    except BaseException:
        # A failed or cancelled setup will not reach async_unload_entry. Retire
        # this attempt's client and timer before HA creates another coordinator.
        await coordinator.async_abort_setup_refresh()
        _close_recordings()
        await client.close()
        raise

    coordinator.defer_firmware_registry = False
    sync_firmware_registry(hass, entry.entry_id, coordinator.data)

    if entry.options.get(CONF_RECORDINGS_ENABLED, True):
        _sync_recordings()
        if isinstance(hass.data, dict) and hass.http is not None:
            await async_register_view(hass)

    # Push the chosen poll interval to the bridge (the cloud-poll cadence lives there).
    try:
        coordinator.cloud_poll_interval_ms = await client.set_poll_ms(poll_min * 60_000)
    except Exception:  # noqa: BLE001 - a failed config push shouldn't block setup
        LOGGER.warning("could not set bridge poll interval [poll_config_failed]")

    # Safety options apply live; other options still reload the entry.
    entry.async_on_unload(entry.add_update_listener(_async_reload_on_update))

    register_schedule_service(hass, entry)
    register_audit_release_service(hass, entry)
    async_reconcile_property_entities(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    async_reconcile_property_entities(hass, entry)
    entry.async_on_unload(discovery.cancel)
    runtime.property_discovery = discovery
    discovery.restart()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: EufySdkConfigEntry) -> bool:
    """Unload a config entry and close the bridge connection."""
    if discovery := getattr(entry.runtime_data, "property_discovery", None):
        await discovery.async_stop()
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        if getattr(entry.runtime_data, "recordings", None) is not None:
            entry.runtime_data.recordings.close()
        await entry.runtime_data.client.close()
    return unloaded


async def _async_reload_on_update(
    hass: HomeAssistant, entry: EufySdkConfigEntry
) -> None:
    """Apply safety options live and reload for other entry changes."""
    runtime = entry.runtime_data
    previous = runtime.options_snapshot
    current = deepcopy(dict(entry.options))
    data = deepcopy(dict(entry.data))
    data_changed = runtime.entry_data_snapshot != data
    runtime.options_snapshot = current
    runtime.entry_data_snapshot = data
    # The first options form also saves unchanged polling/doorbell defaults.
    defaults = {
        CONF_POLL_INTERVAL: DEFAULT_POLL_INTERVAL_MIN,
        CONF_SOC_REFRESH: DEFAULT_SOC_REFRESH_SEC,
        CONF_LEGACY_DOORBELL_PRESSED: False,
        CONF_RECORDINGS_ENABLED: True,
    }
    previous_reload = defaults | {
        key: value for key, value in previous.items() if key not in LIGHT_SAFETY_OPTIONS
    }
    current_reload = defaults | {
        key: value for key, value in current.items() if key not in LIGHT_SAFETY_OPTIONS
    }
    if data_changed or previous_reload != current_reload:
        await hass.config_entries.async_reload(entry.entry_id)
        return
    if previous == current:
        return
    if (
        guard_notifications := getattr(runtime, "guard_notifications", None)
    ) is not None:
        guard_notifications.options_updated(current)
    for controller in tuple(runtime.coordinator._light_safety_controllers):  # noqa: SLF001
        try:
            controller.options_updated()
        except Exception:  # noqa: BLE001 - update the remaining lights too
            LOGGER.error(
                "could not update floodlight safety options [safety_options_failed]"
            )

"""Select platform — one select per writable enum property, plus the Preset."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any, ClassVar

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.restore_state import (
    ExtraStoredData,
    RestoredExtraData,
    RestoreEntity,
)

from . import presets
from .bridge_events import async_listen_bridge_event
from .const import ATTR_SLOTS, DOMAIN, SLOT_REREAD_SECS
from .data import manifests_for_devices
from .entity import (
    EufySdkDeviceEntity,
    EufySdkPropertyEntity,
    EufySolixEntity,
    classify,
    remove_stale_solix_entities,
    solix_devices_with,
)
from .guard_confirmation import guard_attributes
from .light_schedule import t9000_attached
from .snapshot_policy import (
    SNAPSHOT_POLICY_DEFAULT,
    SNAPSHOT_POLICY_OPTIONS,
    normalize_snapshot_policy,
)

if TYPE_CHECKING:
    from homeassistant.core import Event, HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .coordinator import EufySdkDataUpdateCoordinator
    from .data import EufySdkConfigEntry, EufySdkData


# Solarbank display screen-off timeout — set by an MQTT command (cmd 17, ff09 msgtype
# 0x68, tag a5=[01,index]), live-captured + write-verified on an AE103. The value is a
# 1-based index into the app dropdown. "Never" is a SEPARATE command (an HTTP
# low-brightness mode, not yet reversed), so it's omitted. It's not in telemetry/HTTP
# (get_device_attrs {}, no scene field, no ff09 tag), BUT an app change publishes that
# a5 command on the device /req topic, which the bridge co-subscribes to — so the SDK
# emits `displayTimeoutIndex` and this select reflects an app change.
# 1-based dropdown index → a5=[01,index] MQTT /req command (30s/5m live-captured as
# a5=01 03 / 01 05 — an MQTT write, not HTTP). "Never" = index 0 (from the app's picker
# option list). ONE ASYMMETRY: setting Never IN THE APP uses a separate non-a5 path we
# can't see, so an app→Never change won't reflect in HA (it stays on the last value);
# HA→Never and every timed change both ways do work.
DISPLAY_TIMEOUT_INDEX: dict[str, int] = {
    "10s": 1,
    "20s": 2,
    "30s": 3,
    "1m": 4,
    "5m": 5,
    "30m": 6,
    "Never": 0,
}
DISPLAY_TIMEOUT_LABEL: dict[int, str] = {v: k for k, v in DISPLAY_TIMEOUT_INDEX.items()}

MOTION_LIGHT_TIMER_LABELS: dict[int, str] = {
    30: "30 s",
    60: "1 min",
    180: "3 min",
    300: "5 min",
    900: "15 min",
}

MOTION_LIGHT_ACTIVATION_LABELS: dict[int, str] = {1: "Fast", 0: "Smart"}

DUAL_VIEW_OPTIONS = {0: "Single View", 12: "Dual View"}
LENS_ZOOM_OPTIONS = {"1x": 1, "2x": 2, "3x": 3}
LENS_ZOOM_LABELS = {level: label for label, level in LENS_ZOOM_OPTIONS.items()}
LENS_ZOOM_MODEL_DEFAULTS = {"T8425": True, "T8416": False, "T8170": False}
VIEW_MODE_OPTIONS = {
    "T8425": DUAL_VIEW_OPTIONS,
    "T8416": DUAL_VIEW_OPTIONS,
    "T8214": {
        12: "Stacked",
        2: "PiP top-left",
        3: "PiP top-right",
        4: "PiP bottom-left",
        5: "PiP bottom-right",
    },
}


def _view_mode_options(
    coordinator: EufySdkDataUpdateCoordinator, sn: str
) -> dict[int, str] | None:
    device = coordinator.data.get(sn, {})
    parent = device.get("stationSn")
    station = coordinator.data.get(parent, {})
    if (
        not device.get("error")
        and parent != sn
        and str(station.get("model", "")).upper() == "T9000"
        and not station.get("error")
    ):
        return VIEW_MODE_OPTIONS.get(str(device.get("model", "")).upper())
    return None


def _lens_zoom_supported(coordinator: EufySdkDataUpdateCoordinator, sn: str) -> bool:
    """Only offer zoom where the camera can use the acknowledging portal route."""
    device = coordinator.data.get(sn, {})
    return (
        not device.get("error")
        and str(device.get("model", "")).upper() in LENS_ZOOM_MODEL_DEFAULTS
        and t9000_attached(coordinator, sn) is True
    )


def build_property_entities(
    runtime: EufySdkData, properties: dict[str, list[dict]]
) -> list[SelectEntity]:
    """Build entities for the requested property specs."""
    coordinator = runtime.coordinator
    entities: list[SelectEntity] = [
        EufySdkSelect(coordinator, sn, spec)
        for sn in properties
        for spec in properties[sn]
        if spec["name"] != "viewMode" and classify(spec) == "select"
    ]
    entities.extend(
        EufySdkViewModeSelect(coordinator, sn, spec)
        for sn in properties
        if _view_mode_options(coordinator, sn)
        for spec in properties[sn]
        if spec["name"] == "viewMode" and classify(spec) == "select"
    )
    entities.extend(
        EufyMotionLightTimerSelect(coordinator, sn, spec)
        for sn in properties
        for dev in (coordinator.data[sn],)
        if str(dev.get("model", "")).upper() in {"T8425", "T8426"}
        and not dev.get("error")
        and t9000_attached(coordinator, sn)
        for spec in properties[sn]
        if spec["name"] == "motionLightDuration" and classify(spec) == "number"
    )
    entities.extend(
        EufyMotionLightActivationSelect(coordinator, sn, spec)
        for sn in properties
        for dev in (coordinator.data[sn],)
        if str(dev.get("model", "")).upper() in {"T8425", "T8426"}
        and not dev.get("error")
        and t9000_attached(coordinator, sn)
        for spec in properties[sn]
        if spec["name"] == "motionLightMode" and classify(spec) == "number"
    )
    return entities


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EufySdkConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create a select per writable enum property, plus Solix and preset selects."""
    coordinator = entry.runtime_data.coordinator
    entities = build_property_entities(
        entry.runtime_data, manifests_for_devices(entry.runtime_data)
    )
    entities.extend(
        EufySdkLensZoomSelect(coordinator, sn)
        for sn in coordinator.data
        if _lens_zoom_supported(coordinator, sn)
    )
    # Anker Solix: Solarbank display screen-off timeout. (The minimum-SOC / discharge
    # cutoff is now the Discharge Limit slider on the number platform.)
    for sn, _ in solix_devices_with(coordinator, "battery"):
        entities.append(EufySolixScreenOffSelect(coordinator, sn))
        # Retire the old "Minimum Battery SOC" select (superseded by the Discharge
        # Limit slider) so it doesn't linger as an unavailable entity after upgrade.
        remove_stale_solix_entities(hass, "select", f"solix_{sn}_min_soc")
    entities.extend(
        EufySdkPresetSelect(coordinator, sn)
        for sn, dev in coordinator.data.items()
        if presets.movement_supported(dev)
    )
    entities.extend(
        EufySdkSnapshotPolicySelect(coordinator, sn)
        for sn, dev in coordinator.data.items()
        if dev.get("stream")
    )
    async_add_entities(entities)


class EufySdkSelect(EufySdkPropertyEntity, SelectEntity):
    """A writable enum property as a select — options are the enum labels."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        coordinator: EufySdkDataUpdateCoordinator,
        sn: str,
        spec: dict[str, Any],
    ) -> None:
        """Build the raw<->label maps from the spec's enumValues."""
        super().__init__(coordinator, sn, spec)
        if self._prop == "recordingMode":
            self._attr_name = "RTSP recording mode"
        # enumValues is {raw: label}; JSON object keys arrive as strings.
        self._label_by_raw = {str(k): str(v) for k, v in spec["enumValues"].items()}
        if spec["name"] == "nightVision" and "2" in self._label_by_raw:
            self._label_by_raw["2"] = "Spotlights"
            if self._label_by_raw.keys() == {"0", "1", "2"}:
                self._label_by_raw = {
                    raw: self._label_by_raw[raw] for raw in ("1", "2", "0")
                }
        elif spec["name"] == "nightVision" and self._label_by_raw.keys() == {
            "0",
            "1",
            "3",
        }:
            # T8416 order as the Eufy app shows it: Infrared On, Infrared, Off.
            self._label_by_raw = {
                raw: self._label_by_raw[raw] for raw in ("3", "1", "0")
            }
        self._raw_by_label = {v: k for k, v in self._label_by_raw.items()}
        self._attr_options = list(self._label_by_raw.values())

    @property
    def extra_state_attributes(self) -> dict:
        """Keep guard intent outcomes separate from the reported mode."""
        return {
            **super().extra_state_attributes,
            **(
                {"warning": "Changing this tone sounds the siren at full volume"}
                if self._prop == "hubAlarmTone"
                else {}
            ),
            **(
                guard_attributes(self.client, self._sn)
                if self._prop == "armingMode"
                else {}
            ),
        }

    @property
    def current_option(self) -> str | None:
        """The label for the property's current raw value."""
        v = self.prop_value
        return None if v is None else self._label_by_raw.get(str(v))

    async def async_select_option(self, option: str) -> None:
        """Write the raw value behind the chosen label."""
        raw = self._raw_by_label.get(option)
        if raw is None:
            return
        # Send an int when the raw code is numeric, else the raw string.
        value: int | str = int(raw) if raw.lstrip("-").isdigit() else raw
        await self.write(value)


class EufySdkViewModeSelect(EufySdkSelect):
    """Display only the observed layout and await station confirmation on writes."""

    _named_by_translation = True
    _use_audit_property_defaults = False
    _attr_translation_key = "view_mode"

    def __init__(
        self,
        coordinator: EufySdkDataUpdateCoordinator,
        sn: str,
        spec: dict[str, Any],
    ) -> None:
        """Bind the exact View Mode domain to its advertised property."""
        options = _view_mode_options(coordinator, sn)
        if options is None:
            msg = "Unsupported View Mode camera"
            raise ValueError(msg)
        self._mode_options = options
        super().__init__(coordinator, sn, {**spec, "enumValues": options})

    @property
    def current_option(self) -> str | None:
        """Resolve the camera model's known wire values from the device snapshot."""
        return (
            super().current_option
            if _view_mode_options(self.coordinator, self._sn) == self._mode_options
            else None
        )

    async def write(self, value: Any) -> None:
        """Let the device setter confirm the write without optimistic state."""
        if _view_mode_options(self.coordinator, self._sn) != self._mode_options:
            message = "View Mode is unavailable"
            raise HomeAssistantError(message)
        await self.client.set_property(self._sn, self._prop, value)
        self.coordinator.request_state_refresh()


class EufySdkLensZoomSelect(EufySdkDeviceEntity, SelectEntity, RestoreEntity):
    """Select a zoom level and display the latest bridge report or acknowledgement."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "lens_zoom"
    _attr_options: ClassVar[list[str]] = list(LENS_ZOOM_OPTIONS)

    def __init__(self, coordinator: EufySdkDataUpdateCoordinator, sn: str) -> None:
        """Use the View Mode select's camera and property identity pattern."""
        super().__init__(coordinator, sn)
        self._attr_unique_id = f"{sn}_lensZoom"
        model = str(coordinator.data.get(sn, {}).get("model", "")).upper()
        self._attr_entity_registry_enabled_default = LENS_ZOOM_MODEL_DEFAULTS.get(
            model, False
        )

    @property
    def available(self) -> bool:
        """Require a current device and supported parent."""
        return super().available and _lens_zoom_supported(self.coordinator, self._sn)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Keep the recorder state to the selection and the standard attributes."""
        return {}

    @property
    def extra_restore_state_data(self) -> ExtraStoredData | None:
        """
        Persist the level apart from the state.

        The camera has no zoom read-back, so the last known level is kept across
        bridge reconnects and outages; a save made while the entity is unavailable
        would otherwise store "unavailable" and lose it. Always saved, so an
        unknown level is recorded too and an older state can't come back.
        """
        level = self.current_option
        if not (isinstance(level, str) and level in LENS_ZOOM_OPTIONS):
            level = None
        return RestoredExtraData({"lens_zoom": level})

    async def async_added_to_hass(self) -> None:
        """Restore the display before listening for newer bridge state."""
        await super().async_added_to_hass()
        extra = await self.async_get_last_extra_data()
        saved = extra.as_dict() if extra is not None else None
        if isinstance(saved, dict) and "lens_zoom" in saved:
            # Saved by this version: authoritative, including an unknown level.
            level = saved["lens_zoom"]
        else:
            # Saved before restore data existed: fall back to the state.
            last = await self.async_get_last_state()
            level = last.state if last is not None else None
        if isinstance(level, str) and level in LENS_ZOOM_OPTIONS:
            self._attr_current_option = level
        self.async_on_remove(
            async_listen_bridge_event(
                self.hass,
                self._handle_zoom_event,
                entry_id=self.coordinator.config_entry.entry_id,
            )
        )

    @callback
    def _handle_zoom_event(self, event: Event) -> None:
        """Apply a camera report; a bridge reconnect keeps the last known level."""
        data = event.data
        if (
            data.get("event") == "lensZoomChanged"
            and data.get("deviceSn") == self._sn
            and self.available
        ):
            level = data.get("level")
            option = LENS_ZOOM_LABELS.get(level) if type(level) is int else None
        else:
            return
        if option != self.current_option:
            self._attr_current_option = option
            self.async_write_ha_state()

    async def async_select_option(self, option: str) -> None:
        """Send one command and let the bridge publish its acknowledged value."""
        if not self.available:
            message = "Lens zoom is unavailable"
            raise HomeAssistantError(message)
        level = LENS_ZOOM_OPTIONS.get(option)
        if level is None:
            message = "Unknown lens zoom option"
            raise HomeAssistantError(message)
        await self.client.set_lens_zoom(self._sn, level)


class EufyMotionLightTimerSelect(EufySdkSelect):
    """App timer choices over the existing composite duration write path."""

    _use_audit_property_defaults = False

    def __init__(
        self,
        coordinator: EufySdkDataUpdateCoordinator,
        sn: str,
        spec: dict[str, Any],
    ) -> None:
        """Keep the duration property while giving the select its own identity."""
        super().__init__(
            coordinator, sn, {**spec, "enumValues": MOTION_LIGHT_TIMER_LABELS}
        )
        self._attr_unique_id = f"{sn}_motionLightTimer"
        self._attr_name = "Motion light timer"


class EufyMotionLightActivationSelect(EufySdkSelect):
    """App activation choices over the existing composite mode write path."""

    _use_audit_property_defaults = False

    def __init__(
        self,
        coordinator: EufySdkDataUpdateCoordinator,
        sn: str,
        spec: dict[str, Any],
    ) -> None:
        """Keep the mode number's identity while adding a visible select."""
        super().__init__(
            coordinator, sn, {**spec, "enumValues": MOTION_LIGHT_ACTIVATION_LABELS}
        )
        self._attr_unique_id = f"{sn}_motionLightActivation"
        self._attr_name = "Motion light activation"


class EufySdkSnapshotPolicySelect(EufySdkDeviceEntity, SelectEntity, RestoreEntity):
    """Choose this camera's local snapshot acquisition policy."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:camera-retake"
    _attr_options: ClassVar[list[str]] = list(SNAPSHOT_POLICY_OPTIONS)
    _attr_translation_key = "snapshot_policy"

    def __init__(self, coordinator: EufySdkDataUpdateCoordinator, sn: str) -> None:
        """Bind a local policy to one camera's stable device identity."""
        super().__init__(coordinator, sn)
        self._attr_unique_id = f"{sn}_snapshot_policy"
        self._attr_current_option = SNAPSHOT_POLICY_DEFAULT

    async def async_added_to_hass(self) -> None:
        """Restore the local choice without querying or writing the camera."""
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        self._attr_current_option = normalize_snapshot_policy(
            last.state if last else None
        )
        self._publish()

    async def async_select_option(self, option: str) -> None:
        """Store the local choice and never send it through the device API."""
        self._attr_current_option = normalize_snapshot_policy(option)
        self._publish()
        self.async_write_ha_state()

    def _publish(self) -> None:
        """Make the local choice available to this entry's camera entities."""
        self.coordinator.config_entry.runtime_data.snapshot_policy[self._sn] = (
            self._attr_current_option
        )


class EufySolixScreenOffSelect(EufySolixEntity, SelectEntity):
    """
    A Solarbank's display screen-off timeout (10s/20s/30s/1m/5m/30m/Never).

    Solix is a separate account/backend, so this is a standalone entity. The timeout is
    set by an MQTT `…/req` command carrying a 1-based dropdown index (Never = 0) — not
    an HTTP write (live-captured: 30s=a5:03, 5m=a5:05). It isn't in any HTTP read or
    passive telemetry frame, but an app change publishes that command on the `/req`
    topic, which the bridge co-subscribes to — the SDK surfaces it as
    `displayTimeoutIndex`, so this select reflects an app change live (snapshot +
    `solixReading` events). A value we set is shown optimistically.

    Two honest limitations (no code can fix without more reversing): (1) there is NO
    readable seed for the current value, so on restart it is unknown until the next
    change rather than showing a possibly-stale guess. (2) Setting "Never" IN THE APP
    uses a separate non-a5 path we can't see, so an app→Never change won't reflect here
    (it holds the last value); HA→Never (the a5=0 write) and every timed change both
    ways do work.
    """

    _attr_name = "Display Timeout"
    _attr_icon = "mdi:monitor-off"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_should_poll = False
    _attr_options: ClassVar[list[str]] = list(DISPLAY_TIMEOUT_INDEX)

    def __init__(self, coordinator: EufySdkDataUpdateCoordinator, sn: str) -> None:
        """Bind to a Solix Solarbank; seed the current index from telemetry."""
        super().__init__(coordinator, sn, "screen_off_time")
        self._current = self._label_from(self.solix_record.get("values") or {})

    @staticmethod
    def _label_from(values: dict[str, Any]) -> str | None:
        """Map a `displayTimeoutIndex` to its dropdown label, if present and known."""
        idx = values.get("displayTimeoutIndex")
        return None if idx is None else DISPLAY_TIMEOUT_LABEL.get(int(idx))

    @property
    def current_option(self) -> str | None:
        """The selected timeout (from the app's command or the last value we set)."""
        return self._current

    def _solix_update(self, values: dict[str, Any], *, snapshot: bool) -> bool:  # noqa: ARG002 - same rule for both sources
        """Adopt a known timeout label; an unknown index keeps the last one."""
        label = self._label_from(values)
        if label is None or label == self._current:
            return False
        self._current = label
        return True

    async def async_select_option(self, option: str) -> None:
        """Send the chosen timeout as its 1-based index via the bridge MQTT command."""
        index = DISPLAY_TIMEOUT_INDEX.get(option)
        if index is None:
            msg = f"unknown display timeout: {option}"
            raise HomeAssistantError(msg)
        await self.client.set_solix_display_timeout(self._sn, index)
        self._current = option
        self.async_write_ha_state()


class EufySdkPresetSelect(EufySdkDeviceEntity, SelectEntity, RestoreEntity):
    """
    Move to a stored preset when selected, retaining the local last choice.

    Which slot is chosen is not a device reading: nothing on the wire reports where
    a camera is parked or which preset it last used, so the CHOICE is local and gets
    restored across restarts. The slots themselves are the camera's, though, and are
    read from it — the count and the numbering differ by model, and only the camera
    knows which ones hold a position.
    """

    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:map-marker-multiple"
    _attr_translation_key = "preset"

    def __init__(self, coordinator: EufySdkDataUpdateCoordinator, sn: str) -> None:
        """Start from the fallback slots; the real ones arrive on the first read."""
        super().__init__(coordinator, sn)
        self._attr_unique_id = f"{sn}_preset_slot"
        self._last_read = 0.0
        self._selected_index: int | None = None
        self._apply(presets.slots_for(coordinator.config_entry, sn))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Carry the slots in the state, so the next start can restore them."""
        return {
            ATTR_SLOTS: presets.as_dicts(self._slots),
            "selected_index": self._selected_index,
        }

    async def async_added_to_hass(self) -> None:
        """Restore last run's slots and choice, then ask the camera for the truth."""
        await super().async_added_to_hass()
        entry = self.coordinator.config_entry
        last = await self.async_get_last_state()
        if last is not None:
            # Restore only slots with report/occupancy provenance. Old synthetic
            # eight-slot lists must not override the four-slot fallback.
            if restored := presets.from_dicts(last.attributes.get(ATTR_SLOTS)):
                presets.remember(entry, self._sn, restored)
                self._apply(restored)
            # Prefer the saved wire index; labeled options otherwise retain
            # their displayed one-based number.
            chosen = last.attributes.get("selected_index")
            self._select_slot(chosen if type(chosen) is int else _slot_in(last.state))
        self._publish()
        # Best-effort: the camera may be asleep, and a battery camera must not be
        # woken just to refresh a list. Whatever we already have stands until then.
        await self._reread()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Re-read the slots whenever the camera happens to be awake already."""
        # Presets can be created in the eufy app, and nothing tells us when. Rather
        # than poll — the read is P2P and would wake a battery camera — piggyback on
        # a camera that something else is already streaming, no more often than
        # SLOT_REREAD_SECS. A camera that never streams simply keeps its last list.
        if (
            presets.list_supported(self.device)
            and self.device.get("streaming")
            and self._read_is_due()
        ):
            self.hass.async_create_task(self._reread())
        super()._handle_coordinator_update()

    def _read_is_due(self) -> bool:
        """Return whether enough time has passed to ask the camera again."""
        return time.monotonic() - self._last_read >= SLOT_REREAD_SECS

    async def _reread(self) -> None:
        """Ask the camera for its slots, keeping the old ones if it cannot answer."""
        if not presets.list_supported(self.device):
            return
        self._last_read = time.monotonic()
        entry = self.coordinator.config_entry
        self._apply(await presets.async_refresh_slots(entry, self._sn))
        self._publish()
        self.async_write_ha_state()

    async def async_select_option(self, option: str) -> None:
        """Move to the selected preset and retain the choice after a successful send."""
        chosen = next((slot for slot in self._slots if slot.label == option), None)
        if chosen is None:
            msg = "Unknown preset option"
            raise HomeAssistantError(msg)
        if chosen.occupied is False:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="preset_empty",
                translation_placeholders={"slot": str(chosen.index + 1)},
            )
        await self.client.action(self._sn, presets.ACTION_GOTO, chosen.index)
        self._select_slot(chosen.index)
        self._publish()
        self.async_write_ha_state()

    def _apply(self, slots: list[presets.PresetSlot]) -> None:
        """Rebuild the options from the slots, keeping the chosen one if it survives."""
        self._slots = slots
        chosen = self._selected_index
        self._attr_options = [s.label for s in slots if s.occupied is not False] or [
            s.label for s in slots
        ]
        self._select_slot(chosen)

    def _select_slot(self, slot: int | None) -> None:
        """Select the option for a slot number, falling back to the first one."""
        choices = [s for s in self._slots if s.label in self._attr_options]
        match = next((s for s in choices if s.index == slot), None)
        chosen = match or (choices[0] if choices else None)
        self._selected_index = chosen.index if chosen else None
        self._attr_current_option = chosen.label if chosen else None

    def _publish(self) -> None:
        """Retain the local wire index independently of the app-facing label."""
        slot = self._selected_index
        if slot is not None:
            self.coordinator.config_entry.runtime_data.selected_preset[self._sn] = slot


def _slot_in(label: str | None) -> int | None:
    """Read a wire index from a numbered option, including old labeled options."""
    if not label:
        return None
    head = label.split(" ", 1)[0]
    return int(head) - 1 if head.isdigit() and int(head) > 0 else None

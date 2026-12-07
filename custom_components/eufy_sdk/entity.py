"""Base entity for eufy_sdk — one HA device per eufy device (keyed by serial)."""

# Modified for genomez S1 experimental source preview, 2026-10-17.
# Successful floodlight writes show the requested state within bounded settling.

from __future__ import annotations

import asyncio
import math
import re
from typing import TYPE_CHECKING, Any

from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import (
    CommandReceipt,
    EufySdkApiClientError,
    command_health,
    command_health_event,
    late_contrary_event,
)
from .audit_visibility import (
    APP_CONTROL_MARKER,
    app_control_hidden_default,
    hidden_default,
    reviewed_control_marker,
)
from .bridge_events import async_listen_bridge_event
from .const import ATTRIBUTION, DOMAIN, SOLIX_READING_EVENT
from .coordinator import EufySdkDataUpdateCoordinator
from .firmware_metadata import firmware_version
from .inventory_evidence import inventory_attributes
from .light_correction import LightCorrection
from .pushmap import DETECTION_EVENTS

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator

    from homeassistant.core import Event, HomeAssistant

    from .api import EufySdkApiClient


@callback
def remove_stale_solix_entities(
    hass: HomeAssistant, platform: str, *unique_ids: str
) -> None:
    """
    Drop retired Solix entities from the registry by unique_id, if present.

    Superseded Solix entities (e.g. a read-only sensor replaced by a writable slider,
    or a select replaced by it) leave a registry row that otherwise lingers as an
    unavailable entity after upgrade; each platform's setup calls this to clear its own.
    """
    registry = er.async_get(hass)
    for uid in unique_ids:
        entity_id = registry.async_get_entity_id(platform, DOMAIN, uid)
        if entity_id:
            registry.async_remove(entity_id)


def solix_devices_with(
    coordinator: EufySdkDataUpdateCoordinator, capability: str
) -> Iterator[tuple[str, dict]]:
    """
    Yield `(sn, record)` for each Solix device advertising `capability`.

    Solix is a separate account/backend, kept off the coordinator's main `data` under
    `solix_devices` (absent unless the bridge has SOLIX_* configured). Every platform's
    setup filters that map to the devices it builds entities for — a Solarbank by
    `"battery"`, the meter by `"energyMeter"` — so this centralises the `getattr` guard
    and the capability test they'd otherwise each repeat.
    """
    solix = getattr(coordinator, "solix_devices", {}) or {}
    for sn, dev in solix.items():
        if capability in dev.get("capabilities", []):
            yield sn, dev


def solix_device_info(coordinator: EufySdkDataUpdateCoordinator, sn: str) -> DeviceInfo:
    """
    Build the HA device for an Anker Solix serial.

    Solix devices get their own `solix:<sn>` identifier so they never merge with a eufy
    device, and every Solix entity must build exactly this so they share one device.
    """
    dev = coordinator.solix_devices.get(sn, {})
    return DeviceInfo(
        identifiers={(DOMAIN, f"solix:{sn}")},
        name=dev.get("name") or sn,
        manufacturer="Anker Solix",
        model=dev.get("productCode"),
        sw_version=dev.get("firmware"),
        serial_number=sn,
    )


class EufySolixEntity(Entity):
    """
    An entity on one Anker Solix device, fed by its telemetry.

    Solix is a separate account/backend, so these are not coordinator (device-list)
    entities: values seed from the bridge's `solix.devices` snapshot and then arrive as
    `solixReading` bus events. The snapshot is also polled by the coordinator, and with
    `_track_snapshot` the entity adopts it too — a backstop for a metric that rides an
    infrequent frame, whose live event may have been missed.

    Each subclass names the telemetry keys it `watch`es; the latest value of each is
    kept in `_solix_values`, and a change re-renders the entity. A subclass whose keys
    need more than "keep the latest value" overrides `_solix_update`.
    """

    _attr_has_entity_name = True
    # Whether to also adopt values from the coordinator's polled Solix snapshot.
    _track_snapshot = True

    def __init__(
        self,
        coordinator: EufySdkDataUpdateCoordinator,
        sn: str,
        unique_key: str,
        watch: Iterable[str] = (),
    ) -> None:
        """Bind to a Solix serial, seeding the watched values from its snapshot."""
        self._coordinator = coordinator
        self._sn = sn
        self._watch = tuple(watch)
        values = self.solix_record.get("values") or {}
        self._solix_values: dict[str, Any] = {k: values.get(k) for k in self._watch}
        self._solix_snapshot_generation = getattr(
            coordinator, "solix_snapshot_generation", None
        )
        self._attr_unique_id = f"solix_{sn}_{unique_key}"
        self._attr_device_info = solix_device_info(coordinator, sn)

    @property
    def solix_record(self) -> dict[str, Any]:
        """The latest `solix.devices` record for this serial ({} once it is gone)."""
        return self._coordinator.solix_devices.get(self._sn, {})

    @property
    def client(self) -> EufySdkApiClient:
        """The bridge client this entity's config entry talks through."""
        return self._coordinator.config_entry.runtime_data.client

    @property
    def available(self) -> bool:
        """Available while the bridge still lists this Solix device."""
        return self._sn in getattr(self._coordinator, "solix_devices", {})

    def solix_value(self, key: str) -> Any:
        """Return the latest value of a watched key (None until it has been seen)."""
        return self._solix_values.get(key)

    async def async_added_to_hass(self) -> None:
        """Subscribe to live readings (and the coordinator snapshot, if tracked)."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_listen_bridge_event(self.hass, self._handle_solix_event)
        )
        if self._track_snapshot:
            self.async_on_remove(
                self._coordinator.async_add_listener(self._handle_solix_snapshot)
            )
            self._handle_solix_snapshot()

    @callback
    def _handle_solix_event(self, event: Event) -> None:
        """Apply a `solixReading` addressed to this device."""
        data = event.data
        if data.get("event") != SOLIX_READING_EVENT or data.get("deviceSn") != self._sn:
            return
        if self._solix_update(data.get("values") or {}, snapshot=False):
            self.async_write_ha_state()

    @callback
    def _handle_solix_snapshot(self) -> None:
        """Apply the coordinator's polled snapshot of this device."""
        generation = getattr(self._coordinator, "solix_snapshot_generation", None)
        if isinstance(generation, int):
            if generation == self._solix_snapshot_generation:
                return
            self._solix_snapshot_generation = generation
        if self._solix_update(self.solix_record.get("values") or {}, snapshot=True):
            self.async_write_ha_state()

    def _solix_update(self, values: dict[str, Any], *, snapshot: bool) -> bool:
        """
        Adopt the watched keys present in `values`; return True if any changed.

        A snapshot holds the bridge's last known value per key, where None means "not
        seen", so a None there never overwrites a value the entity already has.
        """
        changed = False
        for key in self._watch:
            if key not in values or (snapshot and values[key] is None):
                continue
            if values[key] != self._solix_values.get(key):
                self._solix_values[key] = values[key]
                changed = True
        return changed


# A device→cloud settings change (e.g. camera enable/disable) lags the P2P write
# by a few seconds. So on write we hold the just-written value optimistically and
# reconcile via a delayed cloud re-pull: the hold is released ACTIVELY after that
# pull (not on a timeout), so the entity always re-renders to the true state — if
# the write didn't take, it reverts to the real value then.
POST_WRITE_REFRESH_SECS = 20
LIGHT_SETTLE_MAX_SECS = 30
LIGHT_CONTRADICTION_SECS = 8
LIGHT_ACK_DISPLAY_SECS = 45


class EufySdkDeviceEntity(CoordinatorEntity[EufySdkDataUpdateCoordinator]):
    """An entity attached to one eufy device (`sn`), from the bridge device list."""

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True
    _audit_visibility_marker: str | None = None

    def __init__(self, coordinator: EufySdkDataUpdateCoordinator, sn: str) -> None:
        """Bind to a device serial and build its HA device_info."""
        super().__init__(coordinator)
        self._sn = sn
        dev = coordinator.data.get(sn, {})
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, sn)},
            name=dev.get("name") or sn,  # the user's device name (e.g. "Dining room")
            manufacturer="eufy",
            model=dev.get("model") or dev.get("codec"),  # the model code, not the codec
            serial_number=sn,
            **({"sw_version": version} if (version := firmware_version(dev)) else {}),
        )

    def _apply_audit_default(self, marker: str) -> None:
        """Default this entity to disabled and hidden on first registration."""
        self._audit_visibility_marker = marker
        self._attr_entity_registry_enabled_default = False
        self._attr_entity_registry_visible_default = False

    def get_initial_entity_options(self) -> er.EntityOptionsType | None:
        """Record audit ownership when the registry creates a new identity."""
        options = super().get_initial_entity_options()
        if self._audit_visibility_marker is None:
            return options
        initial = dict(options or {})
        initial[DOMAIN] = {
            **initial.get(DOMAIN, {}),
            self._audit_visibility_marker: {
                "version": 1,
                "owned": True,
                "owned_disabled": True,
            },
        }
        return initial

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose roster quality separately from property observations."""
        return inventory_attributes(
            getattr(getattr(self, "coordinator", None), "inventory_evidence", None),
            getattr(self, "_sn", ""),
        )

    @property
    def device(self) -> dict:
        """Return the latest device record (sn/name/codec/capabilities/stream)."""
        return self.coordinator.data.get(self._sn, {})

    @property
    def client(self) -> EufySdkApiClient:
        """The bridge client this entity's config entry talks through."""
        return self.coordinator.config_entry.runtime_data.client

    @property
    def available(self) -> bool:
        """Available while the bridge still reports this device."""
        return super().available and self._sn in self.coordinator.data

    @callback
    def _async_write_ha_state(self) -> None:
        """Keep shutdown transport failures out of the final restore-state dump."""
        if self.hass.is_stopping:
            return
        super()._async_write_ha_state()


def label_for(prop: str) -> str:
    """Turn a camelCase name into a human label ('statusLed' -> 'Status Led')."""
    spaced = re.sub(r"(?<!^)(?=[A-Z])", " ", prop)
    return spaced[:1].upper() + spaced[1:]


def has_capability(record: dict | None, capability: str) -> bool:
    """Whether a device record (from the bridge device list) declares a capability."""
    return capability in (record or {}).get("capabilities", [])


# Properties that stay a PRIMARY control (no entity_category), so they sit in the
# device's main Controls area rather than under Configuration. Everything else writable
# is a setting — the old eufy integration kept only enable/disable up top.
PRIMARY_CONTROL_PROPS = frozenset({"enabled"})


def is_setting(prop: str) -> bool:
    """Return True when a writable property is a setting, not a primary control."""
    return prop not in PRIMARY_CONTROL_PROPS


def classify(spec: dict[str, Any], *, t9000: bool = False) -> str | None:
    """
    Route one property spec to exactly one platform, so no two platforms claim it.

    A `kind: "bitfield"` (e.g. `aiDetectType`) is never a scalar you'd nudge — it's a
    pack of bits — so it routes to "bitfield" for bespoke handling (see bespoke.py):
    writable known ones become per-bit switches, others a read-only sensor.

    A writable number is only a `number` when it has a real scale (`kind` other than
    bitfield, or a `unit`) — a bounded quantity you'd adjust (brightness %, a timer).
    Otherwise it's an opaque code and becomes a read-only sensor, as does a writable
    enum with no options to choose from.
    """
    if (
        spec.get("unexposed") is True
        or spec.get("raw") is True
        or (
            spec.get("name") == "viewMode"
            and (
                not spec.get("writable")
                or not spec.get("enumValues")
                or spec.get("writeOnly")
            )
        )
    ):
        return None
    t, writable, kind = spec.get("type"), spec.get("writable"), spec.get("kind")
    if kind == "bitfield":
        return "sensor" if t9000 and not writable else "bitfield"
    # A fixed set of choices (enumValues) is a select when writable, a labelled sensor
    # otherwise — regardless of the wire `type`, since some enums ride a numeric param
    # (e.g. hubAlarmTone is type "number", kind "enum").
    if spec.get("enumValues"):
        return "select" if writable else "sensor"
    has_scale = bool(kind or spec.get("unit"))
    if t == "bool":
        return "switch" if writable else "binary_sensor"
    if t == "number":
        return "number" if (writable and has_scale) else "sensor"
    return "sensor" if t in ("string", "enum") else None


class EufySdkPropertyEntity(EufySdkDeviceEntity):
    """An entity bound to one property, reading its live value from the `state` map."""

    # Subclasses that name themselves through a translation key set this. Home
    # Assistant lets `_attr_name` win over a translation key, so a subclass that
    # sets both would silently show the property's own label instead of its name —
    # every per-bit switch reading "Ai Detect Type", say.
    _named_by_translation = False
    _app_visibility_domain: str | None = None
    _use_audit_property_defaults = True
    _light_correction: LightCorrection | None = None

    def __init__(
        self,
        coordinator: EufySdkDataUpdateCoordinator,
        sn: str,
        spec: dict[str, Any],
    ) -> None:
        """Bind to a property spec ({name, type, unit, kind, writable, enumValues})."""
        super().__init__(coordinator, sn)
        self._spec = spec
        self._prop: str = spec["name"]
        if self._use_audit_property_defaults:
            if app_control_hidden_default(
                coordinator, sn, self._app_visibility_domain, self._prop
            ):
                self._apply_audit_default(APP_CONTROL_MARKER)
            elif classify(spec) in {"select", "switch", "number"} and hidden_default(
                coordinator, sn, self._prop, spec
            ):
                self._apply_audit_default(
                    reviewed_control_marker(coordinator, sn, self._prop)
                )
        self._attr_unique_id = f"{sn}_{self._prop}"
        if not self._named_by_translation:
            self._attr_name = label_for(self._prop)
        self._post_write_unsub: Callable[[], None] | None = None
        self._light_guard_owner: int | None = None
        self._light_guard_value: Any = None
        self._light_ack_display = False
        self._light_candidate_generation = 0
        self._light_deadline_unsub: Callable[[], None] | None = None
        self._light_candidate_unsub: Callable[[], None] | None = None
        self._light_state_seen: tuple[Any, int, Any] | None = None
        self._light_finish: Callable[[Any], None] | None = None
        self._post_write_owner: int | None = None
        self._refresh_owner_watermark = 0
        self._assumed_value: Any = None
        self._optimistic_owner: int | None = None
        self._write_generation = 0
        self._report_generation = 0
        self._lifecycle_generation = 0
        self._pending_reconcile: tuple[int, int, int] | None = None
        self._property_event_unsub: Callable[[], None] | None = None
        self._removed = False
        self._command_receipt: CommandReceipt | None = None
        self._command_profile: str | None = None
        self._write_tasks: set[asyncio.Task] = set()
        self._light_correction = (
            LightCorrection(self) if self._prop == "light" else None
        )
        self._command_health_snapshot: dict | None = None

    async def async_added_to_hass(self) -> None:
        """Subscribe to valued reports for this property in this lifecycle."""
        self._lifecycle_generation += 1
        lifecycle = self._lifecycle_generation
        self._removed = False
        await super().async_added_to_hass()
        self._remove_property_listener()

        @callback
        def handle_report(event: Event) -> None:
            if lifecycle == self._lifecycle_generation:
                self._handle_property_changed(event)

        self._property_event_unsub = async_listen_bridge_event(
            self.hass, handle_report, event_filter=self._property_event_filter
        )
        self.async_on_remove(self._remove_property_listener)
        self._sync_command_health()
        if self._light_correction is not None:
            await self._light_correction.async_added()

    @callback
    def _sync_command_health(self) -> None:
        """Adopt each new snapshot projection once without extending cooldowns."""
        if self._prop != "light" or self._removed:
            return
        health = (self.coordinator.data or {}).get(self._sn, {}).get("commandHealth")
        if health is self._command_health_snapshot or command_health(health) is None:
            return
        self._command_health_snapshot = health
        if self._light_correction is None:
            self._light_correction = LightCorrection(self)
        self._light_correction.health(health)

    @callback
    def _remove_property_listener(self) -> None:
        """Remove the listener once, including when HA runs removal callbacks."""
        if self._property_event_unsub is not None:
            self._property_event_unsub()
            self._property_event_unsub = None

    @callback
    def _property_event_filter(self, data: dict[str, Any]) -> bool:
        """Match the HA event data dictionary using the cache scalar contract."""
        if self._prop == "light" and not self._removed:
            if data.get("sn") == self._sn and command_health_event(data) is not None:
                return True
            if data.get("event") in {"bridgeDisconnected", "ready"}:
                return True
            if data.get("deviceSn") == self._sn and (
                data.get("event") in DETECTION_EVENTS
                or data.get("event") == "propertiesObserved"
            ):
                return True
            if (
                data.get("deviceSn") == self._sn
                and late_contrary_event(data) is not None
            ):
                return True
        if (
            self._removed
            or data.get("event") != "propertyChanged"
            or (data.get("deviceSn") or data.get("sn")) != self._sn
            or data.get("property") != self._prop
            or self._sn not in (self.coordinator.data or {})
            or "value" not in data
        ):
            return False
        value = data["value"]
        return value is None or (
            type(value) in (bool, int, float, str)
            and not (isinstance(value, float) and not math.isfinite(value))
        )

    @callback
    def _handle_property_changed(self, event: Event) -> None:  # noqa: PLR0911, PLR0912
        """Keep bounded light settling; release other holds on reports."""
        if not self._property_event_filter(event.data):
            return
        if event.data.get("event") == "commandHealth":
            if self._light_correction is None:
                self._light_correction = LightCorrection(self)
            self._light_correction.health(event.data)
            return
        if event.data.get("event") == "bridgeDisconnected":
            self._command_health_snapshot = None
            if self._light_correction is not None:
                self._light_correction.reset_observations()
                self.async_write_ha_state()
            return
        if event.data.get("event") == "ready":
            self._command_health_snapshot = None
            if self._light_correction is not None:
                self._light_correction.new_runtime()
                self._light_correction.reset_health()
                self._light_correction.reset_observations()
            return
        if event.data.get("event") == "lateContraryEffect":
            if (
                self._light_correction is None
                and getattr(self.client, "late_contrary_effects_supported", False)
                is True
            ):
                self._light_correction = LightCorrection(self)
            if self._light_correction is not None:
                self._light_correction.event(event.data)
            return
        if event.data.get("event") == "propertiesObserved":
            if self._light_correction is not None:
                self._light_correction.observe(event.data)
            return
        if event.data.get("event") in DETECTION_EVENTS:
            if (
                self._light_correction is None
                and getattr(self.client, "late_contrary_effects_supported", False)
                is True
            ):
                self._light_correction = LightCorrection(self)
            if self._light_correction is not None:
                self._light_correction.motion()
            return
        # A report during RPC has unknown ordering relative to the command.
        # Non-light properties keep it authoritative; successful light writes
        # present the request while fresh contrary evidence bounds correction.
        self._report_generation += 1
        # Uncorrelated light reports may arrive after a matching report. Keep
        # the recent-command guard; cache and receipts still update.
        if self._prop == "light" and self._light_guard_owner is not None:
            self._update_light_candidate(force=True)
            return
        if self._post_write_unsub is not None:
            self._post_write_unsub()
            self._post_write_unsub = None
        self._post_write_owner = None
        self._pending_reconcile = None
        self._optimistic_owner = None
        self._assumed_value = None
        self.async_write_ha_state()

    @property
    def prop_value(self) -> Any:
        """The settling/optimistic value if set, else the device's live state."""
        if self._prop == "light" and self._light_guard_owner is not None:
            return self._light_guard_value
        if self._assumed_value is not None:
            return self._assumed_value
        return self.device.get("state", {}).get(self._prop)

    @property
    def write_only(self) -> bool:
        """Whether this property accepts writes without reporting its value."""
        return bool(self._spec.get("writeOnly"))

    async def write(self, value: Any) -> None:
        """Record explicit intent without delaying the existing command path."""
        controller = self._light_correction
        tracked = controller is not None and controller.enabled and not self._removed
        if tracked:
            controller.start(value)
        try:
            await self._write(value)
        finally:
            if tracked:
                controller.explicit_finished()

    async def _write(self, value: Any) -> None:  # noqa: C901, PLR0912, PLR0915
        """Keep successful optimistic state owned by the latest write/lifecycle."""
        if self._removed:
            return
        self._write_generation += 1
        owner = self._write_generation
        report_generation = self._report_generation
        lifecycle = self._lifecycle_generation
        safety_runtime = (
            self._light_correction.runtime_generation
            if self._light_correction is not None
            else None
        )
        light_marker = self._light_state_marker() if self._prop == "light" else None
        refresh_eligibility = (
            self._prop == "light"
            and type(value) is bool
            and self.client.bounded_state_writes_supported
        )
        bounded = False
        task = asyncio.current_task()
        if not hasattr(self, "_write_tasks"):
            self._write_tasks = set()
        if refresh_eligibility:
            self._write_tasks.add(task)
        try:
            if refresh_eligibility:
                # Station facts can arrive after entity setup. Read eligibility
                # at the write boundary rather than retaining that setup snapshot.
                specs = await self.client.get_properties(self._sn)
                if self._removed or lifecycle != self._lifecycle_generation:
                    return
                if owner != self._write_generation:
                    message = "command_superseded_before_send"
                    raise EufySdkApiClientError(message)
                bounded = any(
                    spec.get("name") == self._prop
                    and spec.get("boundedStateWrites") is True
                    for spec in specs
                )
                self._spec["boundedStateWrites"] = bounded
            admitted = False

            def explicit_guard() -> bool:
                nonlocal admitted
                admitted = True
                return True

            try:
                if bounded:
                    receipt = await self.client.set_property(
                        self._sn,
                        self._prop,
                        value,
                        bounded=True,
                        **(
                            {"_send_guard": explicit_guard}
                            if self._light_correction is not None
                            and self._light_correction.enabled
                            else {}
                        ),
                    )
                else:
                    receipt = await self.client.set_property(
                        self._sn, self._prop, value
                    )
            except BaseException as error:
                if (
                    admitted
                    and getattr(error, "send_attempted", None) is not False
                    and self._light_correction is not None
                    and safety_runtime == self._light_correction.runtime_generation
                ):
                    self._light_correction.uncertain_outcome()
                raise
        finally:
            self._write_tasks.discard(task)

        if self._removed or lifecycle != self._lifecycle_generation:
            return
        if (
            self._light_correction is not None
            and safety_runtime != self._light_correction.runtime_generation
        ):
            return
        if owner == self._write_generation and self._light_correction is not None:
            self._light_correction.receipt(receipt)
        elif self._light_correction is not None:
            self._light_correction.track_recovery(receipt)
        if isinstance(receipt, CommandReceipt) and not receipt.accepted:
            if owner == self._write_generation:
                self._command_receipt = receipt
                self._command_profile = "bounded-state-v1"
                self.async_write_ha_state()
            phase = "after_send" if receipt.send_attempted else "before_send"
            message = (
                f"command_superseded_{phase}"
                if receipt.superseded
                else f"command_{receipt.status}"
            )
            raise EufySdkApiClientError(message)
        if owner != self._write_generation:
            if not self.write_only and (
                not isinstance(receipt, CommandReceipt) or receipt.accepted
            ):
                self._schedule_post_write_refresh(owner)
            return
        if isinstance(receipt, CommandReceipt):
            self._command_receipt = receipt
            self._command_profile = "bounded-state-v1"
        elif bounded:
            self._command_receipt = None
            self._command_profile = "legacy"
        if isinstance(receipt, CommandReceipt) and receipt.status == "pending_accepted":
            self._present_pending_acceptance(owner)
            return
        if owner == self._write_generation and (
            self._prop == "light" or report_generation == self._report_generation
        ):
            self._pending_reconcile = None
            self._assumed_value = value
            self._optimistic_owner = owner
            if self._prop == "light":
                self._start_light_settle(
                    owner,
                    lifecycle,
                    value,
                    acknowledged=isinstance(receipt, CommandReceipt)
                    and receipt.status == "acknowledged",
                )
                if (
                    light_marker != self._light_state_marker()
                    or report_generation != self._report_generation
                ):
                    self._update_light_candidate(force=True)
            self.async_write_ha_state()
        if not self.write_only:
            self._schedule_post_write_refresh(owner)

    def _present_pending_acceptance(self, owner: int) -> None:
        """Keep the reported state until a report shows the slow light acted."""
        # The station has not reached the light yet, so any older hold is
        # retired rather than presenting a value the light has not taken.
        self._clear_light_settle()
        self._pending_reconcile = None
        self._assumed_value = None
        self._optimistic_owner = None
        self.async_write_ha_state()
        self._schedule_post_write_refresh(owner)

    @callback
    def _clear_light_settle(self) -> None:
        """Cancel both presentation timers without changing the shared cache."""
        for name in ("_light_deadline_unsub", "_light_candidate_unsub"):
            cancel = getattr(self, name, None)
            if cancel is not None:
                cancel()
                setattr(self, name, None)
        self._light_guard_owner = None
        self._light_guard_value = None
        self._light_ack_display = False
        self._light_candidate_generation = (
            getattr(self, "_light_candidate_generation", 0) + 1
        )

    def _start_light_settle(
        self, owner: int, lifecycle: int, value: Any, *, acknowledged: bool = False
    ) -> None:
        """Hold ACK display for at most 45 seconds; legacy success uses a debounce."""
        self._clear_light_settle()
        self._light_guard_owner = owner
        self._light_guard_value = value
        self._light_ack_display = acknowledged
        self._light_state_seen = self._light_state_marker()

        @callback
        def finish(_now: Any) -> None:
            if (
                self._removed
                or lifecycle != self._lifecycle_generation
                or owner != self._light_guard_owner
            ):
                return
            self._clear_light_settle()
            if self._optimistic_owner == owner:
                self._optimistic_owner = None
                self._assumed_value = None
                self._pending_reconcile = None
            self.async_write_ha_state()

        self._light_finish = finish
        self._light_deadline_unsub = async_call_later(
            self.hass,
            LIGHT_ACK_DISPLAY_SECS if acknowledged else LIGHT_SETTLE_MAX_SECS,
            finish,
        )

    @callback
    def _light_state_marker(self) -> tuple[Any, int, Any]:
        """Separate light/snapshot evidence from unrelated listener updates."""
        receipt = (
            (self.coordinator.property_observations or {})
            .get(self._sn, {})
            .get(self._prop, {})
        )
        return (
            self.device.get("state", {}).get(self._prop),
            self.coordinator.completed_snapshot_generation,
            receipt.get("observed_at"),
        )

    @callback
    def _update_light_candidate(self, *, force: bool = False) -> None:
        """Release ACK display on agreement; keep contrary reports until expiry."""
        if self._light_guard_owner is None:
            return
        marker = self._light_state_marker()
        if not force and marker == self._light_state_seen:
            return
        self._light_state_seen = marker
        value = self.device.get("state", {}).get(self._prop)
        if value == self._light_guard_value and (
            not self._light_ack_display or type(value) is bool
        ):
            if self._light_ack_display:
                self._light_finish(None)
                return
            if self._optimistic_owner == self._light_guard_owner:
                self._optimistic_owner = None
                self._assumed_value = None
                self._pending_reconcile = None
            if self._light_candidate_unsub is not None:
                self._light_candidate_unsub()
                self._light_candidate_unsub = None
                self._light_candidate_generation += 1
        elif type(value) is not bool:
            if self._light_candidate_unsub is not None:
                self._light_candidate_unsub()
                self._light_candidate_unsub = None
                self._light_candidate_generation += 1
        elif not self._light_ack_display and self._light_candidate_unsub is None:
            generation = self._light_candidate_generation
            finish = self._light_finish

            @callback
            def settle(now: Any) -> None:
                if generation == self._light_candidate_generation:
                    finish(now)

            self._light_candidate_unsub = async_call_later(
                self.hass, LIGHT_CONTRADICTION_SECS, settle
            )

    def _schedule_post_write_refresh(self, owner: int) -> None:
        """Catch up successful writes without superseding a newer read owner."""
        if self._removed or owner < self._refresh_owner_watermark:
            return
        if self._post_write_unsub is not None:
            self._post_write_unsub()
        lifecycle = self._lifecycle_generation
        self._refresh_owner_watermark = owner
        self._post_write_owner = owner

        @callback
        def refresh(now: Any) -> None:
            self._post_write_refresh(now, owner, lifecycle)

        self._post_write_unsub = async_call_later(
            self.hass, POST_WRITE_REFRESH_SECS, refresh
        )

    @callback
    def _post_write_refresh(
        self, _now: Any, owner: int | None = None, lifecycle: int | None = None
    ) -> None:
        """Fire the delayed post-write reconcile."""
        if owner is None:
            owner = self._post_write_owner
        if lifecycle is None:
            lifecycle = self._lifecycle_generation
        if (
            self._removed
            or lifecycle != self._lifecycle_generation
            or owner is None
            or owner != self._post_write_owner
        ):
            return
        self._post_write_unsub = None
        self._post_write_owner = None
        self.hass.async_create_task(self._reconcile(owner, lifecycle))

    async def _reconcile(self, owner: int, lifecycle: int | None = None) -> None:
        """Request a pull; release only after a successful new snapshot completes."""
        if lifecycle is None:
            lifecycle = self._lifecycle_generation
        if self._removed or lifecycle != self._lifecycle_generation:
            return
        if self._optimistic_owner == owner:
            self._pending_reconcile = (
                owner,
                lifecycle,
                self.coordinator.snapshot_generation,
            )
        await self.coordinator.async_request_refresh()
        if self._release_reconciled_hold():
            if self._prop == "light":
                self._update_light_candidate()
            self.async_write_ha_state()

    @callback
    def _release_reconciled_hold(self) -> bool:
        """Require successful snapshot provenance, including debounced completion."""
        if self._pending_reconcile is None:
            return False
        owner, lifecycle, required_generation = self._pending_reconcile
        if (
            not self._removed
            and lifecycle == self._lifecycle_generation
            and self._optimistic_owner == owner
            and self.coordinator.last_update_success is True
            and self.coordinator.completed_snapshot_generation > required_generation
        ):
            self._pending_reconcile = None
            self._optimistic_owner = None
            self._assumed_value = None
            return True
        return False

    @callback
    def _handle_coordinator_update(self) -> None:
        """Complete delayed reconciliation when a debounced snapshot arrives."""
        if self._removed:
            return
        self._release_reconciled_hold()
        if self._prop == "light":
            self._sync_command_health()
            if self._light_correction is not None:
                self._light_correction.check_policy()
            self._update_light_candidate()
        super()._handle_coordinator_update()

    async def async_will_remove_from_hass(self) -> None:
        """Invalidate writes, queued callbacks and pulls when this lifecycle ends."""
        self._removed = True
        if self._light_correction is not None:
            self._light_correction.stop("closed")
        for task in tuple(getattr(self, "_write_tasks", ())):
            if task is not asyncio.current_task():
                task.cancel()
        self._lifecycle_generation += 1
        self._write_generation += 1
        self._report_generation += 1
        self._remove_property_listener()
        self._clear_light_settle()
        if self._post_write_unsub is not None:
            self._post_write_unsub()
            self._post_write_unsub = None
        self._post_write_owner = None
        self._pending_reconcile = None
        self._optimistic_owner = None
        self._assumed_value = None
        await super().async_will_remove_from_hass()

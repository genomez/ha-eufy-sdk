"""Number platform — one number per writable numeric property."""

from __future__ import annotations

import logging
import math
from datetime import timedelta
from typing import TYPE_CHECKING, Any, NamedTuple

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_interval

from .const import (
    CONF_SOC_REFRESH,
    DEFAULT_SOC_REFRESH_SEC,
)
from .data import manifests_for_devices
from .entity import (
    EufySdkPropertyEntity,
    EufySolixEntity,
    classify,
    has_capability,
    solix_devices_with,
)
from .light import LIGHT_OWNED_PROPS

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .coordinator import EufySdkDataUpdateCoordinator
    from .data import EufySdkConfigEntry, EufySdkData


# Older manifests and properties without numeric metadata retain these ranges.
_LOGGER = logging.getLogger(__name__)
_RANGE_BY_KIND = {"percent": (0, 100), "seconds": (0, 86400), "degrees": (0, 360)}
_DEFAULT_RANGE = (0, 65535)
# Kinds with a small, bounded range read better as a slider than a text box.
_SLIDER_KINDS = {"percent", "degrees"}


def _finite_number(value: Any) -> bool:
    """Accept finite JSON numbers without treating booleans as bounds."""
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def build_property_entities(
    runtime: EufySdkData, properties: dict[str, list[dict]]
) -> list[NumberEntity]:
    """Build entities for the requested property specs."""
    coordinator = runtime.coordinator
    return [
        EufySdkNumber(coordinator, sn, spec)
        for sn in properties
        for spec in properties[sn]
        if classify(spec) == "number"
        # The light platform owns lightBrightness for smart_light (see switch.py).
        and not (
            spec["name"] in LIGHT_OWNED_PROPS
            and has_capability(coordinator.data[sn], "smart_light")
        )
    ]


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    entry: EufySdkConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create numbers for writable properties, plus Solix SOC-limit sliders."""
    coordinator = entry.runtime_data.coordinator
    entities = build_property_entities(
        entry.runtime_data, manifests_for_devices(entry.runtime_data)
    )
    # Anker Solix (separate account): a Solarbank's discharge/charge limits as sliders.
    # These write the cloud SOC block (param_type 27) and reflect live `b5` telemetry.
    for sn, _ in solix_devices_with(coordinator, "battery"):
        entities.append(EufySolixSocLimitNumber(coordinator, sn, SOC_DISCHARGE))
        entities.append(EufySolixSocLimitNumber(coordinator, sn, SOC_CHARGE))

    async_add_entities(entities)


class EufySdkNumber(EufySdkPropertyEntity, NumberEntity):
    """A writable numeric property as a number."""

    _attr_native_step = 1
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        coordinator: EufySdkDataUpdateCoordinator,
        sn: str,
        spec: dict[str, Any],
    ) -> None:
        """Use the resolved device domain, falling back for older manifests."""
        super().__init__(coordinator, sn, spec)
        if spec.get("unit"):
            self._attr_native_unit_of_measurement = spec["unit"]
        kind = spec.get("kind")
        fallback = _RANGE_BY_KIND.get(kind, _DEFAULT_RANGE)
        bounds = tuple(spec.get(key) for key in ("min", "max"))
        low, high = tuple(
            value if _finite_number(value) else default
            for value, default in zip(bounds, fallback, strict=True)
        )
        step = spec.get("step")
        missing_step = not _finite_number(step) or step <= 0
        if missing_step:
            step = 1
        if low > high:
            low, high = fallback
            bounds = (None, None)
        if missing_step or any(not _finite_number(value) for value in bounds):
            _LOGGER.debug(
                "Numeric metadata missing or invalid for property %s; "
                "using existing fallback fields",
                spec["name"],
            )
        self._write_min, self._write_max = low, high
        current = self.prop_value
        if _finite_number(current):
            low, high = min(low, current), max(high, current)
        self._attr_native_step = step
        self._attr_native_min_value = low
        self._attr_native_max_value = high
        # A percentage (brightness, volume) is a slider; open-ended values a box.
        self._attr_mode = NumberMode.SLIDER if kind in _SLIDER_KINDS else NumberMode.BOX

    @property
    def native_value(self) -> float | None:
        """The property's current numeric value."""
        v = self.prop_value
        return float(v) if isinstance(v, (int, float)) else None

    async def write(self, value: Any) -> None:
        """Note what a write-only control reported before this write."""
        if self.write_only:
            self._write_only_baseline = (self.device.get("state") or {}).get(self._prop)
        await super().write(value)

    @callback
    def _handle_coordinator_update(self) -> None:
        """
        Let a write-only control show a report that differs from before the write.

        The device never confirms such a write, so the written value is held. A later
        report that matches it, or changes from what was reported before the write
        (for example a change made in the Eufy app), replaces the held value.
        """
        if self.write_only and self._assumed_value is not None and not self._removed:
            reported = (self.device.get("state") or {}).get(self._prop)
            if _finite_number(reported) and (
                reported == self._assumed_value
                or reported != getattr(self, "_write_only_baseline", None)
            ):
                self._assumed_value = None
                self._optimistic_owner = None
        super()._handle_coordinator_update()

    async def async_set_native_value(self, value: float) -> None:
        """Write the value (as an int when it's whole, to match the wire)."""
        current = (self.device.get("state") or {}).get(self._prop)
        rewrite_interval = (
            self._prop == "recordInterval"
            and _finite_number(current)
            and value == current
        )
        if not _finite_number(value) or (
            not rewrite_interval and not self._write_min <= value <= self._write_max
        ):
            message = "Number value is outside the permitted range"
            raise HomeAssistantError(message)
        steps = (value - self._write_min) / self.native_step
        if not rewrite_interval and (
            not math.isfinite(steps)
            or not math.isclose(steps, round(steps), rel_tol=0, abs_tol=1e-8)
        ):
            message = "Number value does not match the permitted step"
            raise HomeAssistantError(message)
        await self.write(int(value) if value == int(value) else value)


class _SocLimit(NamedTuple):
    """
    A Solix SOC-limit slider descriptor.

    `key` is the telemetry (b5) value key; `param_key` the field in the HTTP
    get_solix_soc_params read; `write_kw` the api.py write keyword. Discharge = minimum
    SOC (floor); charge = maximum SOC (ceiling).
    """

    key: str
    param_key: str
    name: str
    icon: str
    low: int
    high: int
    write_kw: str


# `dischargeLimit` / `chargeLimit` are the b5-blob telemetry keys the SDK decodes and
# the bridge broadcasts (also echoed right after a write). Bounds keep them from
# crossing; the device still validates. Min SOC realistically sits low, max SOC high.
SOC_DISCHARGE = _SocLimit(
    "dischargeLimit",
    "dischargeLowerLimit",
    "Discharge Limit",
    "mdi:battery-arrow-down",
    0,
    20,
    "discharge",
)
SOC_CHARGE = _SocLimit(
    "chargeLimit",
    "chargeUpperLimit",
    "Charge Limit",
    "mdi:battery-arrow-up",
    80,
    100,
    "charge",
)


class EufySolixSocLimitNumber(EufySolixEntity, NumberEntity):
    """
    A Solarbank battery discharge/charge limit as a slider — reflects the DEVICE state.

    Setting it issues an `algo_ecdh` cloud write (`set_site_device_param`, param_type
    27) through the bridge, which is read-modify-write so the sibling limit and backup
    reserve are preserved. The shown value seeds from the bridge's `solix.devices`
    snapshot and updates on `solixReading` events carrying `dischargeLimit` /
    `chargeLimit` (decoded from the `b5` telemetry blob) — so a change made in the Anker
    app is reflected within ~seconds, and this is NOT assumed-state. A write we issue
    sets the value optimistically; the bridge echoes the merged result immediately and
    the next telemetry frame confirms. Device `solix:<sn>`, like the light/sensors.
    """

    _attr_native_step = 1
    _attr_mode = NumberMode.SLIDER
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        coordinator: EufySdkDataUpdateCoordinator,
        sn: str,
        limit: _SocLimit,
    ) -> None:
        """Bind to a Solix Solarbank limit; seed from its telemetry snapshot."""
        super().__init__(coordinator, sn, f"{limit.write_kw}_limit")
        self._limit = limit
        self._value = self._percent(self.solix_record.get("values") or {})
        self._attr_name = limit.name
        self._attr_icon = limit.icon
        self._attr_native_min_value = limit.low
        self._attr_native_max_value = limit.high

    def _percent(self, values: dict[str, Any]) -> float | None:
        """Return this limit's percent from `values` (None if absent or not numeric)."""
        v = values.get(self._limit.key)
        return float(v) if isinstance(v, (int, float)) else None

    @property
    def native_value(self) -> float | None:
        """The limit's current value (None until a reading or the HTTP read arrives)."""
        return self._value

    def _solix_update(self, values: dict[str, Any], *, snapshot: bool) -> bool:  # noqa: ARG002 - same rule for both sources
        """Adopt this limit's percent when a reading carries a new one."""
        v = self._percent(values)
        if v is None or v == self._value:
            return False
        self._value = v
        return True

    async def async_added_to_hass(self) -> None:
        """Track live readings/snapshot, then seed from the authoritative HTTP read."""
        await super().async_added_to_hass()
        # b5 telemetry only carries the limits on a settings frame (pushed on change,
        # not periodically), so seed from the cloud read + keep an HTTP backstop at the
        # user-configured cadence (CONF_SOC_REFRESH, default 60 s) — the slider shows
        # the real value on load and stays right when the push is quiet. Live b5 events
        # still update it immediately.
        await self._fetch_limit()
        secs = self._coordinator.config_entry.options.get(
            CONF_SOC_REFRESH, DEFAULT_SOC_REFRESH_SEC
        )
        self.async_on_remove(
            async_track_time_interval(
                self.hass, self._timed_refresh, timedelta(seconds=secs)
            )
        )

    @callback
    def _timed_refresh(self, _now: Any) -> None:
        """Interval tick — re-read the SOC limits off the event loop."""
        self.hass.async_create_task(self._fetch_limit())

    async def _fetch_limit(self) -> None:
        """Read the authoritative SOC limits over HTTP and adopt this slider's value."""
        try:
            params = await self.client.get_solix_soc_params(self._sn)
        except Exception:  # noqa: BLE001 - a read hiccup must not break the entity
            return
        v = params.get(self._limit.param_key)
        if isinstance(v, (int, float)) and float(v) != self._value:
            self._value = float(v)
            self.async_write_ha_state()

    async def async_set_native_value(self, value: float) -> None:
        """Write the limit (whole-percent; optimistic — the bridge echo confirms)."""
        await self.client.set_solix_soc_limits(
            self._sn, **{self._limit.write_kw: int(value)}
        )
        self._value = float(int(value))
        self.async_write_ha_state()

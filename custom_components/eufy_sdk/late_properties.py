"""Discover late property specs on the current config entry."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from homeassistant.core import callback
from homeassistant.helpers.entity_platform import async_get_platforms

from .const import DOMAIN, LOGGER
from .light_schedule import t9000_attached
from .property_entities import async_reconcile_property_entities

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .data import EufySdkConfigEntry

# Delays between rounds, measured from setup or the most recent reconnect.
_ROUND_DELAYS = (60, 120, 420)
_ROUND_TIMEOUT = 30


class LatePropertyDiscovery:
    """Run a bounded, append-only discovery pass for devices seen at setup."""

    def __init__(self, hass: HomeAssistant, entry: EufySdkConfigEntry) -> None:
        """Capture the runtime and initial inventory before scheduling any work."""
        self.hass = hass
        self.entry = entry
        self.runtime = entry.runtime_data
        self.serials = tuple(
            sn
            for sn, device in self.runtime.coordinator.data.items()
            if not device.get("error")
        )
        self._timer: asyncio.TimerHandle | None = None
        self._task: asyncio.Task | None = None
        self._generation = 0
        self._stopped = False

    @callback
    def restart(self) -> None:
        """Restart the schedule and invalidate any reply from the prior transport."""
        if self._stopped or not self.serials:
            return
        self._generation += 1
        if self._timer is not None:
            self._timer.cancel()
        self._schedule(self._generation, 0)

    def _schedule(self, generation: int, step: int) -> None:
        self._timer = self.hass.loop.call_later(
            _ROUND_DELAYS[step], self._tick, generation, step
        )

    @callback
    def _tick(self, generation: int, step: int) -> None:
        if generation != self._generation:
            return
        self._timer = None
        if step + 1 < len(_ROUND_DELAYS):
            self._schedule(generation, step + 1)
        if self._task is None or self._task.done():
            self._task = self.hass.async_create_background_task(
                self._async_discover(generation), "Discover late Eufy properties"
            )

    @callback
    def cancel(self) -> None:
        """Invalidate current work and cancel the timer before platforms unload."""
        if self._stopped:
            return
        self._stopped = True
        self._generation += 1
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        if self._task is not None and not self._task.done():
            self._task.cancel()

    async def async_stop(self) -> None:
        """Drain any in-flight registration or read before unloading platforms."""
        self.cancel()
        if self._task is not None:
            await asyncio.gather(self._task, return_exceptions=True)

    def _ready(self, sn: str) -> bool:
        """Require a healthy row and a known parent, as entity routing needs both."""
        device = (self.runtime.coordinator.data or {}).get(sn)
        return (
            device is not None
            and not device.get("error")
            and t9000_attached(self.runtime.coordinator, sn) is not None
        )

    async def _async_discover(self, generation: int) -> None:
        try:
            async with asyncio.timeout(_ROUND_TIMEOUT) as deadline:
                added = await self._async_read_new_specs(generation)
        except Exception:  # noqa: BLE001 - transport and malformed replies are transient
            LOGGER.debug("Late property discovery skipped [properties_unavailable]")
            return
        added = {sn: specs for sn, specs in added.items() if self._ready(sn)}
        if generation == self._generation and not deadline.expired() and added:
            await self._async_add(added)

    async def _async_read_new_specs(self, generation: int) -> dict[str, list[dict]]:
        """Stage additive changes, leaving a device that fails for the next round."""
        added: dict[str, list[dict]] = {}
        for sn in self.serials:
            if not self._ready(sn):
                continue
            try:
                specs = await self.runtime.client.get_properties(sn)
            except Exception:  # noqa: BLE001 - one device must not hold back the rest
                specs = None
            if generation != self._generation:
                return {}
            known = {spec["name"] for spec in self.runtime.properties.get(sn, [])}
            if (
                not isinstance(specs, list)
                or not specs
                or any(
                    not isinstance(spec, dict)
                    or not isinstance(spec.get("name"), str)
                    or not spec["name"]
                    or not isinstance(spec.get("kind"), (str, type(None)))
                    or not isinstance(spec.get("enumValues"), (dict, type(None)))
                    for spec in specs
                )
                or len({spec["name"] for spec in specs}) != len(specs)
            ):
                LOGGER.debug("Late property read skipped [properties_unavailable]")
                continue
            if fresh := [spec for spec in specs if spec["name"] not in known]:
                added[sn] = fresh
        return added

    async def _async_add(self, added: dict[str, list[dict]]) -> None:
        """Use the loaded platforms and reconcile restored rows before adding."""
        for sn, specs in added.items():
            self.runtime.properties[sn] = [*self.runtime.properties.get(sn, []), *specs]

        affected = {
            f"{sn}_{spec['name']}" for sn, specs in added.items() for spec in specs
        }
        batches = []
        for platform in async_get_platforms(self.hass, DOMAIN):
            if platform.config_entry is not self.entry:
                continue
            build = getattr(platform.platform, "build_property_entities", None)
            if build is None:
                continue
            seen = {entity.unique_id for entity in platform.entities.values()}
            entities = []
            for entity in build(self.runtime, added):
                if entity.unique_id not in seen:
                    entities.append(entity)
                    seen.add(entity.unique_id)
                    affected.add(entity.unique_id)
            if entities:
                batches.append((platform, entities))

        # The first pass can release a restored row that setup retired while its
        # manifest was incomplete. The second can annotate newly registered rows.
        async_reconcile_property_entities(self.hass, self.entry, unique_ids=affected)
        for platform, entities in batches:
            await platform.async_add_entities(entities)
        async_reconcile_property_entities(self.hass, self.entry, unique_ids=affected)

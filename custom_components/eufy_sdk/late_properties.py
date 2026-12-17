"""Discover late property specs on the current config entry."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import async_get_platforms

from .const import DOMAIN, LOGGER, PROPERTY_PRESENTATION_MARKER
from .light_schedule import t9000_attached
from .property_entities import async_reconcile_property_entities

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity import Entity
    from homeassistant.helpers.entity_platform import EntityPlatform

    from .data import EufySdkConfigEntry

# Delays between rounds, measured from setup or the bridge last becoming available.
_ROUND_DELAYS = (60, 120, 420)
_READ_TIMEOUT = 10


def _valid_manifest(specs: object) -> bool:
    """Accept only a complete, well-formed property list with unique names."""
    return (
        isinstance(specs, list)
        and bool(specs)
        and all(
            isinstance(spec, dict)
            and isinstance(spec.get("name"), str)
            and spec["name"]
            and isinstance(spec.get("kind"), (str, type(None)))
            and isinstance(spec.get("enumValues"), (dict, type(None)))
            for spec in specs
        )
        and len({spec["name"] for spec in specs}) == len(specs)
    )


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
        """Read every ready device, then add what setup could not build."""
        replies: dict[str, list[dict]] = {}
        for sn in self.serials:
            if not self._ready(sn):
                continue
            try:
                async with asyncio.timeout(_READ_TIMEOUT):
                    specs = await self.runtime.client.get_properties(sn)
            except Exception:  # noqa: BLE001 - one device must not hold back the rest
                specs = None
            if generation != self._generation:
                return
            if _valid_manifest(specs):
                replies[sn] = specs
            else:
                LOGGER.debug("Late property read skipped [properties_unavailable]")
        await self._async_add(generation, replies)

    def _build(
        self, specs: dict[str, list[dict]]
    ) -> list[tuple[EntityPlatform, list[Entity]]]:
        """Run the loaded platforms' own builders for these specs."""
        return [
            (platform, build(self.runtime, specs))
            for platform in async_get_platforms(self.hass, DOMAIN)
            if platform.config_entry is self.entry
            and (build := getattr(platform.platform, "build_property_entities", None))
        ]

    def _settled(self) -> set[tuple[str, str]]:
        """
        Identify entities that are loaded, or disabled and so never will be.

        A row this integration retired does not count: a setting that still builds an
        entity means the row is wanted again, and the reconcile step releases it.
        """
        settled = {
            (row.domain, row.unique_id)
            for row in er.async_entries_for_config_entry(
                er.async_get(self.hass), self.entry.entry_id
            )
            if row.disabled_by is not None
            and not row.options.get(DOMAIN, {})
            .get(PROPERTY_PRESENTATION_MARKER, {})
            .get("owned_disabled")
        }
        for platform in async_get_platforms(self.hass, DOMAIN):
            if platform.config_entry is self.entry:
                settled.update(
                    (platform.domain, entity.unique_id)
                    for entity in platform.entities.values()
                )
        return settled

    def _late_spec(
        self, sn: str, known: dict | None, spec: dict, settled: set[tuple[str, str]]
    ) -> dict | None:
        """
        Return the spec to add entities from, or nothing if this setting is done.

        The bridge can list a setting as raw before its value arrives, and setup
        builds nothing for it. Home Assistant also logs a failed add without raising,
        so a known setting counts as done only once its entities exist. Entities are
        only ever added from the latest spec. If it changed while some of the setting's
        entities exist, they stay as they are until the next reload.
        """
        if known is None:
            return spec
        expected = {
            (platform.domain, item.unique_id)
            for platform, built in self._build({sn: [known]})
            for item in built
        }
        if expected:
            if expected <= settled or (expected & settled and spec != known):
                return None
            return spec
        return spec if spec != known else None

    def _stage(
        self, sn: str, reply: list[dict], settled: set[tuple[str, str]]
    ) -> tuple[set[str], list[tuple[EntityPlatform, list[Entity]]]]:
        """Build one device's late specs, keeping its manifest only if that works."""
        previous = self.runtime.properties.get(sn, [])
        known = {spec["name"]: spec for spec in previous}
        fresh = {
            spec["name"]: late
            for spec in reply
            if (late := self._late_spec(sn, known.get(spec["name"]), spec, settled))
        }
        if not fresh:
            return set(), []
        self.runtime.properties[sn] = list({**known, **fresh}.values())
        try:
            batches = self._build({sn: list(fresh.values())})
        except Exception:
            self.runtime.properties[sn] = previous
            raise
        return {f"{sn}_{name}" for name in fresh}, batches

    async def _async_add(self, generation: int, replies: dict[str, list[dict]]) -> None:
        """Register late entities, reconciling restored rows around it."""
        affected: set[str] = set()
        additions = []
        settled = self._settled()
        for sn, reply in replies.items():
            if not self._ready(sn):
                continue
            try:
                names, batches = self._stage(sn, reply, settled)
            except Exception:  # noqa: BLE001 - leave this device for the next round
                LOGGER.debug("Late property entities skipped [build_failed]")
                continue
            affected |= names
            for platform, built in batches:
                seen = {entity.unique_id for entity in platform.entities.values()}
                entities = [item for item in built if item.unique_id not in seen]
                affected.update(item.unique_id for item in entities)
                if entities:
                    additions.append((platform, entities))
        if not affected:
            return

        # The first pass can release a restored row that setup retired while its
        # manifest was incomplete. The second can annotate newly registered rows.
        async_reconcile_property_entities(self.hass, self.entry, unique_ids=affected)
        for platform, entities in additions:
            if generation != self._generation:
                break
            try:
                await platform.async_add_entities(entities)
            except Exception:  # noqa: BLE001 - keep the other batches going
                LOGGER.debug("Late property entities skipped [add_failed]")
        async_reconcile_property_entities(self.hass, self.entry, unique_ids=affected)

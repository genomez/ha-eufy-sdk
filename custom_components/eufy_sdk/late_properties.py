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

    def _stage(
        self, sn: str, reply: list[dict]
    ) -> tuple[set[str], list[tuple[EntityPlatform, list[Entity]]]]:
        """Build one device's late specs, keeping its manifest only if that works."""
        previous = self.runtime.properties.get(sn, [])
        known = {spec["name"]: spec for spec in previous}
        # The bridge can list a setting as raw before its value arrives. Setup builds
        # nothing for it, so a changed spec counts as new until something is built.
        fresh = {
            spec["name"]: spec
            for spec in reply
            if spec["name"] not in known
            or (
                spec != known[spec["name"]]
                and not any(
                    built for _, built in self._build({sn: [known[spec["name"]]]})
                )
            )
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
        previous = dict(self.runtime.properties)
        for sn, reply in replies.items():
            if not self._ready(sn):
                continue
            try:
                names, batches = self._stage(sn, reply)
            except Exception:  # noqa: BLE001 - leave this device for the next round
                LOGGER.debug("Late property entities skipped [build_failed]")
                continue
            affected |= names
            for platform, built in batches:
                seen = {entity.unique_id for entity in platform.entities.values()}
                entities = [item for item in built if item.unique_id not in seen]
                affected.update(item.unique_id for item in entities)
                if entities:
                    additions.append((sn, platform, entities))
        if not affected:
            return

        # The first pass can release a restored row that setup retired while its
        # manifest was incomplete. The second can annotate newly registered rows.
        async_reconcile_property_entities(self.hass, self.entry, unique_ids=affected)
        for sn, platform, entities in additions:
            added = False
            if generation == self._generation:
                try:
                    await platform.async_add_entities(entities)
                    added = True
                except Exception:  # noqa: BLE001 - keep the other batches going
                    LOGGER.debug("Late property entities skipped [add_failed]")
            if not added:
                # Forget this device's late specs so that the next round retries them.
                self.runtime.properties[sn] = previous.get(sn, [])
        async_reconcile_property_entities(self.hass, self.entry, unique_ids=affected)

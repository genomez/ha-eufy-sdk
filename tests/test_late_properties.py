"""Exercise delayed property discovery through integration and platform setup."""

# ruff: noqa: ANN001, ANN002, ANN003, ANN201, ANN202, ANN204
# ruff: noqa: D101, D102, D107, INP001, PT009

import asyncio
import unittest
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import DATA_ENTITY_PLATFORM, PlatformData
from homeassistant.util.unit_system import METRIC_SYSTEM

from custom_components import eufy_sdk as integration
from custom_components.eufy_sdk import binary_sensor, number, select, sensor, switch
from custom_components.eufy_sdk.const import (
    CONF_HOST,
    CONF_PORT,
    DOMAIN,
    PROPERTY_PRESENTATION_MARKER,
)
from tests.test_property_entities import Entry, Registry

MODULES = {
    "binary_sensor": binary_sensor,
    "number": number,
    "select": select,
    "sensor": sensor,
    "switch": switch,
}
BASE = {"name": "firmwareVersion", "type": "string"}
# The bridge lists these as raw, without options, until their value arrives.
COLD = {
    "cam": [
        BASE,
        *(
            {"name": name, "type": "string", "raw": True}
            for name in ("recordingQuality", "motionLightEnabled", "lightSchedule")
        ),
    ],
    "hub": [BASE],
    "privacy_cam": [BASE],
}
BOOL = {"type": "bool", "writable": True}
ENUM = {"type": "enum", "writable": True, "enumValues": {"0": "Standard"}}
LATE = {
    "cam": [
        {"name": "recordingQuality", **ENUM},
        {"name": "viewMode", **ENUM},
        {
            "name": "motionLightDuration",
            "type": "number",
            "kind": "seconds",
            "writable": True,
        },
        {
            "name": "motionLightMode",
            "type": "number",
            "kind": "integer",
            "writable": True,
        },
        {
            "name": "motionLightBrightness",
            "type": "number",
            "kind": "percent",
            "writable": True,
        },
        {"name": "motionLightEnabled", **BOOL},
        {
            "name": "aiDetectType",
            "type": "number",
            "kind": "bitfield",
            "writable": True,
        },
        {"name": "lightSchedule", "type": "string"},
    ],
    "hub": [{"name": "solarPanelConnected", "type": "bool"}],
    "privacy_cam": [{"name": "privacy", **BOOL}],
}
USER_DISABLED = Entry(
    "switch.custom",
    "switch",
    "cam_motionLightEnabled",
    disabled_by=er.RegistryEntryDisabler.USER,
    hidden_by=er.RegistryEntryHider.USER,
)


class Loaded:
    """Show one platform the entities registered for its domain."""

    def __init__(self, entities, domain):
        self.entities, self.domain = entities, domain

    def values(self):
        return [item for key, item in self.entities.items() if key[0] == self.domain]


class LatePropertyTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.hass = Mock(
            data={}, http=None, config=SimpleNamespace(units=METRIC_SYSTEM)
        )
        self.timers = []
        self.tasks = []
        self.hass.loop.call_later.side_effect = self.schedule
        self.hass.async_create_background_task.side_effect = self.spawn
        self.reads = dict(COLD)
        self.cleanups = []
        self.entry = Mock(
            domain=DOMAIN,
            entry_id="synthetic-entry",
            options={},
            data={CONF_HOST: "synthetic", CONF_PORT: 3000},
            async_on_unload=self.cleanups.append,
        )
        self.client = Mock(
            get_properties=AsyncMock(side_effect=lambda sn: self.reads[sn]),
            set_poll_ms=AsyncMock(),
            close=AsyncMock(),
            recordings_capability=None,
        )
        self.coordinator = Mock(
            solix_devices={},
            data={
                "cam": {
                    "model": "T8425",
                    "codec": "camera",
                    "stationSn": "hub",
                    "state": {},
                },
                "hub": {"model": "T9000", "codec": "station", "state": {}},
                "privacy_cam": {
                    "model": "T8416",
                    "codec": "camera",
                    "stationSn": "hub",
                    "state": {},
                },
            },
        )
        self.coordinator.async_config_entry_first_refresh = AsyncMock()
        self.coordinator.async_abort_setup_refresh = AsyncMock()
        self.registry = Registry([USER_DISABLED])
        self.entities = {}
        self.reconnect = None
        self.hass.config_entries.async_forward_entry_setups = AsyncMock(
            side_effect=self.forward
        )
        self.hass.config_entries.async_unload_platforms = AsyncMock(return_value=True)
        stack = self.enterContext(ExitStack())
        for name, replacement in (
            ("EufySdkDataUpdateCoordinator", Mock(return_value=self.coordinator)),
            ("EufySdkApiClient", Mock(side_effect=self.connect)),
            ("async_get_clientsession", Mock()),
            ("async_get_loaded_integration", Mock()),
            ("sync_firmware_registry", Mock()),
        ):
            stack.enter_context(patch.object(integration, name, replacement))
        stack.enter_context(patch.object(er, "async_get", return_value=self.registry))
        stack.enter_context(
            patch.object(
                er,
                "async_entries_for_config_entry",
                side_effect=lambda registry, _entry_id: list(
                    registry.entities.values()
                ),
            )
        )

    async def asyncTearDown(self):
        for cleanup in reversed(self.cleanups):
            cleanup()
        if self.tasks:
            await asyncio.gather(*self.tasks, return_exceptions=True)

    def connect(self, **kwargs):
        self.reconnect = lambda: kwargs["on_event"]({"event": "hello"})
        return self.client

    def schedule(self, delay, invoke, *args):
        timer = Mock(delay=delay, invoke=lambda: invoke(*args))
        self.timers.append(timer)
        return timer

    def spawn(self, coro, name):
        task = asyncio.create_task(coro, name=name)
        self.tasks.append(task)
        return task

    def register(self, domain, entities):
        for entity in entities:
            entity.hass = self.hass
            entity.platform_data = PlatformData(
                self.hass, domain=domain, platform_name=DOMAIN
            )
            key = (domain, entity.unique_id)
            self.assertNotIn(key, self.entities)
            self.entities[key] = entity
            if not any(
                (row.domain, row.unique_id) == key
                for row in self.registry.entities.values()
            ):
                entity_id = f"{domain}.{entity.unique_id}"
                self.registry.entities[entity_id] = Entry(
                    entity_id,
                    domain,
                    entity.unique_id,
                    disabled_by=(
                        None
                        if entity.entity_registry_enabled_default
                        else er.RegistryEntryDisabler.INTEGRATION
                    ),
                    hidden_by=(
                        None
                        if entity.entity_registry_visible_default
                        else er.RegistryEntryHider.INTEGRATION
                    ),
                    options=entity.get_initial_entity_options() or {},
                )

    async def forward(self, entry, _platforms):
        platforms = []
        for domain, module in MODULES.items():

            def add(entities, domain=domain):
                self.register(domain, entities)

            await module.async_setup_entry(self.hass, entry, add)
            platforms.append(
                SimpleNamespace(
                    config_entry=entry,
                    platform=module,
                    domain=domain,
                    async_add_entities=AsyncMock(side_effect=add),
                    entities=Loaded(self.entities, domain),
                )
            )
        self.hass.data[DATA_ENTITY_PLATFORM] = {DOMAIN: platforms}

    async def setup(self):
        self.assertTrue(await integration.async_setup_entry(self.hass, self.entry))

    def complete_manifests(self):
        self.reads = {sn: [BASE, *specs] for sn, specs in LATE.items()}

    def tick(self, delay):
        self.assertTrue(self.timers, "setup did not schedule property discovery")
        timer = self.timers[-1]
        self.assertEqual(timer.delay, delay)
        self.assertFalse(timer.cancel.called)
        timer.invoke()
        return self.tasks[-1]

    async def test_late_entities_match_setup_and_are_added_once(self):
        await self.setup()
        original = self.entities.copy()
        self.complete_manifests()
        await self.tick(60)
        late_entities = self.entities.copy()
        late_registry = self.registry.entities.copy()
        for domain, uid in (
            ("select", "cam_recordingQuality"),
            ("select", "cam_viewMode"),
            ("select", "cam_motionLightTimer"),
            ("select", "cam_motionLightActivation"),
            ("number", "cam_motionLightBrightness"),
            ("switch", "cam_motionLightEnabled"),
            ("switch", "privacy_cam_privacy"),
            ("switch", "cam_aiDetectType_2"),
            ("sensor", "cam_lightSchedule"),
            ("binary_sensor", "hub_solarPanelConnected"),
        ):
            self.assertIn((domain, uid), late_entities)
        await self.tick(120)
        await self.tick(420)
        self.assertEqual(self.entities, late_entities)
        self.assertTrue(
            all(self.entities[key] is entity for key, entity in original.items())
        )
        self.assertIs(self.registry.async_get(USER_DISABLED.entity_id), USER_DISABLED)

        for cleanup in reversed(self.cleanups):
            cleanup()
        self.cleanups.clear()
        self.entities.clear()
        self.registry.entities = {USER_DISABLED.entity_id: USER_DISABLED}
        await self.setup()
        self.assertEqual(self.entities.keys(), late_entities.keys())
        self.assertEqual(self.registry.entities, late_registry)
        for key, entity in self.entities.items():
            self.assertIs(type(entity), type(late_entities[key]))
            self.assertEqual(entity.name, late_entities[key].name)
            self.assertEqual(entity.translation_key, late_entities[key].translation_key)

    async def test_bad_reply_holds_back_only_its_device_until_the_next_round(self):
        hub = ("binary_sensor", "hub_solarPanelConnected")
        for bad in (
            [],
            [BASE, {"name": "malformed", **ENUM, "enumValues": ["wrong shape"]}],
            RuntimeError("test read failed"),
            "slow",
        ):
            with self.subTest(reply=bad):
                await self.setup()
                self.complete_manifests()

                async def read(sn, reply=bad):
                    if sn != "hub":
                        return self.reads[sn]
                    if reply == "slow":
                        await asyncio.Event().wait()
                    if isinstance(reply, Exception):
                        raise reply
                    return reply

                self.client.get_properties.side_effect = read
                with patch(
                    "custom_components.eufy_sdk.late_properties._READ_TIMEOUT", 0.01
                ):
                    await self.tick(60)
                self.assertNotIn(hub, self.entities)
                self.assertEqual(self.entry.runtime_data.properties["hub"], [BASE])
                self.assertIn(("switch", "cam_motionLightEnabled"), self.entities)
                self.assertIn(("switch", "privacy_cam_privacy"), self.entities)
                self.client.get_properties.side_effect = self.reads.__getitem__
                await self.tick(120)
                self.assertIn(hub, self.entities)
                self.assertIn(("switch", "cam_motionLightEnabled"), self.entities)
                await integration.async_unload_entry(self.hass, self.entry)
                self.entities.clear()
                self.reads = dict(COLD)
                self.client.get_properties.side_effect = lambda sn: self.reads[sn]

    async def test_device_waits_for_its_own_and_its_parents_healthy_row(self):
        await self.setup()
        original = self.entities.copy()
        self.complete_manifests()
        rows = self.coordinator.data
        rows["hub"]["error"] = "unavailable"
        await self.tick(60)
        self.assertEqual(self.entities, original)
        del rows["hub"]["error"]
        missing = rows.pop("cam")
        await self.tick(120)
        self.assertIn(("switch", "privacy_cam_privacy"), self.entities)
        self.assertFalse([uid for _, uid in self.entities if "cam_motion" in uid])
        rows["cam"] = missing
        await self.tick(420)
        self.assertIn(("switch", "cam_motionLightEnabled"), self.entities)

    async def test_late_property_is_added_when_a_known_one_is_missing(self):
        await self.setup()
        self.reads["hub"] = list(LATE["hub"])
        await self.tick(60)
        self.assertIn(("binary_sensor", "hub_solarPanelConnected"), self.entities)
        self.assertEqual(
            self.entry.runtime_data.properties["hub"], [BASE, *LATE["hub"]]
        )

    async def test_failed_build_is_retried_next_round(self):
        await self.setup()
        self.complete_manifests()
        with patch.object(
            switch, "build_property_entities", side_effect=RuntimeError("test")
        ):
            await self.tick(60)
        self.assertEqual(self.entry.runtime_data.properties, COLD)
        await self.tick(120)
        self.assertIn(("switch", "cam_motionLightEnabled"), self.entities)
        self.assertIn(("number", "cam_motionLightBrightness"), self.entities)

    def platform(self, domain):
        platforms = self.hass.data[DATA_ENTITY_PLATFORM][DOMAIN]
        return next(item for item in platforms if item.domain == domain)

    async def test_failed_add_keeps_other_batches_and_is_retried(self):
        await self.setup()
        self.complete_manifests()
        number_platform = self.platform("number")
        register = number_platform.async_add_entities.side_effect
        number_platform.async_add_entities.side_effect = RuntimeError("test")
        await self.tick(60)
        self.assertIn(("select", "cam_recordingQuality"), self.entities)
        self.assertNotIn(("number", "cam_motionLightBrightness"), self.entities)
        added = self.entities.copy()
        number_platform.async_add_entities.side_effect = register
        await self.tick(120)
        self.assertIn(("number", "cam_motionLightBrightness"), self.entities)
        self.assertTrue(all(self.entities[key] is item for key, item in added.items()))

    async def test_silently_failed_add_is_retried_without_disabling_others(self):
        for failure in (RuntimeError("test"), None):
            with self.subTest(failure=failure):
                await self.setup()
                self.complete_manifests()
                self.reads["privacy_cam"].append(LATE["cam"][4])
                number_platform = self.platform("number")
                register = number_platform.async_add_entities.side_effect
                # Home Assistant logs most add errors and returns normally.
                number_platform.async_add_entities.side_effect = failure or (
                    lambda _entities: None
                )
                await self.tick(60)
                privacy = self.registry.async_get("switch.privacy_cam_privacy")
                self.assertIsNone(privacy.disabled_by)
                number_platform.async_add_entities.side_effect = register
                await self.tick(120)
                self.assertIn(
                    ("number", "privacy_cam_motionLightBrightness"), self.entities
                )
                await integration.async_unload_entry(self.hass, self.entry)
                self.entities.clear()
                self.registry.entities = {USER_DISABLED.entity_id: USER_DISABLED}
                self.reads = dict(COLD)

    async def test_known_setting_is_added_once_its_parent_recovers(self):
        retired = Entry(
            "switch.retired",
            "switch",
            "privacy_cam_privacy",
            disabled_by=er.RegistryEntryDisabler.INTEGRATION,
            options={DOMAIN: {PROPERTY_PRESENTATION_MARKER: {"owned_disabled": True}}},
        )
        self.registry.entities[retired.entity_id] = retired
        self.complete_manifests()
        self.coordinator.data["hub"]["error"] = "unavailable"
        await self.setup()
        self.assertNotIn(("switch", "privacy_cam_privacy"), self.entities)
        number_key = ("number", "cam_motionLightDuration")
        duration = self.entities[number_key]
        del self.coordinator.data["hub"]["error"]
        latest = self.reads["cam"]
        self.reads["cam"] = [
            {"name": "motionLightDuration", "type": "string"}
            if spec["name"] == "motionLightDuration"
            else spec
            for spec in latest
        ]
        await self.tick(60)
        self.assertNotIn(("select", "cam_motionLightTimer"), self.entities)
        self.assertIs(self.entities[number_key], duration)
        self.assertNotIn(("sensor", "cam_motionLightDuration"), self.entities)
        self.reads["cam"] = latest
        await self.tick(120)
        self.assertIsNone(self.registry.async_get(retired.entity_id).disabled_by)
        self.assertIn(("switch", "privacy_cam_privacy"), self.entities)
        self.assertIn(("select", "cam_motionLightTimer"), self.entities)
        self.assertIs(self.entities[number_key], duration)
        self.assertNotIn(("sensor", "cam_motionLightDuration"), self.entities)
        self.assertIs(self.registry.async_get(USER_DISABLED.entity_id), USER_DISABLED)

    async def test_retired_setting_follows_the_latest_spec_after_recovery(self):
        retired = Entry(
            "switch.retired",
            "switch",
            "privacy_cam_privacy",
            disabled_by=er.RegistryEntryDisabler.INTEGRATION,
            options={DOMAIN: {PROPERTY_PRESENTATION_MARKER: {"owned_disabled": True}}},
        )
        self.registry.entities[retired.entity_id] = retired
        self.complete_manifests()
        self.coordinator.data["hub"]["error"] = "unavailable"
        await self.setup()
        del self.coordinator.data["hub"]["error"]
        self.reads["privacy_cam"] = [BASE, {"name": "privacy", "type": "bool"}]
        for delay in (60, 120, 420):
            await self.tick(delay)
        self.assertNotIn(("switch", "privacy_cam_privacy"), self.entities)
        self.assertIsNotNone(self.registry.async_get(retired.entity_id).disabled_by)

    async def test_reconnect_while_adding_leaves_the_rest_for_the_new_schedule(self):
        await self.setup()
        self.complete_manifests()

        def add_then_reconnect(entities):
            self.register("number", entities)
            self.reconnect()

        self.platform("number").async_add_entities.side_effect = add_then_reconnect
        await self.tick(60)
        self.assertIn(("number", "cam_motionLightBrightness"), self.entities)
        self.assertNotIn(("select", "cam_recordingQuality"), self.entities)
        await self.tick(60)
        self.assertIn(("select", "cam_recordingQuality"), self.entities)
        self.assertIn(("switch", "privacy_cam_privacy"), self.entities)

    async def test_changed_spec_never_rebuilds_an_existing_entity(self):
        self.complete_manifests()
        await self.setup()
        original = self.entities.copy()
        changed = {**LATE["cam"][0], "enumValues": {"0": "Standard", "1": "Fine"}}
        sensor_now = {"name": "motionLightEnabled", "type": "string"}
        self.reads["cam"] = [BASE, changed, sensor_now]
        await self.tick(60)
        self.assertEqual(self.entities, original)

    async def test_unload_cancels_and_drains_read_even_if_it_returns_after_cancel(self):
        await self.setup()
        original = self.entities.copy()
        self.complete_manifests()
        entered = asyncio.Event()

        async def read(sn):
            entered.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                return self.reads[sn]

        self.client.get_properties.side_effect = read
        task = self.tick(60)
        await entered.wait()
        old_timer = self.timers[-1]
        self.assertTrue(await integration.async_unload_entry(self.hass, self.entry))
        self.assertTrue(task.done())
        old_timer.cancel.assert_called_once()
        old_timer.invoke()
        self.reconnect()
        self.assertEqual(len(self.tasks), 1)
        self.assertIs(self.timers[-1], old_timer)
        self.assertEqual(self.entities, original)
        self.assertEqual(self.entry.runtime_data.properties, COLD)

    async def test_reconnect_discards_old_reply_and_serializes_rounds(self):
        await self.setup()
        original = self.entities.copy()
        self.complete_manifests()
        entered, finish = asyncio.Event(), asyncio.Event()

        async def read(sn):
            entered.set()
            await finish.wait()
            return self.reads[sn]

        self.client.get_properties.side_effect = read
        task = self.tick(60)
        await entered.wait()
        old_timer = self.timers[-1]
        self.reconnect()
        old_timer.cancel.assert_called_once()
        old_timer.invoke()
        self.assertIs(self.tick(60), task)
        self.assertEqual(len(self.tasks), 1)
        finish.set()
        await task
        self.assertEqual(self.entities, original)
        self.assertEqual(self.entry.runtime_data.properties, COLD)
        await self.tick(120)
        self.assertIn(("sensor", "cam_lightSchedule"), self.entities)

    async def test_restored_owned_disable_released_before_registration(self):
        restored = Entry("switch.restored", "switch", "privacy_cam_privacy")
        self.registry.entities[restored.entity_id] = restored
        await self.setup()
        row = self.registry.async_get(restored.entity_id)
        self.assertEqual(row.disabled_by, er.RegistryEntryDisabler.INTEGRATION)
        self.assertIn(PROPERTY_PRESENTATION_MARKER, row.options[DOMAIN])
        switch_platform = self.platform("switch")
        register = switch_platform.async_add_entities.side_effect

        def verify(entities):
            self.assertIsNone(self.registry.async_get(restored.entity_id).disabled_by)
            register(entities)

        switch_platform.async_add_entities.side_effect = verify
        self.complete_manifests()
        await self.tick(60)
        self.assertIn(("switch", "privacy_cam_privacy"), self.entities)

    async def test_platform_setup_failure_leaves_no_discovery_work(self):
        self.hass.config_entries.async_forward_entry_setups.side_effect = RuntimeError(
            "offline test failure"
        )
        with pytest.raises(RuntimeError, match="offline test failure"):
            await integration.async_setup_entry(self.hass, self.entry)
        self.reconnect()
        self.assertFalse(self.timers)
        self.assertFalse(self.tasks)

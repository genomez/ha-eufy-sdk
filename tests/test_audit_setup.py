"""Exercise real entry setup, default-disabled registration and admin release."""

# ruff: noqa: ANN201, D101, D102, INP001, PT009, PT027

import asyncio
import unittest
from contextlib import ExitStack
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, Mock, call, patch

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import (
    ConfigEntryNotReady,
    HomeAssistantError,
    Unauthorized,
)
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

import custom_components.eufy_sdk as integration
from custom_components.eufy_sdk import select, sensor, switch
from custom_components.eufy_sdk.api import (
    EufySdkApiClientAuthenticationError,
    EufySdkApiClientCommunicationError,
    EufySdkApiClientError,
    EufySdkApiClientReplyTimeoutError,
)
from custom_components.eufy_sdk.audit_visibility import APP_CONTROL_MARKER, MARKER
from custom_components.eufy_sdk.const import CONF_HOST, CONF_PORT
from custom_components.eufy_sdk.property_entities import _presentation_decisions
from custom_components.eufy_sdk.select import EufySdkSelect
from custom_components.eufy_sdk.sensor import _is_sensor
from tests.test_property_entities import Entry, Registry


class PropertySetupTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.hass = Mock(data={}, http=Mock(), loop=asyncio.get_running_loop())
        self.forward = self.hass.config_entries.async_forward_entry_setups = AsyncMock()
        self.cleanups = []
        self.remove_update_listener = Mock(return_value=None)
        self.entry = Mock(
            entry_id="synthetic-entry",
            domain="eufy_sdk",
            options={},
            async_on_unload=self.cleanups.append,
            add_update_listener=Mock(return_value=self.remove_update_listener),
        )
        self.entry.data = {CONF_HOST: "bridge", CONF_PORT: 3000}
        self.privacy = Entry(
            entity_id="switch.synthetic_privacy",
            domain="switch",
            unique_id="camera_privacy",
        )
        self.registry = Registry([self.privacy])
        self.device_registry = Mock()
        self.manifest = [{"name": "privacy", "type": "bool", "writable": True}]
        self.cancel_recovery_timer = Mock()
        self.cancel_alarm_timer = Mock()
        self.remove_recordings_listener = Mock()
        self.client = Mock(
            set_poll_ms=AsyncMock(),
            get_properties=AsyncMock(),
            close=AsyncMock(),
            guard_reconciliation=None,
            recordings_capability={},
            add_disconnect_listener=Mock(return_value=self.remove_recordings_listener),
        )
        stack = self.enterContext(ExitStack())
        stack.enter_context(
            patch.object(
                integration.EufySdkDataUpdateCoordinator,
                "async_config_entry_first_refresh",
                autospec=True,
                side_effect=self.first_refresh,
            )
        )
        self.read_snapshot = stack.enter_context(
            patch.object(
                integration.EufySdkDataUpdateCoordinator,
                "_read_snapshot",
                new_callable=AsyncMock,
            )
        )
        self.client_factory = stack.enter_context(
            patch.object(integration, "EufySdkApiClient", return_value=self.client)
        )
        stack.enter_context(patch.object(integration, "async_get_clientsession"))
        stack.enter_context(patch.object(integration, "async_get_loaded_integration"))
        stack.enter_context(
            patch.object(
                integration, "async_call_later", return_value=self.cancel_alarm_timer
            )
        )
        stack.enter_context(
            patch(
                "custom_components.eufy_sdk.coordinator.async_call_later",
                return_value=self.cancel_recovery_timer,
            )
        )
        stack.enter_context(patch.object(er, "async_get", return_value=self.registry))
        stack.enter_context(
            patch.object(dr, "async_get", return_value=self.device_registry)
        )
        stack.enter_context(
            patch.object(
                dr,
                "async_entries_for_config_entry",
                return_value=[
                    SimpleNamespace(
                        id="synthetic-device",
                        identifiers={("eufy_sdk", "camera")},
                        sw_version="1.0",
                    )
                ],
            )
        )
        stack.enter_context(
            patch.object(
                er,
                "async_entries_for_config_entry",
                side_effect=lambda registry, _entry_id: list(
                    registry.entities.values()
                ),
            )
        )
        self.registry_update = stack.enter_context(
            patch.object(
                self.registry,
                "async_update_entity",
                wraps=self.registry.async_update_entity,
            )
        )
        self.register_view = stack.enter_context(
            patch.object(integration, "async_register_view", new_callable=AsyncMock)
        )
        self.addAsyncCleanup(self.run_unload_callbacks)

    async def first_refresh(
        self, coordinator: integration.EufySdkDataUpdateCoordinator
    ) -> None:
        self.read_snapshot.side_effect = None
        self.read_snapshot.return_value = {
            "camera": {
                "model": "T8416",
                "codec": "camera",
                "stationSn": "station",
                "state": {},
                "firmwareVersion": "2.0",
            },
            "station": {"model": "T9000", "state": {}},
        }
        coordinator.data = await coordinator._async_update_data()  # noqa: SLF001
        on_event = self.client_factory.call_args.kwargs["on_event"]
        on_event({"event": "recordings.capability"})
        on_event({"event": "alarm", "stationSn": "station"})
        on_event(
            {
                "event": "deviceMetadata",
                "deviceSn": "camera",
                "firmwareVersion": "2.1",
            }
        )
        coordinator._schedule_fast_retry()  # noqa: SLF001 - arm the real recovery timer

    async def run_unload_callbacks(self) -> None:
        # HA runs these after failed setup as well as after a normal unload.
        while self.cleanups:
            if pending := self.cleanups.pop()():
                await pending

    async def assert_setup_retries(self, outcomes: tuple, expected_calls: list):
        replies = iter(outcomes)
        refresh_started = asyncio.Event()
        refresh_wait = asyncio.Event()
        refresh = None

        async def wait_for_snapshot() -> None:
            refresh_started.set()
            await refresh_wait.wait()

        async def fetch_properties(_device: str) -> list[dict]:
            nonlocal refresh
            if refresh is None:
                coordinator = self.entry.runtime_data.coordinator
                self.read_snapshot.side_effect = wait_for_snapshot
                coordinator._recovery_active = False  # noqa: SLF001 - allow the refresh to start
                refresh = asyncio.create_task(coordinator._async_update_data())  # noqa: SLF001
                await refresh_started.wait()
            reply = next(replies)
            if isinstance(reply, Exception):
                raise reply
            return reply

        self.client.get_properties.side_effect = fetch_properties
        with self.assertRaises(ConfigEntryNotReady):
            await integration.async_setup_entry(self.hass, self.entry)
        failed_runtime = self.entry.runtime_data
        self.assertEqual(self.client.get_properties.await_args_list, expected_calls)
        self.assertEqual(failed_runtime.properties, {})
        self.cancel_recovery_timer.assert_called_once_with()
        self.assertTrue(refresh.cancelled())
        self.remove_recordings_listener.assert_called_once_with()
        self.assertTrue(failed_runtime.recordings.closed)
        self.client.close.assert_awaited_once_with()
        self.client.set_poll_ms.assert_not_awaited()
        self.register_view.assert_not_awaited()
        self.entry.add_update_listener.assert_not_called()
        self.remove_update_listener.assert_not_called()
        self.hass.services.async_register.assert_not_called()
        self.hass.bus.async_listen.assert_not_called()
        self.forward.assert_not_awaited()
        self.registry_update.assert_not_called()
        self.device_registry.async_update_device.assert_not_called()
        self.assertEqual(self.registry.async_get(self.privacy.entity_id), self.privacy)
        await self.run_unload_callbacks()
        self.cancel_alarm_timer.assert_called_once_with()
        self.assertTrue(failed_runtime.guard_notifications.closed)
        self.remove_recordings_listener.assert_called_once_with()
        await self.assert_setup_after_recovery()

    async def assert_setup_after_recovery(self):
        next_client = Mock(
            get_properties=AsyncMock(side_effect=(self.manifest, [])),
            set_poll_ms=AsyncMock(),
            recordings_capability=None,
        )
        self.client_factory.return_value = next_client
        self.assertTrue(await integration.async_setup_entry(self.hass, self.entry))
        self.assertIs(self.entry.runtime_data.client, next_client)
        self.assertEqual(
            self.entry.runtime_data.properties, {"camera": self.manifest, "station": []}
        )
        self.forward.assert_awaited_once_with(self.entry, integration.PLATFORMS)
        self.register_view.assert_awaited_once_with(self.hass)
        self.entry.add_update_listener.assert_called_once()
        self.registry_update.assert_not_called()
        self.device_registry.async_update_device.assert_called_once_with(
            "synthetic-device", sw_version="2.1"
        )
        self.assertEqual(self.registry.async_get(self.privacy.entity_id), self.privacy)

    async def test_one_manifest_transport_failure_retries_setup(self):
        await self.assert_setup_retries(
            (
                EufySdkApiClientReplyTimeoutError(),
                [],
                EufySdkApiClientCommunicationError("connection closed"),
            ),
            [call("camera"), call("station"), call("camera")],
        )

    async def test_session_lost_after_list_retries_setup(self):
        await self.assert_setup_retries(
            (EufySdkApiClientAuthenticationError("session_not_ready"),),
            [call("camera")],
        )

    async def test_session_lost_after_one_manifest_retries_setup(self):
        await self.assert_setup_retries(
            (self.manifest, EufySdkApiClientAuthenticationError("session_not_ready")),
            [call("camera"), call("station")],
        )

    async def test_healthy_bridge_sets_up_without_retry(self):
        self.client.get_properties.side_effect = (self.manifest, [])
        self.assertTrue(await integration.async_setup_entry(self.hass, self.entry))
        self.assertEqual(
            self.client.get_properties.await_args_list,
            [call("camera"), call("station")],
        )
        self.assertEqual(
            self.entry.runtime_data.properties, {"camera": self.manifest, "station": []}
        )
        self.forward.assert_awaited_once_with(self.entry, integration.PLATFORMS)
        self.registry_update.assert_not_called()
        self.assertEqual(self.registry.entities, {self.privacy.entity_id: self.privacy})

    async def test_third_manifest_timeout_stops_setup_early(self):
        await self.assert_setup_retries(
            tuple(EufySdkApiClientReplyTimeoutError() for _ in range(4)),
            [call("camera"), call("station"), call("camera")],
        )

    async def test_stuck_bridge_fails_within_three_calls_on_a_full_roster(self):
        client = Mock(
            get_properties=AsyncMock(side_effect=EufySdkApiClientReplyTimeoutError())
        )
        roster = {f"camera_{index}": {} for index in range(16)}
        with self.assertRaises(ConfigEntryNotReady):
            await integration._async_fetch_initial_properties(  # noqa: SLF001
                client, roster
            )
        self.assertEqual(client.get_properties.await_count, 3)

    async def test_rejected_device_does_not_count_as_a_stuck_bridge(self):
        manifest = [{"name": "synthetic"}]
        client = Mock(
            get_properties=AsyncMock(
                side_effect=(
                    EufySdkApiClientReplyTimeoutError(),
                    EufySdkApiClientError("bridge_request_rejected"),
                    EufySdkApiClientReplyTimeoutError(),
                    manifest,
                    manifest,
                )
            )
        )
        properties = await integration._async_fetch_initial_properties(  # noqa: SLF001
            client, {"first": {}, "rejected": {}, "second": {}}
        )
        self.assertEqual(properties, {"first": manifest, "second": manifest})
        self.assertEqual(
            client.get_properties.await_args_list,
            [call(sn) for sn in ("first", "rejected", "second", "first", "second")],
        )

    async def test_first_timeout_recovers_and_rejected_device_is_skipped(self):
        self.client.get_properties.side_effect = (
            EufySdkApiClientReplyTimeoutError(),
            EufySdkApiClientError("bridge_request_rejected"),
            self.manifest,
        )
        self.assertTrue(await integration.async_setup_entry(self.hass, self.entry))
        self.assertEqual(
            self.client.get_properties.await_args_list,
            [call("camera"), call("station"), call("camera")],
        )
        self.assertEqual(self.entry.runtime_data.properties, {"camera": self.manifest})
        self.forward.assert_awaited_once_with(self.entry, integration.PLATFORMS)
        self.client.close.assert_not_awaited()
        self.registry_update.assert_not_called()


class AuditSetupTests(unittest.IsolatedAsyncioTestCase):
    def assert_new_registry_defaults(self, added: dict[str, er.RegistryEntry]):
        self.assertIsNone(added["doorbell_recordDuration"].hidden_by)
        self.assertIsNone(added["doorbell_recordDuration"].disabled_by)
        for unique_id in ("mains_recordDuration", "doorbell_imageFlipped"):
            row = added[unique_id]
            self.assertEqual(row.hidden_by, er.RegistryEntryHider.INTEGRATION)
            self.assertEqual(row.disabled_by, er.RegistryEntryDisabler.INTEGRATION)
            self.assertEqual(
                row.options["eufy_sdk"][APP_CONTROL_MARKER],
                {"version": 1, "owned": True, "owned_disabled": True},
            )
        for object_id, unique_id in (
            ("light", "mains_light"),
            ("light_2", "floodlight_light"),
            ("light_3", "mains_extra_light"),
            ("light_4", "floodlight_extra_light"),
        ):
            row = added[unique_id]
            self.assertEqual(row.entity_id, f"switch.{object_id}")
            self.assertEqual(row.original_name, "Light")
            self.assertIsNone(row.hidden_by)
            self.assertIsNone(row.disabled_by)
            self.assertEqual(row.options, {})
        new_sound_type = added["supported_new_soundDetectionType"]
        self.assertEqual(new_sound_type.hidden_by, er.RegistryEntryHider.INTEGRATION)
        self.assertEqual(
            new_sound_type.disabled_by, er.RegistryEntryDisabler.INTEGRATION
        )
        self.assertEqual(
            new_sound_type.options["eufy_sdk"][MARKER],
            {"version": 1, "owned": True, "owned_disabled": True},
        )

    def assert_migrated_visibility(
        self,
        registry: er.EntityRegistry,
        old_tone: er.RegistryEntry,
        old_recording: er.RegistryEntry,
        old_sound_type: er.RegistryEntry,
    ) -> None:
        for original, marker in (
            (old_tone, MARKER),
            (old_recording, APP_CONTROL_MARKER),
            (old_sound_type, MARKER),
        ):
            row = registry.async_get(original.entity_id)
            self.assertEqual(row.unique_id, original.unique_id)
            self.assertIsNone(row.disabled_by)
            self.assertEqual(row.hidden_by, er.RegistryEntryHider.INTEGRATION)
            self.assertEqual(
                row.options["eufy_sdk"][marker], {"version": 1, "owned": True}
            )

    async def release_app_control_hides(self, hass: Mock, entry_id: str) -> None:
        handler = next(
            call.args[2]
            for call in reversed(hass.services.async_register.call_args_list)
            if call.args[1] == "release_audit_hides"
        )
        hass.auth.async_get_user = AsyncMock(
            return_value=SimpleNamespace(is_admin=True)
        )
        hass.async_run_hass_job = lambda job, call: job.target(call)
        await handler(
            SimpleNamespace(
                data={"entry_id": entry_id, "app_control_absences_only": True},
                context=SimpleNamespace(user_id=True),
            )
        )

    async def create_registry(self) -> tuple[HomeAssistant, er.EntityRegistry]:
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        registry_hass = HomeAssistant(directory.name)
        self.addAsyncCleanup(registry_hass.async_stop)
        dr.async_setup(registry_hass)
        await dr.async_load(registry_hass)
        registry = er.EntityRegistry(registry_hass)
        await registry.async_load()
        return registry_hass, registry

    async def test_real_setup_registers_defaults_and_preserves_existing_rows(
        self,
    ):
        registry_hass, registry = await self.create_registry()
        hass = Mock(data={}, http=None)
        entry = Mock(
            entry_id="synthetic-entry",
            domain="eufy_sdk",
            options={},
            disabled_by=None,
            pref_disable_new_entities=False,
        )
        entry.data = {CONF_HOST: "bridge", CONF_PORT: 3000}
        registry_hass.config_entries = Mock()
        registry_hass.config_entries.async_get_entry.return_value = entry

        roster = {
            "station": {"model": "T9000", "state": {}},
            "mains": {"model": "T8425", "stationSn": "station", "state": {}},
            "floodlight": {"model": "T8426", "stationSn": "station", "state": {}},
            "mains_extra": {"model": "T8425", "stationSn": "station", "state": {}},
            "floodlight_extra": {"model": "T8426", "stationSn": "station", "state": {}},
            "supported": {"model": "T8416", "stationSn": "station", "state": {}},
            "supported_new": {"model": "T8416", "stationSn": "station", "state": {}},
            "doorbell": {"model": "T8214", "stationSn": "station", "state": {}},
        }
        coordinator = Mock(data=roster, solix_devices={})
        coordinator.async_config_entry_first_refresh = AsyncMock()
        light = {"name": "light", "type": "bool", "writable": True}
        sound_type = {
            "name": "soundDetectionType",
            "type": "enum",
            "writable": True,
            "enumValues": {"0": "Default"},
        }
        properties = {
            "station": [{"name": "hubAlarmTone", "type": "enum", "writable": True}],
            "mains": [
                {"name": "recordDuration", "type": "number"},
                {"name": "recordInterval", "type": "number"},
                light,
            ],
            "floodlight": [light],
            "mains_extra": [light],
            "floodlight_extra": [light],
            "supported": [
                {"name": "soundDetection", "type": "bool", "writable": True},
                sound_type,
            ],
            "supported_new": [sound_type],
            "doorbell": [
                {"name": "imageFlipped", "type": "bool", "writable": True},
                {"name": "recordDuration", "type": "number"},
            ],
        }
        client = Mock(
            set_poll_ms=AsyncMock(),
            get_properties=AsyncMock(side_effect=properties.__getitem__),
        )
        old_tone = registry.async_get_or_create(
            "select", "eufy_sdk", "station_hubAlarmTone", config_entry=entry
        )
        old_recording = registry.async_get_or_create(
            "sensor",
            "eufy_sdk",
            "mains_recordInterval",
            config_entry=entry,
            suggested_object_id="existing_recording",
        )
        old_hidden = registry.async_get_or_create(
            "switch",
            "eufy_sdk",
            "supported_soundDetection",
            config_entry=entry,
            disabled_by=er.RegistryEntryDisabler.USER,
            hidden_by=er.RegistryEntryHider.INTEGRATION,
            get_initial_options=lambda: {"eufy_sdk": {MARKER: {"owned": True}}},
        )
        old_visible = registry.async_get_or_create(
            "sensor", "eufy_sdk", "mains_videoQuality", config_entry=entry
        )
        old_sound_type = registry.async_get_or_create(
            "select", "eufy_sdk", "supported_soundDetectionType", config_entry=entry
        )
        added = {}

        async def forward(config_entry: Any, _platforms: Any) -> None:
            for domain, platform in (
                ("sensor", sensor),
                ("switch", switch),
                ("select", select),
            ):
                entities = []
                await platform.async_setup_entry(hass, config_entry, entities.extend)
                for entity in entities:
                    entity.hass = registry_hass
                    is_light = entity.unique_id.endswith("_light")
                    added[entity.unique_id] = registry.async_get_or_create(
                        domain,
                        "eufy_sdk",
                        entity.unique_id,
                        config_entry=entry,
                        get_initial_options=entity.get_initial_entity_options,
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
                        original_name=entity.name if is_light else None,
                        suggested_object_id="light" if is_light else None,
                    )

        hass.config_entries.async_forward_entry_setups = AsyncMock(side_effect=forward)

        async def reload_entry() -> None:
            for cleanup in entry.async_on_unload.call_args_list:
                cleanup.args[0]()
            entry.async_on_unload.reset_mock()
            self.assertTrue(await integration.async_setup_entry(hass, entry))

        with (
            patch.object(
                integration, "EufySdkDataUpdateCoordinator", return_value=coordinator
            ),
            patch.object(integration, "EufySdkApiClient", return_value=client),
            patch.object(integration, "async_get_clientsession", return_value=Mock()),
            patch.object(
                integration, "async_get_loaded_integration", return_value=Mock()
            ),
            patch.object(er, "async_get", return_value=registry),
        ):
            self.assertTrue(await integration.async_setup_entry(hass, entry))
            flip = added["doorbell_imageFlipped"]
            self.assert_new_registry_defaults(added)
            self.assertEqual(registry.async_get(flip.entity_id), flip)
            self.assert_migrated_visibility(
                registry, old_tone, old_recording, old_sound_type
            )
            migrated_tone, migrated_recording, migrated_sound_type = (
                registry.async_get(original.entity_id)
                for original in (old_tone, old_recording, old_sound_type)
            )
            self.assertEqual(registry.async_get(old_hidden.entity_id), old_hidden)
            lights = [row for uid, row in added.items() if uid.endswith("_light")]

            renamed = registry.async_update_entity(
                added["mains_recordDuration"].entity_id,
                new_entity_id="sensor.custom_recording",
                hidden_by=None,
                disabled_by=None,
            )
            await reload_entry()
            for original in (
                renamed,
                flip,
                migrated_tone,
                migrated_recording,
                old_hidden,
                migrated_sound_type,
                *lights,
            ):
                self.assertEqual(registry.async_get(original.entity_id), original)

            await self.release_app_control_hides(hass, entry.entry_id)
            await reload_entry()
            for original in (flip, old_recording):
                released = registry.async_get(original.entity_id)
                self.assertIsNone(released.hidden_by)
                self.assertIsNone(released.disabled_by)
                self.assertTrue(
                    released.options["eufy_sdk"][APP_CONTROL_MARKER]["released"]
                )
            for original in (
                migrated_tone,
                old_hidden,
                old_visible,
                migrated_sound_type,
                *lights,
            ):
                self.assertEqual(registry.async_get(original.entity_id), original)

    async def test_real_setup_owns_new_hidden_rows_and_admin_service_releases_them(
        self,
    ):
        hass = Mock(data={}, http=None)
        entry = Mock(entry_id="synthetic-entry", domain="eufy_sdk", options={})
        entry.data = {CONF_HOST: "bridge", CONF_PORT: 3000}
        coordinator = Mock(data={"station": {"model": "T9000-family", "state": {}}})
        coordinator.async_config_entry_first_refresh = AsyncMock()
        client = Mock(
            set_poll_ms=AsyncMock(),
            get_properties=AsyncMock(
                return_value=[
                    {
                        "name": "hubAlarmTone",
                        "type": "enum",
                        "kind": "enum",
                        "writable": True,
                        "enumValues": {"0": "Default"},
                    }
                ]
            ),
        )
        registry = Registry([])
        created = []

        async def forward(config_entry: Any, _platforms: Any) -> None:
            self.assertEqual(registry.entities, {})
            entity = EufySdkSelect(
                coordinator,
                "station",
                config_entry.runtime_data.properties["station"][0],
            )
            self.assertFalse(entity.entity_registry_visible_default)
            self.assertFalse(entity.entity_registry_enabled_default)
            row = Entry(
                entity_id="select.tone",
                domain="select",
                unique_id=entity.unique_id,
                hidden_by=er.RegistryEntryHider.INTEGRATION,
                disabled_by=er.RegistryEntryDisabler.INTEGRATION,
                options=entity.get_initial_entity_options(),
            )
            registry.entities[row.entity_id] = row
            created.append(row)

        hass.config_entries.async_forward_entry_setups = AsyncMock(side_effect=forward)
        with (
            patch.object(
                integration, "EufySdkDataUpdateCoordinator", return_value=coordinator
            ),
            patch.object(integration, "EufySdkApiClient", return_value=client),
            patch.object(integration, "async_get_clientsession", return_value=Mock()),
            patch.object(
                integration, "async_get_loaded_integration", return_value=Mock()
            ),
            patch.object(er, "async_get", return_value=registry),
            patch.object(
                er,
                "async_entries_for_config_entry",
                side_effect=lambda _reg, _id: list(registry.entities.values()),
            ),
        ):
            self.assertTrue(await integration.async_setup_entry(hass, entry))
            self.assertEqual(len(created), 1)
            self.assertEqual(registry.async_get("select.tone"), created[0])
            self.assertEqual(
                created[0].options["eufy_sdk"][MARKER],
                {"version": 1, "owned": True, "owned_disabled": True},
            )
            registration = next(
                call
                for call in hass.services.async_register.call_args_list
                if call.args[1] == "release_audit_hides"
            )
            handler = registration.args[2]
            hass.auth.async_get_user = AsyncMock(
                return_value=SimpleNamespace(is_admin=False)
            )
            call = SimpleNamespace(
                data={"entry_id": entry.entry_id}, context=SimpleNamespace(user_id=True)
            )
            with self.assertRaises(Unauthorized):
                await handler(call)
            self.assertEqual(
                registry.async_get("select.tone").hidden_by,
                er.RegistryEntryHider.INTEGRATION,
            )
            hass.auth.async_get_user = AsyncMock(
                return_value=SimpleNamespace(is_admin=True)
            )
            hass.async_run_hass_job = lambda job, service_call: job.target(service_call)
            await handler(call)
            self.assertIsNone(registry.async_get("select.tone").hidden_by)
            self.assertIsNone(registry.async_get("select.tone").disabled_by)
            self.assertTrue(
                registry.async_get("select.tone").options["eufy_sdk"][MARKER][
                    "released"
                ]
            )
            with self.assertRaisesRegex(HomeAssistantError, "not loaded"):
                await handler(
                    SimpleNamespace(data={"entry_id": "unloaded"}, context=call.context)
                )
            for cleanup in entry.async_on_unload.call_args_list:
                cleanup.args[0]()
            hass.services.async_remove.assert_any_call(
                "eufy_sdk", "release_audit_hides"
            )

    def test_duplicate_ringtone_read_is_limited_to_attached_t9000(self):
        spec = {
            "name": "ringtoneVolume",
            "type": "number",
            "kind": "percent",
            "writable": True,
        }
        for model in ("T9000-family", "T8030"):
            coordinator = SimpleNamespace(
                data={"camera": {"stationSn": "station"}, "station": {"model": model}}
            )
            entry = SimpleNamespace(
                runtime_data=SimpleNamespace(
                    coordinator=coordinator, properties={"camera": [spec]}
                )
            )
            self.assertEqual(
                _is_sensor(spec, t9000=model.startswith("T9000")),
                model.startswith("T9000"),
            )
            decisions = _presentation_decisions(entry)
            self.assertFalse(decisions[("sensor", "camera_ringtoneVolume")])

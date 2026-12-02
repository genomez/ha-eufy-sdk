"""Exercise real entry setup, default-disabled registration and admin release."""

# ruff: noqa: ANN201, D101, D102, INP001, PT009, PT027

import unittest
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

import custom_components.eufy_sdk as integration
from custom_components.eufy_sdk import select, sensor, switch
from custom_components.eufy_sdk.audit_visibility import APP_CONTROL_MARKER, MARKER
from custom_components.eufy_sdk.const import CONF_HOST, CONF_PORT
from custom_components.eufy_sdk.property_entities import _presentation_decisions
from custom_components.eufy_sdk.select import EufySdkSelect
from custom_components.eufy_sdk.sensor import _is_sensor
from tests.test_property_entities import Entry, Registry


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

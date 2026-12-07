"""The confirmed View Mode select is added only to eligible cameras."""

# ruff: noqa: ANN201, D101, D102, D103, INP001, PT009, PT027

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from homeassistant.const import EntityCategory

from custom_components.eufy_sdk.api import EufySdkApiClient, EufySdkApiClientError
from custom_components.eufy_sdk.property_entities import _presentation_decisions
from custom_components.eufy_sdk.property_sync import apply_property_event
from custom_components.eufy_sdk.select import EufySdkViewModeSelect, async_setup_entry


def fixture():
    devices = {
        "camera": {"model": "T8425", "stationSn": "station", "state": {"viewMode": 0}},
        "unsupported_parent": {"model": "T8425", "stationSn": "legacy"},
        "without_property": {"model": "T8425", "stationSn": "station"},
        "sibling": {"model": "T8416", "stationSn": "station"},
        "doorbell": {"model": "T8214", "stationSn": "station"},
        "floodlight": {"model": "T8426", "stationSn": "station"},
        "station": {"model": "T9000"},
        "legacy": {"model": "T8030"},
    }
    spec = {
        "name": "viewMode",
        "type": "enum",
        "kind": "enum",
        "enumValues": {"0": "Single View", "12": "Dual View"},
        "writable": True,
    }
    coordinator = Mock(data=devices, solix_devices={})
    entry = SimpleNamespace(
        runtime_data=SimpleNamespace(
            coordinator=coordinator,
            properties={sn: [spec] for sn in devices if sn != "without_property"},
        )
    )
    coordinator.config_entry = entry
    entry.runtime_data.client = Mock(set_property=AsyncMock())
    return entry, coordinator


class ViewModeTests(unittest.IsolatedAsyncioTestCase):
    async def test_setup_adds_one_enabled_config_select_without_registry_changes(self):
        entry, _ = fixture()
        properties = entry.runtime_data.properties
        entry.runtime_data.properties = {}
        baseline = _presentation_decisions(entry)
        entry.runtime_data.properties = properties
        add = Mock()
        hass = Mock()
        await async_setup_entry(hass, entry, add)
        (select,) = add.call_args.args[0]
        self.assertIsInstance(select, EufySdkViewModeSelect)
        self.assertEqual(select.unique_id, "camera_viewMode")
        self.assertEqual(select.translation_key, "view_mode")
        self.assertEqual(select.options, ["Single View", "Dual View"])
        self.assertEqual(select.entity_category, EntityCategory.CONFIG)
        self.assertTrue(select.entity_registry_enabled_default)
        self.assertEqual(_presentation_decisions(entry), baseline)
        self.assertFalse(any(key.endswith("_viewMode") for _, key in baseline))
        self.assertEqual(hass.mock_calls, [])

    async def test_state_only_follows_reports_and_recovers_from_unknown(self):
        entry, coordinator = fixture()
        select = EufySdkViewModeSelect(
            coordinator, "camera", entry.runtime_data.properties["camera"][0]
        )
        self.assertEqual(select.current_option, "Single View")

        def report(value: int | str | None) -> None:
            apply_property_event(
                coordinator,
                {
                    "event": "propertyChanged",
                    "deviceSn": "camera",
                    "property": "viewMode",
                    "value": value,
                },
            )

        started = asyncio.Event()
        release = asyncio.Event()

        async def confirm(*_args: object) -> None:
            started.set()
            await release.wait()
            report(12)

        client = entry.runtime_data.client
        client.set_property.side_effect = confirm
        write = asyncio.create_task(select.async_select_option("Dual View"))
        await started.wait()
        self.assertEqual(select.current_option, "Single View")
        release.set()
        await write
        client.set_property.assert_awaited_once_with("camera", "viewMode", 12)
        self.assertEqual(select.current_option, "Dual View")
        coordinator.request_state_refresh.assert_called_once()
        for value in (None, 7, "Other"):
            report(value)
            self.assertIsNone(select.current_option)
        report(0)
        self.assertEqual(select.current_option, "Single View")
        client.set_property.side_effect = EufySdkApiClientError("view_mode_unconfirmed")
        with self.assertRaisesRegex(EufySdkApiClientError, "view_mode_unconfirmed"):
            await select.async_select_option("Dual View")
        self.assertEqual(select.current_option, "Single View")

    async def test_set_uses_normal_command_with_confirmation_budget(self):
        client = Mock(rpc=AsyncMock())
        await EufySdkApiClient.set_property(client, "camera", "viewMode", 0)
        client.rpc.assert_awaited_once_with(
            "device.set", timeout=60, sn="camera", name="viewMode", value=0
        )

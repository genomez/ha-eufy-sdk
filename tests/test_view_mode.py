"""The confirmed View Mode select is added only to eligible cameras."""

# ruff: noqa: ANN201, D101, D102, D103, INP001, PT009, PT027

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from homeassistant.const import EntityCategory
from homeassistant.exceptions import HomeAssistantError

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
    async def test_setup_adds_enabled_config_selects_without_registry_changes(self):
        entry, _ = fixture()
        properties = entry.runtime_data.properties
        entry.runtime_data.properties = {}
        baseline = _presentation_decisions(entry)
        entry.runtime_data.properties = properties
        add = Mock()
        hass = Mock()
        await async_setup_entry(hass, entry, add)
        selects = [
            select
            for select in add.call_args.args[0]
            if isinstance(select, EufySdkViewModeSelect)
        ]
        self.assertEqual(
            [select.unique_id for select in selects],
            ["camera_viewMode", "sibling_viewMode", "doorbell_viewMode"],
        )
        for select in selects:
            self.assertIsInstance(select, EufySdkViewModeSelect)
            self.assertEqual(select.translation_key, "view_mode")
            self.assertEqual(select.entity_category, EntityCategory.CONFIG)
            self.assertTrue(select.entity_registry_enabled_default)
        self.assertEqual(_presentation_decisions(entry), baseline)
        self.assertFalse(any(key.endswith("_viewMode") for _, key in baseline))
        self.assertEqual(hass.mock_calls, [])

    async def test_each_model_maps_ordered_options_and_writes_numeric_values(self):
        entry, coordinator = fixture()
        add = Mock()
        await async_setup_entry(Mock(), entry, add)
        selects = {select.unique_id: select for select in add.call_args.args[0]}
        client = entry.runtime_data.client
        camera_modes = {"Single View": 0, "Dual View": 12}
        for sn, modes, unknown in (
            ("camera", camera_modes, 2),
            ("sibling", camera_modes, 2),
            (
                "doorbell",
                {
                    "Stacked": 12,
                    "PiP top-left": 2,
                    "PiP top-right": 3,
                    "PiP bottom-left": 4,
                    "PiP bottom-right": 5,
                },
                0,
            ),
        ):
            with self.subTest(sn=sn):
                select = selects[f"{sn}_viewMode"]
                self.assertEqual(select.options, list(modes))
                for label, value in modes.items():
                    coordinator.data[sn]["state"] = {"viewMode": value}
                    self.assertEqual(select.current_option, label)
                    client.set_property.reset_mock()
                    await select.async_select_option(label)
                    client.set_property.assert_awaited_once_with(sn, "viewMode", value)
                for value in (unknown, 99, "unrecognized", None):
                    coordinator.data[sn]["state"] = {"viewMode": value}
                    self.assertIsNone(select.current_option)
                client.set_property.reset_mock()
                await select.async_select_option("Unsupported")
                client.set_property.assert_not_awaited()

    async def test_write_fails_when_camera_model_or_station_is_missing(self):
        for missing in ("model", "station"):
            with self.subTest(missing=missing):
                entry, coordinator = fixture()
                select = EufySdkViewModeSelect(
                    coordinator, "camera", entry.runtime_data.properties["camera"][0]
                )
                if missing == "model":
                    del coordinator.data["camera"]["model"]
                else:
                    del coordinator.data["station"]

                with self.assertRaisesRegex(
                    HomeAssistantError, "View Mode is unavailable"
                ):
                    await select.async_select_option("Dual View")

                entry.runtime_data.client.set_property.assert_not_awaited()
                coordinator.request_state_refresh.assert_not_called()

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

"""Test the Lens zoom select through the bridge contract."""

# ruff: noqa: ANN201, D101, D102, D103, INP001, PT009, PT027

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from homeassistant.core import Event, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.restore_state import RestoreEntity

from custom_components.eufy_sdk.api import (
    EufySdkApiClient,
    EufySdkApiClientError,
    EufySdkApiClientReplyTimeoutError,
)
from custom_components.eufy_sdk.bridge_events import async_dispatch_bridge_event
from custom_components.eufy_sdk.select import EufySdkLensZoomSelect, async_setup_entry

ROOT = str(Path(__file__).resolve().parents[1])


def fixture():
    devices = {
        "camera": {"model": "T8425", "stationSn": "station"},
        "legacy_camera": {"model": "T8425", "stationSn": "legacy"},
        "sibling": {"model": "T8416", "stationSn": "station"},
        "solocam": {"model": "T8170", "stationSn": "station"},
        "doorbell": {"model": "T8214", "stationSn": "station"},
        "other_floodlight": {"model": "T8426", "stationSn": "station"},
        "other_solocam": {"model": "T8171", "stationSn": "station"},
        "single_lens_camera": {"model": "T8134", "stationSn": "station"},
        "station": {"model": "T9000"},
        "legacy": {"model": "T8030"},
    }
    coordinator = Mock(data=devices, solix_devices={}, last_update_success=True)
    client = Mock(rpc=AsyncMock())
    client.set_lens_zoom = EufySdkApiClient.set_lens_zoom.__get__(client)
    entry = SimpleNamespace(
        entry_id="fixture-entry",
        runtime_data=SimpleNamespace(
            coordinator=coordinator, properties={}, client=client
        ),
    )
    coordinator.config_entry = entry
    return entry, coordinator, client


class LensZoomTests(unittest.IsolatedAsyncioTestCase):
    async def test_setup_registers_only_supported_models_with_expected_defaults(self):
        entry, _, client = fixture()
        add = Mock()
        await async_setup_entry(Mock(), entry, add)
        selects = {select.unique_id: select for select in add.call_args.args[0]}
        defaults = {
            "camera_lensZoom": True,
            "sibling_lensZoom": False,
            "solocam_lensZoom": False,
        }
        self.assertCountEqual(selects, defaults)
        for unique_id, enabled in defaults.items():
            with self.subTest(unique_id=unique_id):
                select = selects[unique_id]
                self.assertIsInstance(select, EufySdkLensZoomSelect)
                self.assertEqual(select.translation_key, "lens_zoom")
                self.assertEqual(select.options, ["1x", "2x", "3x"])
                self.assertIs(select.entity_registry_enabled_default, enabled)
                self.assertTrue(select.available)
                self.assertIsNone(select.current_option)
                self.assertEqual(select.extra_state_attributes, {})
        client.rpc.assert_not_awaited()

    async def test_each_selection_uses_one_rpc_and_errors_leave_state_alone(self):
        _, coordinator, client = fixture()
        select = EufySdkLensZoomSelect(coordinator, "camera")
        for level in (1, 2, 3):
            client.rpc.reset_mock()
            await select.async_select_option(f"{level}x")
            client.rpc.assert_awaited_once_with(
                "device.action",
                timeout=65,
                sn="camera",
                action="lensZoom",
                args=[level],
            )
            self.assertIsNone(select.current_option)
        for error, message in (
            (
                EufySdkApiClientError("command_rejected"),
                "Lens zoom command was rejected",
            ),
            (
                EufySdkApiClientError("command_ack_timeout"),
                "timed out waiting for acknowledgement",
            ),
            (EufySdkApiClientReplyTimeoutError(), "Lens zoom command timed out"),
        ):
            client.rpc.reset_mock(side_effect=True)
            client.rpc.side_effect = error
            with self.assertRaisesRegex(HomeAssistantError, message):
                await select.async_select_option("2x")
            client.rpc.assert_awaited_once()
            self.assertIsNone(select.current_option)
        client.rpc.reset_mock()
        with self.assertRaisesRegex(HomeAssistantError, "Unknown lens zoom option"):
            await select.async_select_option("4x")
        del coordinator.data["station"]
        self.assertFalse(select.available)
        with self.assertRaisesRegex(HomeAssistantError, "Lens zoom is unavailable"):
            await select.async_select_option("1x")
        client.rpc.assert_not_awaited()

    async def test_bridge_events_apply_levels_unknown_and_noop_updates(self):
        _, coordinator, _ = fixture()
        select = EufySdkLensZoomSelect(coordinator, "camera")
        select.hass = Mock()
        with (
            patch(
                "custom_components.eufy_sdk.select.async_listen_bridge_event"
            ) as listen,
            patch.object(select, "async_write_ha_state") as write,
        ):
            await select.async_added_to_hass()
            handle = listen.call_args.args[1]

            def report(
                level: object, device: str = "camera", event: str = "lensZoomChanged"
            ) -> None:
                handle(
                    Event(
                        "bridge", {"event": event, "deviceSn": device, "level": level}
                    )
                )

            report(2, device="sibling")
            report(3, event="propertyChanged")
            self.assertIsNone(select.current_option)
            write.assert_not_called()
            for value, option in ((3, "3x"), (2, "2x"), (1, "1x"), (4, None)):
                write.reset_mock()
                report(value)
                report(value)
                self.assertEqual(select.current_option, option)
                write.assert_called_once()
            for value in (None, "3", True):
                report(2)
                report(value)
                self.assertIsNone(select.current_option)

    async def test_startup_restore_reconnect_and_hello_never_send_zoom(self):
        entry, coordinator, client = fixture()
        select = EufySdkLensZoomSelect(coordinator, "sibling")
        hass = select.hass = HomeAssistant(ROOT)
        report = {"event": "lensZoomChanged", "deviceSn": "sibling", "level": 3}
        hello = {"event": "hello"}

        with patch.object(select, "async_write_ha_state") as write:
            await select.async_added_to_hass()
            self.assertNotIsInstance(select, RestoreEntity)
            self.assertIsNone(select.current_option)
            async_dispatch_bridge_event(hass, report, entry_id=entry.entry_id)
            await hass.async_block_till_done()
            self.assertEqual(select.current_option, "3x")

            write.reset_mock()
            async_dispatch_bridge_event(hass, hello, entry_id="other-entry")
            await hass.async_block_till_done()
            self.assertEqual(select.current_option, "3x")
            write.assert_not_called()

            async_dispatch_bridge_event(hass, hello, entry_id=entry.entry_id)
            await hass.async_block_till_done()
            self.assertIsNone(select.current_option)
            write.assert_called_once()

            async_dispatch_bridge_event(hass, report, entry_id=entry.entry_id)
            await hass.async_block_till_done()
            self.assertEqual(select.current_option, "3x")
            coordinator.last_update_success = False
            select._handle_coordinator_update()  # noqa: SLF001
            self.assertFalse(select.available)
            self.assertIsNone(select.current_option)

            async_dispatch_bridge_event(hass, report, entry_id=entry.entry_id)
            await hass.async_block_till_done()
            coordinator.last_update_success = True
            select._handle_coordinator_update()  # noqa: SLF001
            self.assertTrue(select.available)
            self.assertIsNone(select.current_option)
            client.rpc.assert_not_awaited()

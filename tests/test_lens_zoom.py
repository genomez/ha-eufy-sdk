"""Test the Lens zoom select through the bridge contract."""

# ruff: noqa: ANN201, D101, D102, D103, INP001, PT009, PT027

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.json import json_dumps
from homeassistant.helpers.restore_state import (
    DATA_RESTORE_STATE,
    RestoredExtraData,
    RestoreStateData,
    StoredState,
)
from homeassistant.util import dt as dt_util
from homeassistant.util.json import json_loads

from custom_components.eufy_sdk.api import (
    EufySdkApiClient,
    EufySdkApiClientError,
    EufySdkApiClientReplyTimeoutError,
)
from custom_components.eufy_sdk.bridge_events import async_dispatch_bridge_event
from custom_components.eufy_sdk.select import EufySdkLensZoomSelect, async_setup_entry

ROOT = str(Path(__file__).resolve().parents[1])
ENTITY_ID = "select.fixture_lens_zoom"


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
        select.hass = HomeAssistant(ROOT)
        select.entity_id = ENTITY_ID
        select.hass.data[DATA_RESTORE_STATE] = RestoreStateData(select.hass)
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

    async def test_reload_and_core_startup_restore_the_display_without_sending_zoom(
        self,
    ):
        entry, coordinator, client = fixture()
        hass = HomeAssistant(ROOT)
        data = hass.data[DATA_RESTORE_STATE] = RestoreStateData(hass)

        async def attach(hass: HomeAssistant) -> EufySdkLensZoomSelect:
            select = EufySdkLensZoomSelect(coordinator, "camera")
            select.hass = hass
            select.entity_id = ENTITY_ID
            with patch.object(Entity, "async_internal_added_to_hass", AsyncMock()):
                await select.async_internal_added_to_hass()
            await select.async_added_to_hass()
            return select

        async def detach(select: EufySdkLensZoomSelect) -> None:
            await select.async_will_remove_from_hass()
            with patch.object(
                Entity, "async_internal_will_remove_from_hass", AsyncMock()
            ):
                await select.async_internal_will_remove_from_hass()

        select = await attach(hass)
        self.assertIsNone(select.current_option)
        with patch.object(select, "async_write_ha_state"):
            async_dispatch_bridge_event(
                hass,
                {"event": "lensZoomChanged", "deviceSn": "camera", "level": 3},
                entry_id=entry.entry_id,
            )
            await hass.async_block_till_done()
        hass.states.async_set(ENTITY_ID, select.state)
        await detach(select)

        reloaded = await attach(hass)
        self.assertEqual(reloaded.current_option, "3x")
        client.rpc.assert_not_awaited()
        await detach(reloaded)

        restarted = HomeAssistant(ROOT)
        restored = restarted.data[DATA_RESTORE_STATE] = RestoreStateData(restarted)
        restored.last_states[ENTITY_ID] = StoredState.from_dict(
            json_loads(json_dumps(data.last_states[ENTITY_ID].as_dict()))
        )
        select = await attach(restarted)
        self.assertEqual(select.current_option, "3x")
        client.rpc.assert_not_awaited()
        await select.async_select_option("3x")
        client.rpc.assert_awaited_once_with(
            "device.action", timeout=65, sn="camera", action="lensZoom", args=[3]
        )

    async def test_saved_level_is_kept_when_added_while_unavailable(self):
        _, coordinator, client = fixture()
        coordinator.last_update_success = False
        hass = HomeAssistant(ROOT)
        data = hass.data[DATA_RESTORE_STATE] = RestoreStateData(hass)
        data.last_states[ENTITY_ID] = StoredState(
            State(ENTITY_ID, "2x"), None, dt_util.utcnow()
        )
        select = EufySdkLensZoomSelect(coordinator, "camera")
        select.hass = hass
        select.entity_id = ENTITY_ID

        await select.async_added_to_hass()

        self.assertFalse(select.available)
        self.assertEqual(select.current_option, "2x")
        coordinator.last_update_success = True
        self.assertTrue(select.available)
        self.assertEqual(select.current_option, "2x")
        client.rpc.assert_not_awaited()
        await select.async_will_remove_from_hass()

    async def test_level_saved_while_unavailable_survives_core_restart(self):
        entry, coordinator, client = fixture()
        hass = HomeAssistant(ROOT)
        hass.data[DATA_RESTORE_STATE] = RestoreStateData(hass)
        select = EufySdkLensZoomSelect(coordinator, "camera")
        select.hass = hass
        select.entity_id = ENTITY_ID
        with patch.object(Entity, "async_internal_added_to_hass", AsyncMock()):
            await select.async_internal_added_to_hass()
        await select.async_added_to_hass()
        with patch.object(select, "async_write_ha_state"):
            async_dispatch_bridge_event(
                hass,
                {"event": "lensZoomChanged", "deviceSn": "camera", "level": 2},
                entry_id=entry.entry_id,
            )
            await hass.async_block_till_done()
        self.assertEqual(select.current_option, "2x")

        # HA saves restore data while the bridge is down: the state is unavailable.
        coordinator.last_update_success = False
        self.assertFalse(select.available)
        hass.states.async_set(ENTITY_ID, STATE_UNAVAILABLE)
        (stored,) = hass.data[DATA_RESTORE_STATE].async_get_stored_states()
        self.assertEqual(stored.state.state, STATE_UNAVAILABLE)
        await select.async_will_remove_from_hass()

        restarted = HomeAssistant(ROOT)
        restored = restarted.data[DATA_RESTORE_STATE] = RestoreStateData(restarted)
        restored.last_states[ENTITY_ID] = StoredState.from_dict(
            json_loads(json_dumps(stored.as_dict()))
        )
        coordinator.last_update_success = True
        again = EufySdkLensZoomSelect(coordinator, "camera")
        again.hass = restarted
        again.entity_id = ENTITY_ID
        await again.async_added_to_hass()
        self.assertEqual(again.current_option, "2x")
        self.assertEqual(again.extra_restore_state_data.as_dict(), {"lens_zoom": "2x"})
        client.rpc.assert_not_awaited()
        await again.async_will_remove_from_hass()

    async def test_saved_unknown_level_wins_over_an_older_state(self):
        _, coordinator, client = fixture()
        select = EufySdkLensZoomSelect(coordinator, "camera")
        self.assertIsNone(select.current_option)
        self.assertEqual(select.extra_restore_state_data.as_dict(), {"lens_zoom": None})
        hass = HomeAssistant(ROOT)
        data = hass.data[DATA_RESTORE_STATE] = RestoreStateData(hass)
        for extra in ({"lens_zoom": None}, {"lens_zoom": []}, {"lens_zoom": "4x"}):
            with self.subTest(extra=extra):
                # A stop-time dump can pair an older displayed state with newer data.
                data.last_states[ENTITY_ID] = StoredState.from_dict(
                    json_loads(
                        json_dumps(
                            StoredState(
                                State(ENTITY_ID, "3x"),
                                RestoredExtraData(extra),
                                dt_util.utcnow(),
                            ).as_dict()
                        )
                    )
                )
                again = EufySdkLensZoomSelect(coordinator, "camera")
                again.hass = hass
                again.entity_id = ENTITY_ID
                await again.async_added_to_hass()
                self.assertIsNone(again.current_option)
                await again.async_will_remove_from_hass()
        client.rpc.assert_not_awaited()

    async def test_invalid_saved_levels_are_ignored(self):
        _, coordinator, client = fixture()
        hass = HomeAssistant(ROOT)
        data = hass.data[DATA_RESTORE_STATE] = RestoreStateData(hass)
        for state in ("4x", STATE_UNKNOWN, STATE_UNAVAILABLE):
            with self.subTest(state=state):
                data.last_states[ENTITY_ID] = StoredState(
                    State(ENTITY_ID, state), None, dt_util.utcnow()
                )
                select = EufySdkLensZoomSelect(coordinator, "camera")
                select.hass = hass
                select.entity_id = ENTITY_ID
                await select.async_added_to_hass()
                self.assertIsNone(select.current_option)
                await select.async_will_remove_from_hass()
        client.rpc.assert_not_awaited()

    async def test_live_report_overrides_restore_and_reconnect_keeps_without_sending(
        self,
    ):
        entry, coordinator, client = fixture()
        select = EufySdkLensZoomSelect(coordinator, "sibling")
        hass = select.hass = HomeAssistant(ROOT)
        select.entity_id = ENTITY_ID
        data = hass.data[DATA_RESTORE_STATE] = RestoreStateData(hass)
        data.last_states[ENTITY_ID] = StoredState(
            State(ENTITY_ID, "2x"), None, dt_util.utcnow()
        )
        report = {"event": "lensZoomChanged", "deviceSn": "sibling", "level": 3}
        hello = {"event": "hello"}

        with patch.object(select, "async_write_ha_state") as write:
            await select.async_added_to_hass()
            self.assertEqual(select.current_option, "2x")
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
            self.assertEqual(select.current_option, "3x")
            write.assert_not_called()

            coordinator.last_update_success = False
            select._handle_coordinator_update()  # noqa: SLF001
            self.assertFalse(select.available)
            self.assertEqual(select.current_option, "3x")

            # A report while unavailable is ignored; the kept level returns with
            # availability.
            low = {"event": "lensZoomChanged", "deviceSn": "sibling", "level": 1}
            async_dispatch_bridge_event(hass, low, entry_id=entry.entry_id)
            await hass.async_block_till_done()
            coordinator.last_update_success = True
            select._handle_coordinator_update()  # noqa: SLF001
            self.assertTrue(select.available)
            self.assertEqual(select.current_option, "3x")

            async_dispatch_bridge_event(hass, low, entry_id=entry.entry_id)
            await hass.async_block_till_done()
            self.assertEqual(select.current_option, "1x")
            client.rpc.assert_not_awaited()

"""Reviewed visibility, compatible reads and bounded volume controls."""

# ruff: noqa: ANN201, D101, D102, INP001, PT009, PT027
import unittest
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from custom_components.eufy_sdk.audit_visibility import (
    _APP_CONTROL_ABSENCES,
    APP_CONTROL_MARKER,
    MARKER,
    SOUND_SUPPORT_MARKER,
    app_control_hidden_default,
    async_migrate_audit_visibility,
    async_release_audit_hides,
    hidden_default,
    register_audit_release_service,
)
from custom_components.eufy_sdk.binary_sensor import EufySdkBinarySensor
from custom_components.eufy_sdk.button import EufyRefreshEventButton
from custom_components.eufy_sdk.const import PROPERTY_PRESENTATION_MARKER
from custom_components.eufy_sdk.entity import EufySdkPropertyEntity
from custom_components.eufy_sdk.manifest_reads import normalize_properties
from custom_components.eufy_sdk.number import EufySdkNumber
from custom_components.eufy_sdk.property_entities import (
    _presentation_decisions,
    async_reconcile_property_entities,
)
from custom_components.eufy_sdk.select import EufySdkSelect
from custom_components.eufy_sdk.sensor import EufySdkPropertySensor, _is_sensor
from custom_components.eufy_sdk.switch import EufySdkSwitch
from tests.test_property_entities import Entry, Registry


class AuditVisibilityTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.hass = Mock(data={})
        self.coordinator = SimpleNamespace(
            data={
                "camera": {
                    "model": "T8425",
                    "stationSn": "station",
                    "state": {"soundDetection": False, "soundDetectionSensitivity": 3},
                },
                "station": {"model": "T9000", "state": {}},
            }
        )
        self.entry = SimpleNamespace(
            entry_id="synthetic-entry",
            async_on_unload=Mock(),
            runtime_data=SimpleNamespace(
                coordinator=self.coordinator,
                properties={
                    "camera": [
                        {"name": name}
                        for name in (
                            "soundDetection",
                            "soundDetectionSensitivity",
                            "soundDetectionType",
                            "recordingMode",
                            "powerSource",
                            "motionLightMode",
                        )
                    ],
                    "station": [
                        {"name": name}
                        for name in ("armingMode", "hubAlarmTone", "powerSource")
                    ],
                },
            ),
        )

    def registry_scope(self, entries: list[Entry]):
        registry = Registry(entries)
        stack = ExitStack()
        stack.enter_context(patch.object(er, "async_get", return_value=registry))
        stack.enter_context(
            patch.object(
                er,
                "async_entries_for_config_entry",
                side_effect=lambda reg, entry_id: [
                    e for e in reg.entities.values() if e.config_entry_id == entry_id
                ],
            )
        )
        self.addCleanup(stack.close)
        return registry

    def test_app_control_absences_match_only_approved_model_domains_and_keys(self):
        recording = {
            ("sensor", "recordDuration"),
            ("sensor", "recordInterval"),
            ("sensor", "workingMode"),
            ("switch", "recordAutoStop"),
        }
        flip = {("switch", "imageFlipped")}
        approvals = {
            "T8416": recording,
            "T8425": recording,
            "T8426": recording,
            "T8134": flip,
            "T8170": flip,
            "T8214": flip,
        }
        self.assertEqual(
            {
                model: {
                    (domain, key) for domain, keys in domains.items() for key in keys
                }
                for model, domains in _APP_CONTROL_ABSENCES.items()
            },
            approvals,
        )
        # Later manifest ordering and additional property keys add no approvals.
        manifest = [
            *sorted(recording | flip),
            ("switch", "recordAutoStart"),
            ("sensor", "record_duration"),
            ("number", "recordDuration"),
            ("switch", "workingMode"),
        ]
        for model in (*approvals, "T8171", "T8214C", "T8425-family", "t8425", None):
            self.coordinator.data["camera"]["model"] = model
            for props in (manifest, reversed(manifest)):
                actual = {
                    (domain, name)
                    for domain, name in props
                    if hidden_default(
                        self.coordinator, "camera", name, {"name": name}, domain=domain
                    )
                }
                self.assertEqual(actual, approvals.get(model, set()), model)

    def test_app_control_absences_require_complete_topology(self):
        camera = self.coordinator.data["camera"]
        station = self.coordinator.data["station"]
        for parent in (
            {},
            {"model": "T8030"},
            {"model": "T9000-family"},
            {"model": "T9000", "error": "unavailable"},
        ):
            with self.subTest(parent=parent):
                self.coordinator.data["station"] = parent
                self.assertFalse(
                    hidden_default(
                        self.coordinator, "camera", "recordDuration", domain="sensor"
                    )
                )
        self.coordinator.data["station"] = station
        for parent in (None, "unknown", "camera"):
            camera["stationSn"] = parent
            self.assertFalse(
                hidden_default(
                    self.coordinator, "camera", "recordDuration", domain="sensor"
                )
            )
        camera.update(stationSn="station", error="unavailable")
        self.assertFalse(
            hidden_default(
                self.coordinator, "camera", "recordDuration", domain="sensor"
            )
        )

    def test_app_control_absences_enforce_protected_surfaces_before_lookup(self):
        protected = {
            "alarm_control_panel": ["panel"],
            "camera": ["live"],
            "light": ["wrapper"],
            "siren": ["siren"],
            "button": ["reboot"],
            "sensor": [
                "current_mode",
                "stream_url",
                "connectivity_status",
                "wifiRssi",
                "firmware_version",
                "batteryHealth",
                "solarPanelConnected",
                "storage_total_bytes",
                "last_person",
            ],
            "switch": [
                "armingMode",
                "hubAlarmTone",
                "enabled",
                "camera_on_off",
                "privacy_cloud",
                "light",
                "spotlightEnabled",
                "brightness",
                "nightVision",
                "lightSchedule",
                "motionLightEnabled",
                "motionLightBrightness",
                "motionLightDuration",
                "motionLightMode",
                "motionLightActivation",
                "motionLightTimer",
                "motionDetection",
                "detection_event",
                "rtspStream",
                "highCompressionEncoding",
                "antiTheftDetection",
                "command_health",
            ],
        }
        with patch.dict(_APP_CONTROL_ABSENCES, {"T8425": protected}):
            for domain, keys in protected.items():
                for key in keys:
                    with self.subTest(domain=domain, key=key):
                        self.assertFalse(
                            app_control_hidden_default(
                                self.coordinator, "camera", domain, key
                            )
                        )

    def test_app_control_migration_ignores_existing_hides_and_disabled_rows(self):
        rows = [
            Entry(
                entity_id="sensor.renamed",
                unique_id="camera_recordDuration",
                options={"eufy_sdk": {"other": True}},
            ),
            Entry(
                entity_id="sensor.user",
                unique_id="camera_recordInterval",
                hidden_by=er.RegistryEntryHider.USER,
            ),
            Entry(
                entity_id="sensor.integration",
                unique_id="camera_workingMode",
                hidden_by=er.RegistryEntryHider.INTEGRATION,
            ),
            Entry(
                entity_id="switch.disabled",
                domain="switch",
                unique_id="camera_recordAutoStop",
                disabled_by=er.RegistryEntryDisabler.USER,
            ),
            Entry(
                entity_id="number.legacy",
                domain="number",
                unique_id="camera_recordDuration",
            ),
        ]
        registry = self.registry_scope(rows)
        async_migrate_audit_visibility(self.hass, self.entry)
        current = registry.async_get("sensor.renamed")
        self.assertEqual(current.hidden_by, er.RegistryEntryHider.INTEGRATION)
        self.assertIsNone(current.disabled_by)
        self.assertEqual(
            current.options["eufy_sdk"],
            {"other": True, APP_CONTROL_MARKER: {"version": 1, "owned": True}},
        )
        registry.async_update_entity("sensor.renamed", hidden_by=None)
        async_migrate_audit_visibility(self.hass, self.entry)
        self.assertIsNone(registry.async_get("sensor.renamed").hidden_by)
        not_owned = {APP_CONTROL_MARKER: {"version": 1, "owned": False}}
        for entity_id in ("sensor.user", "sensor.integration", "switch.disabled"):
            with self.subTest(entity_id=entity_id):
                self.assertEqual(
                    registry.async_get(entity_id).options["eufy_sdk"], not_owned
                )
        self.assertEqual(registry.async_get("sensor.user").hidden_by, rows[1].hidden_by)
        self.assertEqual(
            registry.async_get("switch.disabled").disabled_by, rows[3].disabled_by
        )
        self.assertEqual(registry.async_get("number.legacy").options, {})
        # A later user unhide or enable of a skipped row is never reversed.
        registry.async_update_entity("sensor.user", hidden_by=None)
        registry.async_update_entity("sensor.integration", hidden_by=None)
        registry.async_update_entity("switch.disabled", disabled_by=None)
        async_migrate_audit_visibility(self.hass, self.entry)
        for entity_id in ("sensor.user", "sensor.integration", "switch.disabled"):
            with self.subTest(entity_id=entity_id, after="unhide"):
                self.assertIsNone(registry.async_get(entity_id).hidden_by)
        async_release_audit_hides(
            self.hass, self.entry.entry_id, app_control_absences_only=True
        )
        for entity_id in ("sensor.user", "sensor.integration", "switch.disabled"):
            with self.subTest(entity_id=entity_id, after="release"):
                self.assertIsNone(registry.async_get(entity_id).hidden_by)
                self.assertEqual(
                    registry.async_get(entity_id).options["eufy_sdk"], not_owned
                )

    def test_once_only_respects_user_hide_and_later_unhide(self):
        rows = [
            Entry(
                entity_id=f"select.{label}",
                domain="select",
                unique_id="camera_recordingMode",
                hidden_by=hidden,
            )
            for label, hidden in (
                ("visible", None),
                ("user", er.RegistryEntryHider.USER),
                ("other", er.RegistryEntryHider.INTEGRATION),
            )
        ]
        registry = self.registry_scope(rows)
        async_migrate_audit_visibility(self.hass, self.entry)
        self.assertEqual(
            registry.async_get("select.visible").hidden_by,
            er.RegistryEntryHider.INTEGRATION,
        )
        self.assertEqual(
            registry.async_get("select.user").hidden_by, er.RegistryEntryHider.USER
        )
        self.assertTrue(
            registry.async_get("select.other").options["eufy_sdk"][MARKER]["owned"]
        )
        registry.async_update_entity("select.visible", hidden_by=None)
        async_migrate_audit_visibility(self.hass, self.entry)
        self.assertIsNone(registry.async_get("select.visible").hidden_by)
        async_release_audit_hides(self.hass, self.entry.entry_id)
        async_migrate_audit_visibility(self.hass, self.entry)
        self.assertIsNone(registry.async_get("select.visible").hidden_by)
        self.assertEqual(
            registry.async_get("select.user").hidden_by, er.RegistryEntryHider.USER
        )
        self.assertIsNone(registry.async_get("select.other").hidden_by)

    def test_any_previous_audit_marker_keeps_the_full_row_unchanged(self):
        for model in ("T8416", "T8425"):
            self.coordinator.data["camera"]["model"] = model
            rows = [
                Entry(
                    entity_id=f"switch.marked_{index}",
                    domain="switch",
                    unique_id="camera_soundDetection",
                    hidden_by=hide,
                    disabled_by=disable,
                    options={"eufy_sdk": {marker: decision}},
                )
                for index, (marker, decision, hide, disable) in enumerate(
                    (
                        (
                            MARKER,
                            {"version": 1, "owned": True},
                            er.RegistryEntryHider.INTEGRATION,
                            er.RegistryEntryDisabler.USER,
                        ),
                        (MARKER, {"version": 1, "owned": False}, None, None),
                        (
                            SOUND_SUPPORT_MARKER,
                            {"version": 1, "owned": True, "owned_disabled": True},
                            er.RegistryEntryHider.INTEGRATION,
                            er.RegistryEntryDisabler.INTEGRATION,
                        ),
                        (
                            APP_CONTROL_MARKER,
                            {"version": 1, "owned": False, "released": True},
                            None,
                            None,
                        ),
                    )
                )
            ]
            registry = self.registry_scope(rows)
            for _ in range(2):
                async_migrate_audit_visibility(self.hass, self.entry)
                self.assertEqual(list(registry.entities.values()), rows)

    def test_solar_charging_hidden_unless_solar_powered(self):
        solar = {"name": "solarPanelConnected"}
        power = {"name": "powerSource"}
        self.coordinator.data.update(
            {
                "panel": {"model": "T8170", "state": {"powerSource": 1}},
                "labelled": {
                    "model": "T8171",
                    "state": {"powerSource": "External Solar Panel"},
                },
                "battery": {"model": "T8134", "state": {"powerSource": 0}},
                "pending": {"model": "T8170", "state": {}},
                "hub": {"model": "T9000", "state": {}},
                "homebase": {"model": "T9000", "state": {}},
            }
        )
        self.entry.runtime_data.properties = {
            "panel": [solar, power],
            "labelled": [solar, power],
            "battery": [solar, power],
            "pending": [solar, power],
            "hub": [solar],
            "homebase": [solar, power],
            "user": [solar, power],
        }
        self.coordinator.data["user"] = {
            "model": "T8134",
            "state": {"powerSource": "0"},
        }
        registry = self.registry_scope(
            [
                Entry(
                    entity_id=f"binary_sensor.{sn}",
                    domain="binary_sensor",
                    unique_id=f"{sn}_solarPanelConnected",
                    hidden_by=er.RegistryEntryHider.USER if sn == "user" else None,
                )
                for sn in (
                    "panel",
                    "labelled",
                    "battery",
                    "pending",
                    "hub",
                    "homebase",
                    "user",
                )
            ]
        )
        async_migrate_audit_visibility(self.hass, self.entry)
        hidden = {
            sn: registry.async_get(f"binary_sensor.{sn}").hidden_by
            for sn in (
                "panel",
                "labelled",
                "battery",
                "pending",
                "hub",
                "homebase",
                "user",
            )
        }
        self.assertIsNone(hidden["panel"])
        self.assertIsNone(hidden["labelled"])
        self.assertEqual(hidden["battery"], er.RegistryEntryHider.INTEGRATION)
        self.assertEqual(hidden["hub"], er.RegistryEntryHider.INTEGRATION)
        self.assertEqual(hidden["homebase"], er.RegistryEntryHider.INTEGRATION)
        self.assertEqual(hidden["user"], er.RegistryEntryHider.USER)
        # Unknown power source: no decision yet, so a later startup can still decide.
        self.assertIsNone(hidden["pending"])
        self.assertNotIn(
            MARKER,
            registry.async_get("binary_sensor.pending").options.get("eufy_sdk", {}),
        )
        # Once decided, a user unhide sticks.
        registry.async_update_entity("binary_sensor.battery", hidden_by=None)
        async_migrate_audit_visibility(self.hass, self.entry)
        self.assertIsNone(registry.async_get("binary_sensor.battery").hidden_by)

    def test_sensor_and_unrelated_platforms_are_never_hidden(self):
        registry = self.registry_scope(
            [
                Entry(unique_id="camera_soundDetectionType"),
                Entry(
                    entity_id="switch.other",
                    domain="switch",
                    unique_id="camera_soundDetection",
                    platform="other",
                ),
            ]
        )
        async_migrate_audit_visibility(self.hass, self.entry)
        self.assertTrue(
            all(
                row.hidden_by is None and row.options == {}
                for row in registry.entities.values()
            )
        )

    def test_duration_number_migration_preserves_identity_and_user_choices(self):
        self.entry.runtime_data.properties["camera"].append(
            {"name": "motionLightDuration"}
        )
        rows = [
            Entry(
                entity_id="number.renamed_timer",
                domain="number",
                unique_id="camera_motionLightDuration",
                disabled_by=er.RegistryEntryDisabler.USER,
                options={"other": {"keep": True}},
            ),
            Entry(
                entity_id="select.motion_light_timer",
                domain="select",
                unique_id="camera_motionLightTimer",
            ),
        ]
        registry = self.registry_scope(rows)
        async_migrate_audit_visibility(self.hass, self.entry)
        number = registry.async_get(rows[0].entity_id)
        self.assertEqual(number.unique_id, rows[0].unique_id)
        self.assertEqual(number.hidden_by, er.RegistryEntryHider.INTEGRATION)
        self.assertEqual(number.disabled_by, rows[0].disabled_by)
        self.assertEqual(number.options["other"], {"keep": True})
        self.assertTrue(number.options["eufy_sdk"][MARKER]["owned"])
        self.assertEqual(registry.async_get(rows[1].entity_id), rows[1])
        registry.async_update_entity(rows[0].entity_id, hidden_by=None)
        async_migrate_audit_visibility(self.hass, self.entry)
        self.assertIsNone(registry.async_get(rows[0].entity_id).hidden_by)
        async_release_audit_hides(self.hass, self.entry.entry_id)
        self.assertIsNone(registry.async_get(rows[0].entity_id).hidden_by)

    def test_sound_support_uses_model_even_when_state_is_unknown(self):
        rows = [
            Entry(
                entity_id=f"{domain}.{name}", domain=domain, unique_id=f"camera_{name}"
            )
            for domain, name in (
                ("switch", "soundDetection"),
                ("number", "soundDetectionSensitivity"),
                ("select", "soundDetectionType"),
            )
        ]
        registry = self.registry_scope(rows)
        for model in ("T8134", "T8214", "T8170", "T8171", "T8425", "T8426", "T8416"):
            for state in (
                {},
                {"soundDetection": False, "soundDetectionSensitivity": 3},
            ):
                with self.subTest(model=model, state=state):
                    registry.entities = {row.entity_id: row for row in rows}
                    self.coordinator.data["camera"].update(model=model, state=state)
                    async_migrate_audit_visibility(self.hass, self.entry)
                    for row in registry.entities.values():
                        self.assertIsNone(row.disabled_by)
                        sound_type = row.domain == "select"
                        hide = sound_type or model != "T8416"
                        marker = MARKER if sound_type else SOUND_SUPPORT_MARKER
                        self.assertEqual(
                            row.hidden_by,
                            er.RegistryEntryHider.INTEGRATION if hide else None,
                        )
                        self.assertEqual(row.options["eufy_sdk"][marker]["owned"], hide)

    def test_sound_support_waits_for_a_known_model(self):
        rows = [
            Entry(
                entity_id=f"{domain}.{name}", domain=domain, unique_id=f"camera_{name}"
            )
            for domain, name in (
                ("switch", "soundDetection"),
                ("number", "soundDetectionSensitivity"),
            )
        ]
        registry = self.registry_scope(rows)
        for model in (None, "", "  "):
            with self.subTest(model=model):
                self.coordinator.data["camera"]["model"] = model
                self.assertFalse(
                    hidden_default(self.coordinator, "camera", "soundDetection")
                )
                async_migrate_audit_visibility(self.hass, self.entry)
                self.assertEqual(list(registry.entities.values()), rows)
        for model in ("T8416-variant", "T8426"):
            with self.subTest(model=model):
                registry.entities = {row.entity_id: row for row in rows}
                self.coordinator.data["camera"]["model"] = model
                async_migrate_audit_visibility(self.hass, self.entry)
                hide = model == "T8426"
                for row in registry.entities.values():
                    self.assertIsNone(row.disabled_by)
                    self.assertEqual(
                        row.hidden_by,
                        er.RegistryEntryHider.INTEGRATION if hide else None,
                    )
                    self.assertEqual(
                        row.options["eufy_sdk"][SOUND_SUPPORT_MARKER]["owned"], hide
                    )

    async def test_admin_release_stays_final_when_a_deferred_model_becomes_known(self):
        self.hass.auth.async_get_user = AsyncMock(
            return_value=SimpleNamespace(is_admin=True)
        )
        self.hass.async_run_hass_job = lambda job, call: job.target(call)
        row = Entry(
            entity_id="switch.sound_detection",
            domain="switch",
            unique_id="camera_soundDetection",
        )
        registry = self.registry_scope([row])
        for model_at_release in ("T8426", None):
            with self.subTest(model_at_release=model_at_release):
                registry.entities = {row.entity_id: row}
                self.coordinator.data["camera"]["model"] = None
                async_reconcile_property_entities(self.hass, self.entry)
                self.assertEqual(registry.async_get(row.entity_id), row)

                self.coordinator.data["camera"]["model"] = model_at_release
                register_audit_release_service(self.hass, self.entry)
                handler = self.hass.services.async_register.call_args.args[2]
                await handler(
                    SimpleNamespace(
                        data={"entry_id": self.entry.entry_id},
                        context=SimpleNamespace(user_id=True),
                    )
                )
                released = registry.async_get(row.entity_id)
                self.assertIsNone(released.hidden_by)
                self.assertIsNone(released.disabled_by)
                self.assertEqual(
                    released.options["eufy_sdk"][SOUND_SUPPORT_MARKER],
                    {"version": 1, "owned": False, "released": True},
                )

                self.coordinator.data["camera"]["model"] = "T8426"
                for cleanup in self.entry.async_on_unload.call_args_list:
                    cleanup.args[0]()
                self.entry.async_on_unload.reset_mock()
                for _ in range(2):
                    async_reconcile_property_entities(self.hass, self.entry)
                    self.assertEqual(registry.async_get(row.entity_id), released)
                for cleanup in self.entry.async_on_unload.call_args_list:
                    cleanup.args[0]()
                self.entry.async_on_unload.reset_mock()

    async def test_admin_release_marks_candidates_without_model_or_manifest(self):
        self.hass.auth.async_get_user = AsyncMock(
            return_value=SimpleNamespace(is_admin=True)
        )
        self.hass.async_run_hass_job = lambda job, call: job.target(call)
        self.coordinator.data["doorbell"] = {
            "model": "T8214",
            "stationSn": "station",
        }
        properties = self.entry.runtime_data.properties
        properties["camera"].extend(
            {"name": name} for name in ("motionLightDuration", "solarPanelConnected")
        )
        properties["doorbell"] = [{"name": "imageFlipped"}]
        candidates = {
            ("switch", "doorbell_imageFlipped"): APP_CONTROL_MARKER,
            ("sensor", "camera_recordDuration"): APP_CONTROL_MARKER,
            ("number", "camera_motionLightDuration"): MARKER,
            ("select", "camera_recordingMode"): MARKER,
            ("button", "camera_refresh_last_event"): MARKER,
            ("binary_sensor", "camera_solarPanelConnected"): MARKER,
            ("switch", "camera_soundDetection"): SOUND_SUPPORT_MARKER,
        }
        other_rows = [("switch", f"camera{index}_light") for index in range(4)] + [
            ("camera", "camera_recordingMode"),
            ("sensor", "camera_refresh_last_event"),
            ("switch", "camera_refresh_last_event"),
            ("switch", "camera_statusLed"),
        ]
        rows = [
            Entry(
                entity_id=f"{domain}.{unique_id}",
                domain=domain,
                unique_id=unique_id,
            )
            for domain, unique_id in (*candidates, *other_rows)
        ]
        rows.extend(
            (
                Entry(
                    entity_id="sensor.presentation_owned",
                    unique_id="camera_recordInterval",
                    disabled_by=er.RegistryEntryDisabler.INTEGRATION,
                    options={
                        "eufy_sdk": {
                            PROPERTY_PRESENTATION_MARKER: {"owned_disabled": True}
                        }
                    },
                ),
                Entry(
                    entity_id="sensor.protected",
                    unique_id="camera_workingMode",
                    disabled_by=er.RegistryEntryDisabler.USER,
                    hidden_by=er.RegistryEntryHider.INTEGRATION,
                ),
                Entry(
                    entity_id="select.user_hidden",
                    domain="select",
                    unique_id="camera_powerSource",
                    hidden_by=er.RegistryEntryHider.USER,
                ),
            )
        )
        registry = self.registry_scope(rows)
        register_audit_release_service(self.hass, self.entry)
        handler = self.hass.services.async_register.call_args.args[2]
        for missing_model, app_only in (
            (True, False),
            (False, False),
            (True, True),
            (False, True),
        ):
            with self.subTest(missing_model=missing_model, app_only=app_only):
                registry.entities = {row.entity_id: row for row in rows}
                self.coordinator.data["camera"]["model"] = (
                    None if missing_model else "T8425"
                )
                self.coordinator.data["doorbell"]["model"] = (
                    None if missing_model else "T8214"
                )
                self.entry.runtime_data.properties = properties if missing_model else {}
                await handler(
                    SimpleNamespace(
                        data={
                            "entry_id": self.entry.entry_id,
                            "app_control_absences_only": app_only,
                        },
                        context=SimpleNamespace(user_id=True),
                    )
                )
                expected_released = dict(candidates)
                expected_released[("select", "camera_powerSource")] = MARKER
                released = dict(registry.entities)
                for row in rows:
                    actual = released[row.entity_id]
                    marker = expected_released.get((row.domain, row.unique_id))
                    if marker is None or (app_only and marker != APP_CONTROL_MARKER):
                        self.assertEqual(actual, row)
                        continue
                    self.assertEqual(actual.hidden_by, row.hidden_by)
                    self.assertEqual(actual.disabled_by, row.disabled_by)
                    self.assertEqual(
                        actual.options["eufy_sdk"][marker],
                        {"version": 1, "owned": False, "released": True},
                    )

                self.coordinator.data["camera"]["model"] = "T8425"
                self.coordinator.data["doorbell"]["model"] = "T8214"
                self.entry.runtime_data.properties = properties
                for _ in range(2):
                    async_reconcile_property_entities(self.hass, self.entry)
                    for row in released.values():
                        if not app_only or APP_CONTROL_MARKER in row.options.get(
                            "eufy_sdk", {}
                        ):
                            self.assertEqual(
                                registry.async_get(row.entity_id), row, row.entity_id
                            )

    def test_curated_absences_default_disabled_at_registration(self):
        for model, domains in _APP_CONTROL_ABSENCES.items():
            self.coordinator.data["camera"]["model"] = model
            for domain, keys in domains.items():
                for key in keys:
                    with self.subTest(model=model, domain=domain, key=key):
                        if domain == "sensor":
                            entity = EufySdkPropertySensor(
                                self.coordinator,
                                "camera",
                                {"name": key, "type": "number"},
                            )
                        else:
                            entity = EufySdkSwitch(
                                self.coordinator,
                                "camera",
                                {"name": key, "type": "bool", "writable": True},
                            )
                        self.assertFalse(entity.entity_registry_enabled_default)
                        self.assertFalse(entity.entity_registry_visible_default)

    def test_reviewed_station_and_camera_controls_default_disabled(self):
        for device, name in (
            ("camera", "recordingMode"),
            ("camera", "powerSource"),
            ("station", "powerSource"),
            ("station", "hubAlarmTone"),
        ):
            with self.subTest(device=device, name=name):
                entity = EufySdkSelect(
                    self.coordinator,
                    device,
                    {
                        "name": name,
                        "type": "enum",
                        "writable": True,
                        "enumValues": {"0": "Default"},
                    },
                )
                self.assertFalse(entity.entity_registry_enabled_default)
        button = EufyRefreshEventButton(self.coordinator, "camera")
        self.assertFalse(button.entity_registry_enabled_default)

    def test_solar_charging_defaults_follow_power_source(self):
        solar = {"name": "solarPanelConnected", "type": "bool"}
        power = {"name": "powerSource"}
        for model, state, specs, enabled in (
            ("T8170", {"powerSource": 1}, [solar, power], True),
            ("T8171", {"powerSource": "External Solar Panel"}, [solar, power], True),
            ("T8134", {"powerSource": 0}, [solar, power], False),
            ("T8170", {}, [solar, power], True),
            ("T9000", {}, [solar], False),
            ("T9000", {}, [solar, power], False),
        ):
            with self.subTest(model=model, state=state, specs=specs):
                self.coordinator.data["camera"].update(model=model, state=state)
                entity = EufySdkBinarySensor(
                    self.coordinator, "camera", solar, device_specs=specs
                )
                self.assertEqual(entity.entity_registry_enabled_default, enabled)
                self.assertEqual(entity.entity_registry_visible_default, enabled)

    def test_new_read_entities_keep_visibility(self):
        for spec in (
            {"name": "powerSource", "type": "number"},
            {"name": "soundDetection", "type": "bool"},
        ):
            entity = EufySdkPropertyEntity(self.coordinator, "camera", spec)
            self.assertTrue(entity.entity_registry_visible_default)
            self.assertTrue(entity.entity_registry_enabled_default)

    def test_sound_defaults_use_model_even_when_state_is_unknown(self):
        for model in (
            "T8134",
            "T8214",
            "T8170",
            "T8171",
            "T8425",
            "T8426",
            "T8416",
            "T8416-variant",
            None,
            "",
            "  ",
        ):
            for state in (
                {},
                {"soundDetection": False, "soundDetectionSensitivity": 3},
            ):
                self.coordinator.data["camera"].update(model=model, state=state)
                for entity_type, spec in (
                    (EufySdkSwitch, {"name": "soundDetection", "type": "bool"}),
                    (
                        EufySdkNumber,
                        {
                            "name": "soundDetectionSensitivity",
                            "type": "number",
                            "kind": "scalar",
                        },
                    ),
                    (
                        EufySdkSelect,
                        {
                            "name": "soundDetectionType",
                            "type": "enum",
                            "enumValues": {"0": "Default"},
                        },
                    ),
                ):
                    with self.subTest(model=model, state=state, property=spec["name"]):
                        sound_type = spec["name"] == "soundDetectionType"
                        enabled = not sound_type and (
                            not model or not model.strip() or model.startswith("T8416")
                        )
                        marker = MARKER if sound_type else SOUND_SUPPORT_MARKER
                        entity = entity_type(
                            self.coordinator, "camera", {**spec, "writable": True}
                        )
                        self.assertEqual(
                            entity.entity_registry_visible_default, enabled
                        )
                        self.assertEqual(
                            entity.entity_registry_enabled_default, enabled
                        )
                        initial = (entity.get_initial_entity_options() or {}).get(
                            "eufy_sdk", {}
                        )
                        self.assertEqual(
                            initial.get(marker),
                            None
                            if enabled
                            else {"version": 1, "owned": True, "owned_disabled": True},
                        )

    def test_t8416_sound_type_preserves_user_changes(self):
        self.coordinator.data["camera"]["model"] = "T8416"
        rows = [
            Entry(
                entity_id=f"select.{label}",
                domain="select",
                unique_id="camera_soundDetectionType",
                hidden_by=hide,
                disabled_by=disable,
                options=options,
            )
            for label, hide, disable, options in (
                ("user_hidden", er.RegistryEntryHider.USER, None, {}),
                ("user_disabled", None, er.RegistryEntryDisabler.USER, {}),
                ("user_unhidden", None, None, {"eufy_sdk": {MARKER: {"owned": True}}}),
            )
        ]
        registry = self.registry_scope(rows)
        async_migrate_audit_visibility(self.hass, self.entry)
        for original in rows[:2]:
            row = registry.async_get(original.entity_id)
            self.assertEqual(row.hidden_by, original.hidden_by)
            self.assertEqual(row.disabled_by, original.disabled_by)
            self.assertEqual(
                row.options["eufy_sdk"][MARKER], {"version": 1, "owned": False}
            )
            registry.async_update_entity(
                original.entity_id, hidden_by=None, disabled_by=None
            )
        unhidden = dict(registry.entities)
        for _ in range(2):
            async_migrate_audit_visibility(self.hass, self.entry)
            self.assertEqual(registry.entities, unhidden)

    def test_station_model_prefix_matches_attached_policy(self):
        self.coordinator.data["station"]["model"] = "T9000-family"
        self.assertTrue(hidden_default(self.coordinator, "station", "powerSource"))
        self.assertTrue(hidden_default(self.coordinator, "camera", "powerSource"))
        self.assertFalse(hidden_default(self.coordinator, "station", "armingMode"))
        self.coordinator.data["station"]["model"] = "T8030"
        self.assertFalse(hidden_default(self.coordinator, "camera", "powerSource"))

    def test_release_only_owns_the_marked_registry_flags(self):
        integration_hide = er.RegistryEntryHider.INTEGRATION
        integration_disable = er.RegistryEntryDisabler.INTEGRATION
        user_hide = er.RegistryEntryHider.USER
        user_disable = er.RegistryEntryDisabler.USER
        new = {"version": 1, "owned": True, "owned_disabled": True}
        legacy = {"version": 1, "owned": True}
        rows = [
            Entry(
                entity_id=f"switch.{label}",
                domain="switch",
                unique_id="camera_soundDetection",
                hidden_by=hide,
                disabled_by=disable,
                options={
                    "eufy_sdk": {SOUND_SUPPORT_MARKER: marker},
                    "other": {"keep": True},
                },
                platform=platform,
            )
            for label, hide, disable, marker, platform in (
                ("default", integration_hide, integration_disable, new, "eufy_sdk"),
                ("legacy", integration_hide, integration_disable, legacy, "eufy_sdk"),
                ("manual_disable", integration_hide, user_disable, new, "eufy_sdk"),
                ("manual_hide", user_hide, integration_disable, new, "eufy_sdk"),
                (
                    "unowned",
                    integration_hide,
                    integration_disable,
                    {"owned": False},
                    "eufy_sdk",
                ),
                ("other_platform", integration_hide, integration_disable, new, "other"),
            )
        ]
        registry = self.registry_scope(rows)
        async_release_audit_hides(
            self.hass, self.entry.entry_id, app_control_absences_only=True
        )
        self.assertEqual(list(registry.entities.values()), rows)
        for _ in range(2):
            async_release_audit_hides(self.hass, self.entry.entry_id)
        for original, (hide, disable) in zip(
            rows[:4],
            (
                (None, None),
                (None, integration_disable),
                (None, user_disable),
                (user_hide, None),
            ),
            strict=True,
        ):
            with self.subTest(entity_id=original.entity_id):
                row = registry.async_get(original.entity_id)
                self.assertEqual((row.hidden_by, row.disabled_by), (hide, disable))
                self.assertEqual(row.options["other"], {"keep": True})
                self.assertTrue(
                    row.options["eufy_sdk"][SOUND_SUPPORT_MARKER]["released"]
                )
        self.assertEqual(list(registry.entities.values())[4:], rows[4:])


class VolumeTests(unittest.IsolatedAsyncioTestCase):
    async def test_numbers_keep_property_identity_and_percent_bounds(self):
        for name in ("ringtoneVolume", "promptVolume"):
            coordinator = Mock(data={"camera": {"state": {name: 50}}})
            spec = {
                "name": name,
                "type": "number",
                "kind": "percent",
                "unit": "%",
                "writable": True,
                "min": 0,
                "max": 100,
                "step": 1,
                "writeOnly": name == "promptVolume",
            }
            spec = normalize_properties(
                {"properties": [spec], "decodedProperties": {"details": []}}
            )[0]
            number = EufySdkNumber(coordinator, "camera", spec)
            number.write = AsyncMock()
            self.assertEqual(number.unique_id, f"camera_{name}")
            self.assertEqual(
                (number.native_min_value, number.native_max_value), (0, 100)
            )
            await number.async_set_native_value(75)
            number.write.assert_awaited_once_with(75)
            if name == "ringtoneVolume":
                self.assertTrue(_is_sensor(spec, t9000=True))
                self.assertFalse(_is_sensor(spec))
                entry = SimpleNamespace(
                    runtime_data=SimpleNamespace(
                        coordinator=SimpleNamespace(
                            data={
                                "camera": {"stationSn": "station"},
                                "station": {"model": "T9000"},
                            }
                        ),
                        properties={"camera": [spec]},
                    )
                )
                self.assertFalse(
                    _presentation_decisions(entry)[("sensor", "camera_ringtoneVolume")]
                )

    async def test_write_only_number_yields_held_value_to_newer_report(self):
        spec = {
            "name": "promptVolume",
            "type": "number",
            "kind": "percent",
            "writable": True,
            "writeOnly": True,
            "min": 0,
            "max": 100,
            "step": 1,
        }
        for later, shown in ((5, 30), (None, 30), (30, 30), (50, 50)):
            with self.subTest(later=later):
                device = {"state": {"promptVolume": 5}}
                number = EufySdkNumber(Mock(data={"hb": device}), "hb", spec)
                number.async_write_ha_state = Mock()

                async def held(value: int, number: EufySdkNumber = number) -> None:
                    number._assumed_value = value  # noqa: SLF001

                with patch.object(EufySdkPropertyEntity, "write", side_effect=held):
                    await number.write(30)
                self.assertEqual(number.native_value, 30)
                device["state"]["promptVolume"] = later
                with patch.object(CoordinatorEntity, "_handle_coordinator_update"):
                    number._handle_coordinator_update()  # noqa: SLF001
                self.assertEqual(number.native_value, shown)

    def test_current_report_is_never_excluded_by_new_range(self):
        coordinator = Mock(data={"camera": {"state": {"motionLightDuration": 1200}}})
        number = EufySdkNumber(
            coordinator,
            "camera",
            {
                "name": "motionLightDuration",
                "type": "number",
                "kind": "seconds",
                "min": 30,
                "max": 900,
            },
        )
        self.assertEqual((number.native_min_value, number.native_max_value), (30, 1200))

    async def test_display_widening_does_not_widen_write_bounds_or_shift_steps(self):
        for current in (1200, 15):
            number = EufySdkNumber(
                Mock(data={"camera": {"state": {"motionLightDuration": current}}}),
                "camera",
                {
                    "name": "motionLightDuration",
                    "type": "number",
                    "kind": "seconds",
                    "min": 30,
                    "max": 900,
                    "step": 30,
                },
            )
            number.write = AsyncMock()
            self.assertEqual(number.native_value, current)
            for invalid in (15, 1200, 45):
                with self.assertRaisesRegex(
                    HomeAssistantError, "permitted (range|step)"
                ):
                    await number.async_set_native_value(invalid)
            number.write.assert_not_awaited()
            await number.async_set_native_value(60)
            number.write.assert_awaited_once_with(60)

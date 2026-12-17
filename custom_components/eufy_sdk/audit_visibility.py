"""Apply registration defaults and once-only visibility to reviewed controls."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.service import async_register_admin_service

from .const import DOMAIN, PROPERTY_PRESENTATION_MARKER
from .light_schedule import t9000_attached

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant, ServiceCall

    from .coordinator import EufySdkDataUpdateCoordinator
    from .data import EufySdkConfigEntry

MARKER = "entity_audit_visibility_v1"
SOUND_SUPPORT_MARKER = "entity_audit_sound_support_v1"
APP_CONTROL_MARKER = "entity_audit_app_control_absences_v1"
_AUDIT_MARKERS = (APP_CONTROL_MARKER, MARKER, SOUND_SUPPORT_MARKER)
_APP_CONTROL_ABSENCES = json.loads(
    Path(__file__).with_name("app_control_absences.json").read_text(encoding="utf-8")
)["models"]
_PROTECTED_DOMAINS = frozenset({"alarm_control_panel", "camera", "light", "siren"})
_PROTECTED_KEYS = frozenset(
    {
        "camera",
        "currentmode",
        "enabled",
        "highcompressionencoding",
        "hubalarmtone",
        "info",
        "nightvision",
        "reboot",
        "statusled",
        "videoquality",
        "wifirssi",
    }
)
_PROTECTED_PREFIXES = (
    "aidetect",
    "alarm",
    "antitheft",
    "arming",
    "battery",
    "camerahealth",
    "cameraonoff",
    "charging",
    "command",
    "connect",
    "detect",
    "diagnostic",
    "firmware",
    "guard",
    "health",
    "human",
    "lastperson",
    "motion",
    "person",
    "power",
    "privacy",
    "rtsp",
    "siren",
    "snapshot",
    "solar",
    "storage",
    "stream",
    "transport",
)
_ALWAYS = frozenset(
    {
        "recordingMode",
        "powerSource",
        "hubAlarmTone",
        "motionLightMode",
        "soundDetectionType",
    }
)
_UNKNOWN = frozenset({"soundDetection", "soundDetectionSensitivity"})
_REVIEWED_PROPERTY_DOMAINS = ("select", "switch", "number")
# The Eufy app offers Sound Detection only on this model among T9000-attached cameras.
_SOUND_SUPPORTED_MODEL = "T8416"
# powerSource value for "External Solar Panel".
_SOLAR_PANEL = "1"
_RUNTIMES = f"{DOMAIN}_audit_visibility"


def reviewed_control(
    coordinator: EufySdkDataUpdateCoordinator, sn: str, name: str
) -> bool:
    """Limit policy to the reviewed setup and property set; arming stays visible."""
    device = coordinator.data.get(sn, {})
    return bool(
        not device.get("error")
        and (
            str(device.get("model", "")).upper().startswith("T9000")
            or t9000_attached(coordinator, sn)
        )
        and (
            name in _ALWAYS | _UNKNOWN | {"refresh_last_event"}
            or (
                name == "motionLightDuration"
                and str(device.get("model", "")).upper() in {"T8425", "T8426"}
            )
        )
    )


def hidden_default(
    coordinator: EufySdkDataUpdateCoordinator,
    sn: str,
    name: str,
    spec: dict | None = None,
    *,
    domain: str | None = None,
) -> bool:
    """Hide reviewed controls, using the domain for app-control absences."""
    if app_control_hidden_default(coordinator, sn, domain, name):
        return True
    if not reviewed_control(coordinator, sn, name):
        return False
    if name in _UNKNOWN and t9000_attached(coordinator, sn):
        model = _model(coordinator, sn)
        # Stay visible until the model is known.
        return bool(model) and not model.startswith(_SOUND_SUPPORTED_MODEL)
    return name not in _UNKNOWN or (
        device_value(coordinator, sn, name) is None and _unsupported(spec)
    )


def _app_control_key_allowed(domain: str, name: str) -> bool:
    """Exclude safety, diagnostic and light controls from the app-control audit."""
    if domain in _PROTECTED_DOMAINS:
        return False
    key = name.replace("_", "").lower()
    return not (
        key in _PROTECTED_KEYS
        or key.startswith(_PROTECTED_PREFIXES)
        or "light" in key
        or "brightness" in key
    )


def app_control_hidden_default(
    coordinator: EufySdkDataUpdateCoordinator, sn: str, domain: str | None, name: str
) -> bool:
    """Match one curated property and its exact camera and parent models."""
    if domain is None or not _app_control_key_allowed(domain, name):
        return False

    device = coordinator.data.get(sn, {})
    model = device.get("model")
    parent = device.get("stationSn")
    if (
        device.get("error")
        or not isinstance(model, str)
        or not isinstance(parent, str)
        or not t9000_attached(coordinator, sn)
        or coordinator.data[parent].get("model") != "T9000"
    ):
        return False
    return name in _APP_CONTROL_ABSENCES.get(model, {}).get(domain, ())


def _unsupported(spec: dict | None) -> bool:
    """Only explicit negative support evidence settles an unread sound control."""
    return bool(
        spec and (spec.get("unsupported") is True or spec.get("supported") is False)
    )


def solar_hidden_default(
    coordinator: EufySdkDataUpdateCoordinator, sn: str, specs: list[dict]
) -> bool | None:
    """
    Hide solar charging unless the device runs on solar power.

    Battery status 2111 only shows solar values while a panel is charging, so the
    sensor says nothing useful on a HomeBase or a camera powered another way.
    """
    if not any(spec.get("name") == "powerSource" for spec in specs):
        return True
    # A HomeBase offers a power-source control it never reports, and has no panel.
    if str(coordinator.data.get(sn, {}).get("model", "")).upper().startswith("T9000"):
        return True
    value = device_value(coordinator, sn, "powerSource")
    if value is None or isinstance(value, bool):
        return None
    text = str(value).strip()
    return not (text == _SOLAR_PANEL or "solar" in text.lower())


def _model(coordinator: EufySdkDataUpdateCoordinator, sn: str) -> str:
    """Return the uppercased model or an empty string while it is unknown."""
    return str(coordinator.data.get(sn, {}).get("model") or "").strip().upper()


def device_value(coordinator: EufySdkDataUpdateCoordinator, sn: str, name: str) -> Any:
    """Read the already normalized cached value without device I/O."""
    return (coordinator.data.get(sn, {}).get("state") or {}).get(name)


def reviewed_control_marker(
    coordinator: EufySdkDataUpdateCoordinator, sn: str, name: str
) -> str:
    """Use the historical ownership scope for newly registered controls."""
    if name in _UNKNOWN and t9000_attached(coordinator, sn):
        return SOUND_SUPPORT_MARKER
    return MARKER


def audit_visibility_protected(entity: er.RegistryEntry) -> bool:
    """Preserve prior audit decisions and legacy user-disabled integration hides."""
    options = entity.options.get(DOMAIN, {})
    return any(key in options for key in _AUDIT_MARKERS) or (
        entity.disabled_by == er.RegistryEntryDisabler.USER
        and entity.hidden_by == er.RegistryEntryHider.INTEGRATION
    )


def _reviewed_property_decision(
    coordinator: EufySdkDataUpdateCoordinator, sn: str, spec: dict
) -> tuple[str, bool | None] | None:
    name = spec["name"]
    if not reviewed_control(coordinator, sn, name):
        return None
    marker = reviewed_control_marker(coordinator, sn, name)
    if marker == SOUND_SUPPORT_MARKER:
        if not _model(coordinator, sn):
            return marker, None
    elif (
        name in _UNKNOWN
        and device_value(coordinator, sn, name) is None
        and not _unsupported(spec)
    ):
        return marker, None
    return marker, hidden_default(coordinator, sn, name, spec)


def _reviewed_visibility_decisions(
    entry: EufySdkConfigEntry,
) -> dict[tuple[str, str], tuple[str, bool | None]]:
    coordinator = entry.runtime_data.coordinator
    decisions = {}
    for sn, specs in entry.runtime_data.properties.items():
        for spec in specs:
            if (decision := _reviewed_property_decision(coordinator, sn, spec)) is None:
                continue
            # Keep meaningful read entities visible.
            for domain in _REVIEWED_PROPERTY_DOMAINS:
                decisions[(domain, f"{sn}_{spec['name']}")] = decision
        if any(spec["name"] == "solarPanelConnected" for spec in specs):
            hide = solar_hidden_default(coordinator, sn, specs)
            decisions[("binary_sensor", f"{sn}_solarPanelConnected")] = (MARKER, hide)
        if reviewed_control(coordinator, sn, "refresh_last_event"):
            decisions[("button", f"{sn}_refresh_last_event")] = (MARKER, True)
    return decisions


def _presentation_owns_disable(entity: er.RegistryEntry) -> bool:
    """Preserve the presentation migration's ability to release its own rows."""
    marker = entity.options.get(DOMAIN, {}).get(PROPERTY_PRESENTATION_MARKER)
    return isinstance(marker, dict) and marker.get("owned_disabled") is True


@callback
def async_migrate_audit_visibility(
    hass: HomeAssistant,
    entry: EufySdkConfigEntry,
    *,
    unique_ids: set[str] | None = None,
) -> None:
    """Record once-only visibility decisions without disabling existing rows."""
    registry = er.async_get(hass)
    coordinator = entry.runtime_data.coordinator
    decisions = _reviewed_visibility_decisions(entry)
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if (
            entity.platform != DOMAIN
            or (unique_ids is not None and entity.unique_id not in unique_ids)
            or audit_visibility_protected(entity)
            or _presentation_owns_disable(entity)
        ):
            continue
        sn, _, name = entity.unique_id.partition("_")
        if app_control_hidden_default(coordinator, sn, entity.domain, name):
            marker = APP_CONTROL_MARKER
            # An existing hide or disable stays under its previous owner's control.
            owned = entity.hidden_by is None and entity.disabled_by is None
        elif (decision := decisions.get((entity.domain, entity.unique_id))) is not None:
            marker, hide = decision
            if hide is None:
                continue
            if name == "soundDetectionType" and (
                entity.hidden_by == er.RegistryEntryHider.USER
                or entity.disabled_by == er.RegistryEntryDisabler.USER
            ):
                hide = False
            owned = hide and entity.hidden_by in (
                None,
                er.RegistryEntryHider.INTEGRATION,
            )
        else:
            continue
        options = dict(entity.options.get(DOMAIN, {}))
        options[marker] = {"version": 1, "owned": owned}
        registry.async_update_entity_options(entity.entity_id, DOMAIN, options)
        if owned and entity.hidden_by is None:
            registry.async_update_entity(
                entity.entity_id, hidden_by=er.RegistryEntryHider.INTEGRATION
            )


def _release_candidate_marker(domain: str, name: str) -> str | None:
    """Identify rows a later device inventory could make eligible for hiding."""
    if _app_control_key_allowed(domain, name) and any(
        name in model.get(domain, ()) for model in _APP_CONTROL_ABSENCES.values()
    ):
        return APP_CONTROL_MARKER
    if domain in _REVIEWED_PROPERTY_DOMAINS:
        if name in _UNKNOWN:
            return SOUND_SUPPORT_MARKER
        if name in _ALWAYS or name == "motionLightDuration":
            return MARKER
    if (domain, name) in {
        ("button", "refresh_last_event"),
        ("binary_sensor", "solarPanelConnected"),
    }:
        return MARKER
    return None


@callback
def async_release_audit_hides(
    hass: HomeAssistant, entry_id: str, *, app_control_absences_only: bool = False
) -> None:
    """Release audit-owned hides and registration defaults."""
    registry = er.async_get(hass)
    marker_keys = (APP_CONTROL_MARKER,) if app_control_absences_only else _AUDIT_MARKERS
    for entity in er.async_entries_for_config_entry(registry, entry_id):
        if entity.platform != DOMAIN:
            continue
        options = dict(entity.options.get(DOMAIN, {}))
        owned_markers = [
            key
            for key in marker_keys
            if isinstance(options.get(key), dict) and options[key].get("owned") is True
        ]
        if owned_markers:
            changes = {}
            if entity.hidden_by == er.RegistryEntryHider.INTEGRATION:
                changes["hidden_by"] = None
            if entity.disabled_by == er.RegistryEntryDisabler.INTEGRATION and any(
                options[key].get("owned_disabled") is True for key in owned_markers
            ):
                changes["disabled_by"] = None
            if changes:
                registry.async_update_entity(entity.entity_id, **changes)
            for key in owned_markers:
                options[key] = {"version": 1, "owned": False, "released": True}
            registry.async_update_entity_options(entity.entity_id, DOMAIN, options)
        elif not (
            audit_visibility_protected(entity) or _presentation_owns_disable(entity)
        ):
            _, _, name = entity.unique_id.partition("_")
            marker = _release_candidate_marker(entity.domain, name)
            if marker is not None and marker in marker_keys:
                options[marker] = {"version": 1, "owned": False, "released": True}
                registry.async_update_entity_options(entity.entity_id, DOMAIN, options)


def register_audit_release_service(
    hass: HomeAssistant, entry: EufySdkConfigEntry
) -> None:
    """Register an admin-only release for loaded entries, removing it on last unload."""
    entries = hass.data.setdefault(_RUNTIMES, {})
    entries[entry.entry_id] = entry

    async def handle(call: ServiceCall) -> None:
        target = entries.get(call.data["entry_id"])
        if target is None:
            message = "Audit visibility entry is not loaded"
            raise HomeAssistantError(message)
        app_control_absences_only = call.data.get("app_control_absences_only", False)
        async_release_audit_hides(
            hass, target.entry_id, app_control_absences_only=app_control_absences_only
        )

    if len(entries) == 1:
        async_register_admin_service(
            hass,
            DOMAIN,
            "release_audit_hides",
            handle,
            schema=vol.Schema(
                {
                    vol.Required("entry_id"): cv.string,
                    vol.Optional(
                        "app_control_absences_only", default=False
                    ): cv.boolean,
                }
            ),
        )

    def unload() -> None:
        entries.pop(entry.entry_id, None)
        if not entries:
            hass.services.async_remove(DOMAIN, "release_audit_hides")
            hass.data.pop(_RUNTIMES, None)

    entry.async_on_unload(unload)

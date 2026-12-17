# S1 experimental.21 modifications

Modified by genomez on 2026-12-17. Adds missing settings entities when their first values arrive after setup.

Changed paths since experimental.20

- `CORE_COMPATIBILITY.md`
- `INSTALL.md`
- `INTEGRATION_PACKAGE.json`
- `MODIFICATIONS.md`
- `PUBLICATION.json`
- `README.md`
- `RELEASE_NOTES.md`
- `SOURCE_MANIFEST.json`
- `custom_components/eufy_sdk/__init__.py`
- `custom_components/eufy_sdk/audit_visibility.py`
- `custom_components/eufy_sdk/binary_sensor.py`
- `custom_components/eufy_sdk/data.py`
- `custom_components/eufy_sdk/late_properties.py`
- `custom_components/eufy_sdk/manifest.json`
- `custom_components/eufy_sdk/number.py`
- `custom_components/eufy_sdk/property_entities.py`
- `custom_components/eufy_sdk/select.py`
- `custom_components/eufy_sdk/sensor.py`
- `custom_components/eufy_sdk/switch.py`
- `tests/test_late_properties.py`
- `tools/build_integration_zip.py`

## Earlier modifications

# S1 experimental.20 modifications

Modified by genomez on 2026-12-11. Adds Lens zoom selects and stores the last displayed level across reconnects, outages and restarts.

Changed paths since experimental.19

- `CORE_COMPATIBILITY.md`
- `INSTALL.md`
- `INTEGRATION_PACKAGE.json`
- `MODIFICATIONS.md`
- `PUBLICATION.json`
- `README.md`
- `RELEASE_NOTES.md`
- `SOURCE_MANIFEST.json`
- `custom_components/eufy_sdk/__init__.py`
- `custom_components/eufy_sdk/api.py`
- `custom_components/eufy_sdk/bridge_events.py`
- `custom_components/eufy_sdk/manifest.json`
- `custom_components/eufy_sdk/select.py`
- `custom_components/eufy_sdk/strings.json`
- `custom_components/eufy_sdk/translations/en.json`
- `custom_components/eufy_sdk/translations/it.json`
- `custom_components/eufy_sdk/translations/nl.json`
- `tests/test_lens_zoom.py`
- `tests/test_preset_availability.py`
- `tests/test_view_mode.py`
- `tools/build_integration_zip.py`

## Earlier modifications

# S1 experimental.19 modifications

Modified by genomez on 2026-12-08. Adds the View Mode select and improves setup and quick-response discovery.

Changed paths since experimental.18

- `CORE_COMPATIBILITY.md`
- `INSTALL.md`
- `INTEGRATION_PACKAGE.json`
- `MODIFICATIONS.md`
- `PUBLICATION.json`
- `README.md`
- `RELEASE_NOTES.md`
- `SOURCE_MANIFEST.json`
- `custom_components/eufy_sdk/__init__.py`
- `custom_components/eufy_sdk/api.py`
- `custom_components/eufy_sdk/button.py`
- `custom_components/eufy_sdk/entity.py`
- `custom_components/eufy_sdk/manifest.json`
- `custom_components/eufy_sdk/property_entities.py`
- `custom_components/eufy_sdk/select.py`
- `custom_components/eufy_sdk/strings.json`
- `custom_components/eufy_sdk/translations/en.json`
- `custom_components/eufy_sdk/translations/it.json`
- `custom_components/eufy_sdk/translations/nl.json`
- `tests/test_audit_setup.py`
- `tests/test_pilot_error_privacy.py`
- `tests/test_t9000_settings.py`
- `tests/test_view_mode.py`
- `tools/build_integration_zip.py`

## Earlier modifications

# S1 experimental.18 modifications

Modified by genomez on 2026-12-04. Adds T8426 presets, updates entity visibility and improves recovery from delayed device properties.

Changed paths since experimental.17

- `CORE_COMPATIBILITY.md`
- `INSTALL.md`
- `INTEGRATION_PACKAGE.json`
- `MODIFICATIONS.md`
- `PUBLICATION.json`
- `README.md`
- `RELEASE_NOTES.md`
- `SOURCE_MANIFEST.json`
- `custom_components/eufy_sdk/__init__.py`
- `custom_components/eufy_sdk/app_control_absences.json`
- `custom_components/eufy_sdk/audit_visibility.py`
- `custom_components/eufy_sdk/binary_sensor.py`
- `custom_components/eufy_sdk/button.py`
- `custom_components/eufy_sdk/const.py`
- `custom_components/eufy_sdk/coordinator.py`
- `custom_components/eufy_sdk/entity.py`
- `custom_components/eufy_sdk/firmware_metadata.py`
- `custom_components/eufy_sdk/manifest.json`
- `custom_components/eufy_sdk/property_entities.py`
- `custom_components/eufy_sdk/select.py`
- `custom_components/eufy_sdk/sensor.py`
- `custom_components/eufy_sdk/services.yaml`
- `custom_components/eufy_sdk/switch.py`
- `tests/test_audit_setup.py`
- `tests/test_audit_visibility.py`
- `tests/test_doorbell_health.py`
- `tests/test_motion_light_timer.py`
- `tests/test_preset_availability.py`
- `tests/test_property_entities.py`
- `tools/build_integration_zip.py`

## Earlier modifications

# S1 experimental.17 modifications

Modified by genomez on 2026-11-25. Adds the T8416 Privacy switch with station read-back and reduces Home Assistant recorder writes for floodlight observations.

Changed paths since experimental.16

- `CORE_COMPATIBILITY.md`
- `EXPERIMENTAL.md`
- `INSTALL.md`
- `INTEGRATION_NOTICES.md`
- `INTEGRATION_PACKAGE.json`
- `MODIFICATIONS.md`
- `PUBLICATION.json`
- `README.md`
- `RELEASE_NOTES.md`
- `SOURCE_MANIFEST.json`
- `custom_components/eufy_sdk/__init__.py`
- `custom_components/eufy_sdk/api.py`
- `custom_components/eufy_sdk/binary_sensor.py`
- `custom_components/eufy_sdk/coordinator.py`
- `custom_components/eufy_sdk/device_registry.py`
- `custom_components/eufy_sdk/guard_confirmation.py`
- `custom_components/eufy_sdk/manifest.json`
- `custom_components/eufy_sdk/manifest_reads.py`
- `custom_components/eufy_sdk/person_identification.py`
- `custom_components/eufy_sdk/privacy.py`
- `custom_components/eufy_sdk/property_entities.py`
- `custom_components/eufy_sdk/property_sync.py`
- `custom_components/eufy_sdk/sensor.py`
- `custom_components/eufy_sdk/switch.py`
- `docs/EXPERIMENTAL16_ENTITY_CHANGES.md`
- `tests/fixtures/doorbell_health_manifest.json`
- `tests/fixtures/generate_doorbell_health.mjs`
- `tests/fixtures/homebase_battery_manifest.json`
- `tests/test_device_registry.py`
- `tests/test_doorbell_health.py`
- `tests/test_guard_confirmation.py`
- `tests/test_guard_reconciliation.py`
- `tests/test_homebase_battery.py`
- `tests/test_observation_receipts.py`
- `tests/test_person_identification.py`
- `tests/test_privacy_binary_sensor.py`
- `tests/test_property_realtime.py`
- `tests/test_switch_observation_scope.py`
- `tests/test_t9000_settings.py`
- `tools/build_integration_zip.py`
- `tools/build_integration_zip.py`

## Earlier modifications

# S1 experimental.16 local release candidate

Modified for genomez, 2026-11-15. Model-specific controls and visibility, new Solar charging sensor, write-only switch restore and reported HomeBase prompt volume.

Pair SDK 0.2.1-s1.experimental.16, bridge/integration 0.3.1-s1.experimental.16 and add-on 0.4.1-s1.experimental.16.

No publication or live-device acceptance is claimed.

## Doorbell health and device registry local candidate

Modified 2026-11-17. Device lookups for guard notifications and late identification
now include the owning config entry via `async_get_device_by_identifier`. Older
Home Assistant versions enumerate only that entry's devices; neither path calls
the deprecated lookup. The supplied test environment is HA 2026.7.0 and lacks the
new method; the signature was checked against HA Core 2026.11.2 source.

Source SDK-to-bridge fixtures verify that T8214/T8217 health placeholders create no
sensor, while reported health on supported cameras (including zero) remains.
Existing health rows use the existing reversible `property_presentation_v2`
retirement, preserving identities, user settings and `entity_audit_visibility_v1`.
The bridge package needs a separately rebuilt SDK artifact to carry the model gate.
No S1 spotlight on/off control or transport change is included.

## Historical public documentation through experimental.15

# S1 experimental.15

Preserve guard receipt timing and floodlight OFF confirmation; reduce recorder churn, retain last-person details and support late identification corrections. Recording day folders are year-safe.

Prepared for experimental.15 publication on 2026-11-14. No live-device acceptance is claimed.

Pair SDK 0.2.1-s1.experimental.15, bridge/integration 0.3.1-s1.experimental.15 and add-on 0.4.1-s1.experimental.15.

Diagnostic switches remain opt-in; no new add-on option is introduced. Playback remains silent and bounded; multi-lens playback guarantees only one view.

## Historical public documentation through experimental.14

Modified for genomez experimental.14, 2026-11-09

## .14 changes

- Fixed: S350 (T8416) cameras no longer show a spotlight switch they don't have. A push connection that silently stops delivering events is now detected and reconnected. Camera settings are no longer overwritten by older values when a startup or refresh overlaps a change. Snapshot refreshes are no longer lost when they overlap; queued refreshes stop after a sign-in failure.
- Changed: Floodlight brightness/spotlight controls that HomeBase S1 can't drive are hidden. Number settings use per-model ranges. Media → Eufy shows "Playback not yet supported for this camera", "No playable recordings yet" or "No recordings yet" instead of an empty camera folder. More playback diagnostics.
- Upgrade: Update the add-on and integration together, then restart Home Assistant after the add-on is running, so removed controls are cleaned up.
- Known limits: Playback is silent; multi-lens cameras show one view; a late update from a camera can still briefly show an old state.

## Previous notices

Modified for genomez experimental.13, 2026-11-07

Release packaging, current recordings/playback runtime and extra-model support.
Modified paths since published experimental.12:

- `BUILD_PROVENANCE.json`
- `EXPERIMENTAL.md`
- `INSTALL.md`
- `INTEGRATION_NOTICES.md`
- `INTEGRATION_PACKAGE.json`
- `MODIFICATIONS.md`
- `PUBLICATION.json`
- `README.md`
- `SOURCE_MANIFEST.json`
- `custom_components/eufy_sdk/__init__.py`
- `custom_components/eufy_sdk/api.py`
- `custom_components/eufy_sdk/config_flow.py`
- `custom_components/eufy_sdk/const.py`
- `custom_components/eufy_sdk/data.py`
- `custom_components/eufy_sdk/diagnostics.py`
- `custom_components/eufy_sdk/entity.py`
- `custom_components/eufy_sdk/light_correction.py`
- `custom_components/eufy_sdk/manifest.json`
- `custom_components/eufy_sdk/media_source.py`
- `custom_components/eufy_sdk/recordings.py`
- `custom_components/eufy_sdk/recordings_api.py`
- `custom_components/eufy_sdk/recordings_http.py`
- `custom_components/eufy_sdk/recordings_models.py`
- `custom_components/eufy_sdk/recordings_placeholder.png`
- `custom_components/eufy_sdk/recordings_progressive.py`
- `custom_components/eufy_sdk/strings.json`
- `custom_components/eufy_sdk/translations/en.json`
- `docs/recordings-playback.md`
- `docs/recordings-progressive.md`
- `docs/recordings-validation.md`
- `docs/recordings.md`
- `tests/fixtures/recordings_v1.py`
- `tests/test_bounded_state_writes.py`
- `tests/test_camera_health_disconnect.py`
- `tests/test_clock_margin.py`
- `tests/test_failure_site.py`
- `tests/test_notify_retry_cap.py`
- `tests/test_reconnect_backoff.py`
- `tests/test_recordings_api.py`
- `tests/test_recordings_http.py`
- `tests/test_recordings_lifecycle.py`
- `tests/test_recordings_media_source.py`
- `tests/test_recordings_playback.py`
- `tests/test_recordings_privacy.py`
- `tests/test_recordings_progressive.py`
- `tests/test_recordings_wire_contract.py`
- `tools/build_integration_zip.py`

## Previous notices

# Local playback modifications

## Recording day folders, 2026-11-07

- Preserve camera folder names and group playable, available recordings into Chicago-local calendar days, newest first: Today, Yesterday, then labels such as Thu, Nov 5. Always show the day level, even for a single day. Time unknown remains the last category; empty or hidden-only days are omitted.
- Show clip grid titles as time and duration, such as 10:31 AM · 17 s, with duration unknown when absent. Preserve sub-minute seconds, minute formatting, covers, camera status disclosures and refresh behavior. Focused clip detail retains its date and diagnostic context.
- Build folders from one existing catalog response per browse. Day navigation uses /d/YYYY-MM-DD; clip identifiers remain the original camera-level /e/ paths, so existing playback links still resolve. No additional station calls, scheduling or limits are introduced.
- Synthetic offline coverage includes Chicago midnight, both DST transitions, relative day labels, unavailable and unplayable rows, empty days, thumbnails and playback from a day folder. Local changes only; no device or installation acceptance is claimed.

## Playback 3p7, 2026-11-06

- Bound save-first playback waits by 150 seconds admission + three times duration + max(120 seconds, six times duration) conversion + 120 seconds grace. Grace includes capture/cleanup reserve, bounded reconnect and conversion termination. Clamp the total to 2,147,483 seconds; progress extensions stay anchored to the original start.
- Preserve cancellation of the resolving waiter and existing shared-job isolation. Immediate preparation/status RPCs retain their three-second bound.
- Identify WebSocket connections with the optional X-Eufy-Client: ha-integration header. Older bridges ignore the header; no protocol or authentication change is required.
- Synthetic offline tests only; no deployment or device acceptance is claimed. Existing license and modification notices remain in INTEGRATION_NOTICES.md.

## Playback 3p7r warning coverage, 2026-11-06

- Log common clip-unavailable and timeout playback failures once at WARNING with a bounded reason and the existing value-free failure site. Unknown reason text is reduced to failed; identifiers and exception values are excluded.
- Add synthetic warning/privacy regressions. The playback deadline formula and queue budgeting are unchanged; no deployment or device acceptance is claimed.


## Published integration notices

# S1 experimental.12

Update the add-on and integration together: add-on `0.4.1-s1.experimental.12`, integration and bridge `0.3.1-s1.experimental.12`, SDK `0.2.1-s1.experimental.12`.

- Push-store save failures are caught and reported through push-connection diagnostics (#539).
- Session and FCM files use an owner-only temporary file and atomic rename where the filesystem permits (#540). On restricted directories or single-file mounts, the existing in-place fallback is non-atomic and retains existing file permissions.
- Stored snapshots recover after a successful re-login, including when an older in-flight download fails afterwards (#545).
- Optional HomeBase S1 storage telemetry also supports firmware 4.4.1.4; it remains off by default.
- After an acknowledged light command, Home Assistant holds the requested display value for up to 45 seconds. A matching boolean report releases it early. The acknowledgement does not confirm the physical light state.
- A registry identity conflict invalidates the affected child-camera status to unknown.
- HomeBase firmware metadata updates from newly received inventory without a Home Assistant restart. A new Firmware version sensor exposes the received version.
- Dated experimental.11 and experimental.12 modification notices are retained, including the restored integration notice.

Defaults are unchanged. Live view and optional floodlight safety remain off by default. Keep battery-camera preload off. Verify the integration ZIP checksum and restart Home Assistant after replacing the integration. Changing live-view opt-in requires an add-on restart. Command keepalive remains 29000 ms.

Known live-view stalls, unexplained floodlight ON events and brightness/spotlight formatting issues remain unresolved. This is an experimental fork.

Runtime and corresponding source: https://github.com/genomez/ha-eufy-sdk-addon/releases/tag/s1-runtime-0.4.1.experimental.12

Integration ZIP and checksum: https://github.com/genomez/ha-eufy-sdk/releases/tag/0.3.1-s1.experimental.12

Publication availability is pending. The accepted image is delivered without rebuilding. Earlier release records below are historical.

Modified for genomez experimental.11, 2026-10-31

Modified for genomez experimental.12, 2026-11-02

## Files modified in experimental.12

- `CORE_COMPATIBILITY.md`
- `EXPERIMENTAL.md`
- `INSTALL.md`
- `INTEGRATION_NOTICES.md`
- `INTEGRATION_PACKAGE.json`
- `PUBLICATION.json`
- `README.md`
- `SOURCE_MANIFEST.json`
- `custom_components/eufy_sdk/__init__.py`
- `custom_components/eufy_sdk/coordinator.py`
- `custom_components/eufy_sdk/entity.py`
- `custom_components/eufy_sdk/firmware_metadata.py`
- `custom_components/eufy_sdk/manifest.json`
- `custom_components/eufy_sdk/sensor.py`
- `custom_components/eufy_sdk/storage_telemetry.py`
- `tests/test_ack_light_display.py`
- `tests/test_bounded_state_writes.py`
- `tests/test_camera_health.py`
- `tests/test_firmware_metadata.py`
- `tests/test_storage_telemetry.py`
- `tools/build_integration_zip.py`

## Historical modification notices

# S1 experimental.11 — Integration notices

Home Assistant custom integration for the S1 experimental stack. Use the paired integration ZIP or HACS Redownload, then restart Home Assistant.

Pair add-on `0.4.1-s1.experimental.11`, integration/bridge `0.3.1-s1.experimental.11` and SDK `0.2.1-s1.experimental.11`.

Integration license and modifications: the ZIP contains one integration domain and its license/notices. Original copyright, license and contributor attribution are retained. Device reports and command acknowledgements do not establish physical state.

## Changes

- Diagnostics keep bounded failure-only command and property-write history, so failures remain visible when later commands succeed. The SDK error history is limited to 32 entries.
- Event thumbnail decoding supports the V2 encrypted-chroma variant. Alarm pushes that explicitly report an app stop are labelled stopped rather than triggered.
- Unsupported RTSP stream publish controls are hidden for cameras behind HomeBase S1. RTSP URLs and the existing recording/authentication settings retain their existing support rules.
- Streaming-quality sensors behind HomeBase S1 appear only when the camera has reported the corresponding quality parameter. The separate video-quality select is unchanged.
- After updating both components and restarting Home Assistant, 15 existing RTSP stream switches and 15 existing streaming-quality sensors on the affected installation are expected to become unavailable. Their retained entity entries can be removed in Home Assistant. Streaming-quality sensors with reported support remain available.
- Camera-health diagnostics show the last suppressed signal-strength reading, its reason and source. This diagnostic does not change the published signal strength or prove the current radio state.
- More cameras now show Online/Offline status from HomeBase S1 (T9000). Offline/recovery testing covers T8425, T8426, T8416, T8214, T8134 and T8170; T8171 has not yet been offline-tested.
- Camera status holds until the HomeBase reports a change.
- After a HomeBase reconnect, cameras show unknown until the next routine status update, about 10 minutes by default plus polling and sweep time. Failed or disabled polling or missing reports can leave status unknown longer.
- A camera marked offline never holds back light OFF commands or retries. Existing transport and safety checks still apply. Upgrade the add-on and integration together.

## Defaults and use

Defaults are unchanged. Live view is off by default; only boolean `webrtc_relay: true` enables it. Changing that option requires an add-on restart. Command keepalive remains 29000 ms. Integration `light_correction_enabled` remains off. With safety off, OFF-stuck incident reporting is inactive and its four attributes are absent. No new option or default was added. Keep battery-camera preload off.

## Known issues

- T8113-Z firmware 3.3.8 can show a picture then black.
- Some live-view sessions need another open or wait for the hub offer.
- Unexplained floodlight ON events and brightness/spotlight command formatting remain unresolved. This update does not claim to fix these issues. Passive diagnostics do not establish physical state.

## Releases, source and notices

Runtime and corresponding source: https://github.com/genomez/ha-eufy-sdk-addon/releases/tag/s1-runtime-0.4.1.experimental.11

Integration release and ZIP checksum: https://github.com/genomez/ha-eufy-sdk/releases/tag/0.3.1-s1.experimental.11

Image manifest: `sha256:28cc3774423aae12a7a328c0d39c66c317f8c5232466073c356076d1bbd50471`.

See LICENSE and source headers for applicable license and author notices. Runtime/source archives retain their original notices and corresponding-source links.

## Modification and attribution notices

Copyright (c) 2026 mega-yfue. These upstream portions remain under the MIT License. The complete original copyright, permission grant, inclusion condition and warranty disclaimer are preserved in both `LICENSE` and `custom_components/eufy_sdk/LICENSE`, included in the deterministic package. No upstream release equivalence or endorsement is implied. Existing fork notices, native WebRTC and floodlight settling behavior are retained.

Modified for genomez experimental.9, 2026-10-27.

Modified for genomez experimental.10, 2026-10-28.

## Files modified in experimental.11

- `CORE_COMPATIBILITY.md`
- `EXPERIMENTAL.md`
- `INSTALL.md`
- `INTEGRATION_NOTICES.md`
- `INTEGRATION_PACKAGE.json`
- `PUBLICATION.json`
- `README.md`
- `SOURCE_MANIFEST.json`
- `custom_components/eufy_sdk/light_correction.py`
- `custom_components/eufy_sdk/manifest.json`
- `docs/camera-connectivity.md`
- `tests/test_alarm_realtime.py`
- `tests/test_command_health.py`
- `tests/test_floodlight_safety.py`
- `tests/test_floodlight_safety_round2.py`
- `tests/test_light_correction.py`
- `tools/build_integration_zip.py`

Full SDK corresponding source: https://github.com/genomez/ha-eufy-sdk-addon/releases/download/s1-runtime-0.4.1.experimental.11/eufy-sdk-0.2.1-s1.experimental.11-source.tar.gz; SHA-256 `d49311318a9522d7cdc6ebb0bddaeaa12bd7d8df383688b414ed294c2b03d465`, 1619648 bytes. The npm package is separate. In-image source records retain their historical build-time values.

## Historical experimental.9 / experimental.10 documentation

# S1 experimental.10 — Integration notices

Home Assistant custom integration for the S1 experimental stack. Install the integration ZIP or use HACS Redownload for this version, then restart Home Assistant.

Integration `0.3.1-s1.experimental.10` requires add-on 0.4.1-s1.experimental.9 (unchanged). Bridge `0.3.1-s1.experimental.9` and SDK `0.2.1-s1.experimental.9` are unchanged. This is an integration-only update; keep the existing add-on.

Integration license and modifications: the ZIP contains one integration domain and its license/notices. Original copyright, license and contributor attribution are retained. Device reports and command acknowledgements do not establish physical state.

## Changes

- With optional floodlight safety enabled, a light last confirmed off no longer opens a false "no reports" OFF-stuck incident after a Home Assistant restart or bridge reconnect. Incident closures are recorded after startup.
- Pan/tilt acknowledgement timeouts now explain: "Pan/tilt command sent, but the camera didn't confirm in time; it may still have moved." The acknowledgement timeout and retry behavior are unchanged; this message does not confirm physical movement.
- Event images refresh on new camera events and image-update signals, and once per completed device snapshot, instead of on every camera-health update. Availability recovery still refreshes the image; identical image data stays quiet.
- The "Recording mode" select is now named "RTSP recording mode" to clarify that it controls RTSP/NAS recording, not HomeBase continuous recording. Existing entity IDs are unchanged.

## Defaults and use

Defaults are unchanged. Live view is off by default; only boolean `webrtc_relay: true` enables it. Changing that option requires an add-on restart. Command keepalive remains 29000 ms. Integration `light_correction_enabled` remains off. With safety off, OFF-stuck incident reporting is inactive and its four attributes are absent. No new option or default was added. Keep battery-camera preload off.

## Known issues

- T8113-Z firmware 3.3.8 can show a picture then black.
- Some live-view sessions need another open or wait for the hub offer.
- Unexplained floodlight ON events and brightness/spotlight command formatting remain unresolved. This update does not claim to fix these issues. Passive diagnostics do not establish physical state.

## Releases, source and notices

Runtime and corresponding source: https://github.com/genomez/ha-eufy-sdk-addon/releases/tag/s1-runtime-0.4.1.experimental.9

Integration release and ZIP checksum: https://github.com/genomez/ha-eufy-sdk/releases/tag/0.3.1-s1.experimental.10

See LICENSE and source headers for applicable license and author notices. Runtime/source archives retain their original notices and corresponding-source links.

## Modification and attribution notices

Copyright (c) 2026 mega-yfue. These upstream portions remain under the MIT License. The complete original copyright, permission grant, inclusion condition and warranty disclaimer are preserved in both `LICENSE` and `custom_components/eufy_sdk/LICENSE`, included in the deterministic package. No upstream release equivalence or endorsement is implied. Existing fork notices, native WebRTC and floodlight settling behavior are retained.

Modified for genomez experimental.9, 2026-10-27.

## Files modified in experimental.10

Modified for genomez experimental.10, 2026-10-28.

- `CORE_COMPATIBILITY.md`
- `EXPERIMENTAL.md`
- `INSTALL.md`
- `INTEGRATION_PACKAGE.json`
- `INTEGRATION_NOTICES.md`
- `PUBLICATION.json`
- `README.md`
- `SOURCE_MANIFEST.json`
- `custom_components/eufy_sdk/button.py`
- `custom_components/eufy_sdk/image.py`
- `custom_components/eufy_sdk/light_correction.py`
- `custom_components/eufy_sdk/manifest.json`
- `custom_components/eufy_sdk/select.py`
- `custom_components/eufy_sdk/strings.json`
- `custom_components/eufy_sdk/translations/en.json`
- `tests/test_floodlight_state_hold.py`
- `tests/test_image_refresh_triggers.py`
- `tests/test_off_stuck_escalation.py`
- `tests/test_off_stuck_restart.py`
- `tests/test_ptz_ack_timeout.py`
- `tests/test_recording_mode_name.py`
- `tools/build_integration_zip.py`

## Historical experimental.9 documentation

# S1 experimental.9 — Integration notices

Home Assistant custom integration for the S1 experimental stack. Install the paired integration ZIP or use HACS Redownload, then restart Home Assistant.

Pair add-on `0.4.1-s1.experimental.9`, integration/bridge `0.3.1-s1.experimental.9` and SDK `0.2.1-s1.experimental.9`.

The integration ZIP includes one integration domain and its license/notices. It contains no frontend overlay or additional recovery service. Device-reported state can be delayed; diagnostics do not prove physical state.

## Changes

- Failed SDK background read-through refreshes report through the existing `state_refresh` origin and retain last-known values until an update succeeds.
- Routine camera health attributes refresh less often. On one installation, 15 connectivity sensors went from about 317,000 recorder rows a day to about 1,600.
- With the existing optional floodlight safety enabled, unconfirmed OFF incidents expose `off_stuck_incident`, `off_stuck_reason`, `off_stuck_opened_at` and `off_stuck_escalate_at`.
- SDK Markdown formatting was corrected. A test-only change uses 5.0015 seconds to avoid clock rounding; production timing is unchanged.

## Defaults and use

Live view is off by default; only boolean `webrtc_relay: true` enables it. Live-view opt-in requires an add-on restart. Command keepalive remains 29000 ms. Integration `light_correction_enabled` remains off. With safety off, OFF-stuck incident reporting is inactive and its four attributes are absent. No new option or default was added. Keep battery-camera preload off.

## Known issues

T8113-Z firmware 3.3.8 can show a picture then black. Some live-view sessions need another open or wait for the hub offer. Unexplained floodlight ON events and brightness/spotlight command formatting remain unresolved. This release does not claim to fix these issues. Passive diagnostics do not establish physical state.

## Releases, source and notices

Runtime and corresponding source: https://github.com/genomez/ha-eufy-sdk-addon/releases/tag/s1-runtime-0.4.1.experimental.9

Integration release and ZIP checksum: https://github.com/genomez/ha-eufy-sdk/releases/tag/0.3.1-s1.experimental.9

Image manifest: `sha256:fe2fca682ecf41655402abc7ba2da970995eeed4a6010f51865409b60141bd0e`. The integration release archive corresponds to source commit `bf6d218faa3df8734c8bfee594ed6ae6e807e1f3`; current branch documentation can differ from that tagged archive.

See LICENSE and source headers for applicable license and author notices. Runtime/source archives retain their original notices and immutable base corresponding-source links.

## Modification and attribution notices

Copyright (c) 2026 mega-yfue. These upstream portions remain under the MIT License. The complete original copyright, permission grant, inclusion condition and warranty disclaimer are preserved in both `LICENSE` and `custom_components/eufy_sdk/LICENSE`, included in the deterministic package. No upstream release equivalence or endorsement is implied. Existing fork notices, native WebRTC and floodlight settling behavior are retained.

## Files modified in experimental.9

Modified for genomez experimental.9, 2026-10-27.

- `CORE_COMPATIBILITY.md`
- `EXPERIMENTAL.md`
- `INSTALL.md`
- `INTEGRATION_NOTICES.md`
- `INTEGRATION_PACKAGE.json`
- `PUBLICATION.json`
- `README.md`
- `SOURCE_MANIFEST.json`
- `custom_components/eufy_sdk/camera_health.py`
- `custom_components/eufy_sdk/light_correction.py`
- `custom_components/eufy_sdk/manifest.json`
- `tests/test_camera_health.py`
- `tests/test_off_stuck_escalation.py`
- `tests/test_slow_reply_isolation.py`
- `tools/build_integration_zip.py`

## Historical experimental.8 documentation

# Experimental.8 verified public delivery

Runtime/source release: https://github.com/genomez/ha-eufy-sdk-addon/releases/tag/s1-runtime-0.4.1.experimental.8
Integration release: https://github.com/genomez/ha-eufy-sdk/releases/tag/0.3.1-s1.experimental.8
Verified registry manifest: sha256:4289f94e617c0e60207edb8ddaa75d88cfdf777ad081e9e43feb915a4b2ef119
Paired add-on 0.4.1-s1.experimental.8, integration/bridge 0.3.1-s1.experimental.8 and SDK 0.2.1-s1.experimental.8. These bindings come from independent anonymous release, asset, workflow and registry verification. Installation, HACS and physical-device acceptance remain separate.

The official integration ZIP remains frozen at 6bb1365de39615d9e094b44b7665118451326e8d; current branch documentation may differ from the release archive. Version-specific source, image-context and archive records below remain historical. The exact prepared implementation and workflow are unchanged.

## Historical local preparation and earlier release records

# Experimental.8 local preparation

Version `0.3.1-s1.experimental.8` is described in this historical notice. Pair add-on `0.4.1-s1.experimental.8`, integration/bridge `0.3.1-s1.experimental.8` and SDK `0.2.1-s1.experimental.8`.

RTC late-viewer keyframe gating; bounded refresh backoff and recovery; isolated slow replies; camera connectivity and hub reply evidence; T8171 detection; opt-in floodlight safety with bounded confirmation and problem notices; observation-only media stall evidence.

Live view remains off by default; only boolean `webrtc_relay: true` enables it. Command keepalive remains 29000 ms. Integration floodlight safety uses `light_correction_enabled` and remains off by default. The opt-in safety binds HA intent, uses 15-minute motion and ON waits with a 30-minute watchdog, retries OFF until camera confirmation within its limits, and reports problems with bounded phone retries. It may retry an authorized ON intent; the historical .7 OFF-only corrector description below is superseded. Passive connectivity diagnostics do not establish physical state.

Media gap evidence is observation only; no automatic stream restart is added. T8113-Z firmware 3.3.8 picture-then-black remains unresolved. A second live-view open may still be needed. Brightness/spotlight formatting and unexplained floodlight ON events remain under investigation. The refresh retry/backoff addresses the prior .7 refresh issue.

This is an offline local candidate, with no release, registry, installation, account, device, media or new soak acceptance. Update and installation instructions in the historical text apply only after a separately approved publication.

## Historical published experimental.7 documentation

# Experimental.7 published delivery

Integration release: https://github.com/genomez/ha-eufy-sdk/releases/tag/0.3.1-s1.experimental.7. Runtime release: https://github.com/genomez/ha-eufy-sdk-addon/releases/tag/s1-runtime-0.4.1.experimental.7. HACS installation remains unverified. Reproduce the official ZIP from release tag `0.3.1-s1.experimental.7`, commit `b3922d91fcd73a10b763b69dfcf1c4d72ccc7a1f`.

## Historical preparation record

# Integration license and modifications

## Local experimental.7 package refresh, 2026-10-22

Current version `0.3.1-s1.experimental.7` uses integration input `689ee3c33b995734085e99089f5fb1ce7605c176`, a descendant of experimental.6 `071c55bf4a9f606eea7603ff3946a52965b2e774`. Implementation, translations and tests are retained byte-for-byte from that input. Only release documentation, the component version, deterministic builder version and current package/source/publication inventories are refreshed.

Changes since experimental.6 include app-aligned preset selection and removal of separate Go buttons; bounded light writes and reported-state presentation; the optional OFF-only integration-owned corrector, command-health suppression, original-authority cooldown recovery, confirmation/resume and motion-aware grace; and the input's existing configurable single doorbell event and native offer wait. The approved doorbell follow-up advertises ring in legacy pressed mode while still sending only pressed, for Home Assistant 2027.4; default ring mode is unchanged. Paired SDK changes are outside this package.

Original MIT licenses, copyright and upstream attribution are preserved byte-for-byte. The historical source-preview manifest remains unchanged. The current inventory compares every tracked path except itself with the exact published experimental.6 baseline, including new implementation and test files. Earlier inventories and review descriptions remain historical provenance, not current-byte claims.

This preparation is local and unpublished, with no runtime/add-on packaging or live acceptance.

## Historical notices retained from experimental.6 and earlier


The integration is distributed under the MIT License in `LICENSE` and `custom_components/eufy_sdk/LICENSE`. Original copyright and license text are preserved without replacement. Derived work credits remain in README.md.

Historical baseline `0.3.1.dev1` is maintained by `genomez`, independently of upstream. Changes from the public S1 source preview are fork/install metadata, installation/compatibility/rollback documentation, reproducible packaging, and a narrow explicit endpoint reconfigure flow with translated UI and synthetic native-framework tests. The reconfigure flow preserves the existing entry and registry identities, validates connection/authentication before endpoint changes, rejects other-entry endpoint collisions and closes removed/failed validation connections.

No SDK/bridge runtime, bundled third-party Python library, native binary, add-on data or Core overlay is added by this integration package. Optional frontend assets are outside the integration artifact. Its prepared paired container has separate notices/provenance requirements.

Historical candidate `0.3.1.dev2` is based on public baseline commit `8bfeaae54aae1f393fa4da4cb616440c22086a76`. Its narrow detection-mask safety adaptation follows upstream commit `c59b3d93cde9f5e889cf10950b129ce1c389bba5` (mega-yfue/ha-eufy-sdk 0.5.1), retaining numeric masks and existing reconciliation while refusing unsafe values. Malformed/nonfinite conversions are handled and errors omit raw reports. Only version/package metadata, current candidate documentation/provenance and corresponding synthetic regressions accompany that implementation. This artifact was prepared offline; publication or packaging establishes no new runtime acceptance or supported Core range.

Local companion candidate `0.3.1-s1.experimental.6` incorporates integration development through `3c53503` above public `0.3.1.dev2` commit `6d4402dca70c24560cc48860dd6affbae632f00d`. It adds native T9000 WebRTC signaling gated by bridge hello capability, preserves busy/releasing admission errors, debounces contrary floodlight reports for 8 seconds within a maximum 30-second command-settling window while retaining post-write reconciliation, and improves storage-attempt and enum presentation. Matching runtime `0.4.1-s1.experimental.6` is prepared separately. Synthetic tests and source preparation establish neither installation nor physical-device/media acceptance.

## Upstream integration ports, 2026-10-16

Substantial portions of `custom_components/eufy_sdk/preload.py`, `repairs.py`, the battery-worker/addition methods in `camera.py`, English preload issue strings, and `tests/test_camera_battery_stream.py` / `test_preload_repair.py` derive from mega-yfue/ha-eufy-sdk commits `bde4a566ea8549543b2c3346a077f91fdc106069` and `2ee7e77752340a87d54064ecc4b923165e15ddf0`. Alarm/arming missing-data guards adapt `3d4dd6b2e42a7150f1a7f1a4541cd7c6ca9c5702`; setup-event regression tests exercise the composite fork's existing callbacks. The code is adapted to the fork's constructor, missing-data lookup, native T9000 inheritance and synthetic fixtures. English issue strings are added without changing other translation values; that file's line endings are normalized to LF.

Copyright (c) 2026 mega-yfue. These upstream portions remain under the MIT License. The complete original copyright, permission grant, inclusion condition and warranty disclaimer are preserved in both `LICENSE` and `custom_components/eufy_sdk/LICENSE`, included in the deterministic package. No upstream release equivalence or endorsement is implied. Existing fork notices, native WebRTC and floodlight settling behavior are retained.

## Local integration review, 2026-10-17

Changes above local base `5833e03bca08ef98b8f749ba5ef38c0bb4bc0c8f` finish the 2026-10-16 `integration-siren-actions.patch` proposal: siren creation, availability and direct commands require a complete bound siren action descriptor; sounding state uses reported booleans only. Additional validation rejects malformed action members, duplicate descriptors and mismatched capability/accessor namespaces. The SDK remains responsible for supported hardware and command routing; no model allowlist is copied here.

Doorbell events retain the legacy `pressed` type and also publish Home Assistant's standard `ring` type, with one state write per type. Storage presentation reuses a validated observation's UTC datetime and skips validation/attempt-diagnostic work while disconnected. Other warned binary/push/select getters retain their existing bounded scalar reads. Synthetic regression and timing checks cover these paths. The offline runner adapts the retained local no-I/O test-loop approach; no runtime dependency is added.

Changed Python source/test/helper files carry dated modification notices. Original copyright, MIT license and upstream attribution remain intact. The reviewed runtime source remains unchanged in the local release candidate. Its deterministic packaging and current version are recorded below; source review does not establish Home Assistant 2026.10 qualification or physical-device acceptance.

## Floodlight pending-success presentation, 2026-10-17

Changes above local base `74ad50a` make a successful latest `light` property write present its requested state within the existing 30-second settling window, including a successful bridge response that is awaiting late device confirmation. Fresh contrary reports or observation receipts received during the RPC start the existing 8-second correction timer when the call succeeds. Unchanged real reads still update the shared cache and receipt timestamp; later observations or the settling deadline restore the last real state. Generic property report-ordering and latest-write ownership safeguards remain in place. No new wire metadata or runtime dependency is added.

Six added offline test items and two added subtests cover pending-equivalent success, unchanged contrary readings before and after RPC completion, matching observations and the no-read deadline. Existing overlap, lifecycle and non-light ordering tests remain applicable. These local checks do not qualify Home Assistant 2026.10 or physical-device behavior.

## Release package refresh, 2026-10-17

Integration `0.3.1-s1.experimental.6`, paired with runtime `0.4.1-s1.experimental.6`, is prepared from reviewed source commit `0f4ff70` (implementation `c50fe57`). Implementation files, translations and tests are unchanged. This refresh updates candidate documentation, publication provenance and pinned package/source inventories, then builds a deterministic manual ZIP. No installation, authentication, dependency installation, publication or newly supported Core range is claimed.


## Historical input documentation and modification notices

# Integration license and modifications

The integration is distributed under the MIT License in `LICENSE` and `custom_components/eufy_sdk/LICENSE`. Original copyright and license text are preserved without replacement. Derived work credits remain in README.md.

Historical baseline `0.3.1.dev1` is maintained by `genomez`, independently of upstream. Changes from the public S1 source preview are fork/install metadata, installation/compatibility/rollback documentation, reproducible packaging, and a narrow explicit endpoint reconfigure flow with translated UI and synthetic native-framework tests. The reconfigure flow preserves the existing entry and registry identities, validates connection/authentication before endpoint changes, rejects other-entry endpoint collisions and closes removed/failed validation connections.

No SDK/bridge runtime, bundled third-party Python library, native binary, add-on data or Core overlay is added by this integration package. Optional frontend assets are outside the integration artifact. Its prepared paired container has separate notices/provenance requirements.

Historical candidate `0.3.1.dev2` is based on public baseline commit `8bfeaae54aae1f393fa4da4cb616440c22086a76`. Its narrow detection-mask safety adaptation follows upstream commit `c59b3d93cde9f5e889cf10950b129ce1c389bba5` (mega-yfue/ha-eufy-sdk 0.5.1), retaining numeric masks and existing reconciliation while refusing unsafe values. Malformed/nonfinite conversions are handled and errors omit raw reports. Only version/package metadata, current candidate documentation/provenance and corresponding synthetic regressions accompany that implementation. This artifact was prepared offline; publication or packaging establishes no new runtime acceptance or supported Core range.

Local companion candidate `0.3.1-s1.experimental.6` incorporates integration development through `3c53503` above public `0.3.1.dev2` commit `6d4402dca70c24560cc48860dd6affbae632f00d`. It adds native T9000 WebRTC signaling gated by bridge hello capability, preserves busy/releasing admission errors, debounces contrary floodlight reports for 8 seconds within a maximum 30-second command-settling window while retaining post-write reconciliation, and improves storage-attempt and enum presentation. Matching runtime `0.4.1-s1.experimental.6` is prepared separately. Synthetic tests and source preparation establish neither installation nor physical-device/media acceptance.

## Upstream integration ports, 2026-10-16

Substantial portions of `custom_components/eufy_sdk/preload.py`, `repairs.py`, the battery-worker/addition methods in `camera.py`, English preload issue strings, and `tests/test_camera_battery_stream.py` / `test_preload_repair.py` derive from mega-yfue/ha-eufy-sdk commits `bde4a566ea8549543b2c3346a077f91fdc106069` and `2ee7e77752340a87d54064ecc4b923165e15ddf0`. Alarm/arming missing-data guards adapt `3d4dd6b2e42a7150f1a7f1a4541cd7c6ca9c5702`; setup-event regression tests exercise the composite fork's existing callbacks. The code is adapted to the fork's constructor, missing-data lookup, native T9000 inheritance and synthetic fixtures. English issue strings are added without changing other translation values; that file's line endings are normalized to LF.

Copyright (c) 2026 mega-yfue. These upstream portions remain under the MIT License. The complete original copyright, permission grant, inclusion condition and warranty disclaimer are preserved in both `LICENSE` and `custom_components/eufy_sdk/LICENSE`, included in the deterministic package. No upstream release equivalence or endorsement is implied. Existing fork notices, native WebRTC and floodlight settling behavior are retained.

## Local integration review, 2026-10-17

Changes above local base `5833e03bca08ef98b8f749ba5ef38c0bb4bc0c8f` finish the 2026-10-16 `integration-siren-actions.patch` proposal: siren creation, availability and direct commands require a complete bound siren action descriptor; sounding state uses reported booleans only. Additional validation rejects malformed action members, duplicate descriptors and mismatched capability/accessor namespaces. The SDK remains responsible for supported hardware and command routing; no model allowlist is copied here.

Doorbell events retain the legacy `pressed` type and also publish Home Assistant's standard `ring` type, with one state write per type. Storage presentation reuses a validated observation's UTC datetime and skips validation/attempt-diagnostic work while disconnected. Other warned binary/push/select getters retain their existing bounded scalar reads. Synthetic regression and timing checks cover these paths. The offline runner adapts the retained local no-I/O test-loop approach; no runtime dependency is added.

Changed Python source/test/helper files carry dated modification notices. Original copyright, MIT license and upstream attribution remain intact. The reviewed runtime source remains unchanged in the local release candidate. Its deterministic packaging and current version are recorded below; source review does not establish Home Assistant 2026.10 qualification or physical-device acceptance.

## Floodlight pending-success presentation, 2026-10-17

Changes above local base `74ad50a` make a successful latest `light` property write present its requested state within the existing 30-second settling window, including a successful bridge response that is awaiting late device confirmation. Fresh contrary reports or observation receipts received during the RPC start the existing 8-second correction timer when the call succeeds. Unchanged real reads still update the shared cache and receipt timestamp; later observations or the settling deadline restore the last real state. Generic property report-ordering and latest-write ownership safeguards remain in place. No new wire metadata or runtime dependency is added.

Six added offline test items and two added subtests cover pending-equivalent success, unchanged contrary readings before and after RPC completion, matching observations and the no-read deadline. Existing overlap, lifecycle and non-light ordering tests remain applicable. These local checks do not qualify Home Assistant 2026.10 or physical-device behavior.

## Release package refresh, 2026-10-17

Integration `0.3.1-s1.experimental.6`, paired with runtime `0.4.1-s1.experimental.6`, is prepared from reviewed source commit `0f4ff70` (implementation `c50fe57`). Implementation files, translations and tests are unchanged. This refresh updates candidate documentation, publication provenance and pinned package/source inventories, then builds a deterministic manual ZIP. No installation, authentication, dependency installation, publication or newly supported Core range is claimed.

# S1 experimental.18

Update the add-on and integration together, then restart Home Assistant after the add-on is running.

| Component | Version |
| --- | --- |
| Add-on | 0.4.1-s1.experimental.18 |
| Bridge | 0.3.1-s1.experimental.18 |
| Home Assistant integration | 0.3.1-s1.experimental.18 |
| SDK | 0.2.1-s1.experimental.18 |

## Devices and live view

- During a slow Eufy cloud refresh, the bridge can answer from the last complete device list after about eight seconds. The refresh continues in the background. A live check recorded 23 retained replies during a slowdown, with no unavailable entities among the 597 checked.
- T8426 floodlights gain a preset selector. Moving to saved positions 1–4 was verified live on a T8426 paired with a T9000.
- T9000 live view can recover pictures that arrive out of order. The H.264 transcode on bound T9000 routes preserves frame timing instead of padding with duplicate frames and defaults to a 2 Mbit/s bitrate cap. The Home Assistant add-on uses that default. Standalone bridge operators can change it with the `EUFY_T9000_LIVEVIEW_BITRATE` container environment variable.
- During setup, Home Assistant retries the whole integration after three bridge communication failures fetching device properties, or if a property request still has a communication failure on retry.
- Diagnostics add retained device-list counts, live-view timing and picture recovery counters, and late light-confirmation outcomes.

## Entity visibility on upgrade

The integration hides selected controls that the Eufy app omits for exact camera models paired with a T9000. That includes Image Flip for T8134, T8170 and T8214, and Recording Duration, Recording Interval, Working Mode and Auto Stop Recording for T8416, T8425 and T8426.

On an existing installation, the once-only audit hides eligible visible entries and leaves their enablement as it was. It leaves existing user hides and disables in place and preserves earlier audit decisions and releases. The audit deletes no entities.

On T9000 setups, newly registered entries that start hidden and disabled include the app-absent controls above, Recording Mode, Power Source, HomeBase alarm tone, Motion Light Mode, Motion Light Duration on T8425 and T8426, Sound Detection Type, and the Last event refresh button. The same default applies to Sound Detection and its sensitivity on reviewed paired models other than T8416, and to Solar Charging where the audit identifies no solar power.

To bring a control back, find it under Settings → Devices & services → Entities, include hidden or disabled entities in the filters, then make it visible and enable it if needed. An administrator can also run `eufy_sdk.release_audit_hides` for the integration entry to clear audit-owned hides and registration disables in bulk. Set `app_control_absences_only: true` to limit it to app-absent controls.

Rolling back to .17 keeps these visibility and enablement settings. Restore the backup or change them under Entities.

## Known limits

On a SoloCam E30 (T8171) behind a T9000, Image Flip can change the pan/tilt aim without reliably setting picture orientation. Avoid using it to correct orientation.

Playback is silent. Multi-lens cameras show one view. Simultaneous edits in the Eufy app can race shared-setting writes.

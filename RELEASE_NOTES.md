# S1 experimental.21

Update the add-on and integration together, then restart Home Assistant after the add-on is running.

| Component | Version |
| --- | --- |
| Add-on | 0.4.1-s1.experimental.21 |
| Bridge | 0.3.1-s1.experimental.21 |
| Home Assistant integration | 0.3.1-s1.experimental.21 |
| SDK | 0.2.1-s1.experimental.21 |

Settings whose first value arrives after startup now get their entities without an integration reload.

After a long outage, the bridge reuses known device models following automatic sign-in. Devices that are ready can refresh their light status and other state while the remaining models are prepared in the background. This passed offline tests. Recovery during a natural outage is still unverified.

- **`rtc_renewal_burst_pause`** defaults to **true**. It briefly defers routine RTC renewal during a burst of grant-only commands when owner proof is recent and the remaining lease allows it.
- **`rtc_outage_retry_cap`** defaults to **false**. Turn it on to cap the wait between outage recovery attempts at 120 seconds, down from 300 seconds.

Diagnostics report renewal pauses, connection signaling traffic, and whether the shorter outage retry cap is enabled.

## Known limits

Lens zoom restores the last displayed level. If zoom changed or the camera was power-cycled while Home Assistant was down, the restored display can be out of date. The camera does not provide a separate zoom read-back.

Occasionally a HomeBase stops answering new connections. It may recover on its own. Opening a live view in the Eufy app can also restore connectivity.

Playback remains silent. Some cameras combine both lenses in one live picture, and Home Assistant provides one live stream per camera. On the SoloCam E30 (T8171) paired with a T9000, Image Flip can move pan or tilt without reliably setting picture orientation.

## Rollback

Roll back the add-on and integration together to experimental.20, then restart Home Assistant. Lens zoom and View Mode remain available.

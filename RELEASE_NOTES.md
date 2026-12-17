# S1 experimental.21

Update the add-on and integration together, then restart Home Assistant after the add-on is running.

| Component | Version |
| --- | --- |
| Add-on | 0.4.1-s1.experimental.21 |
| Bridge | 0.3.1-s1.experimental.21 |
| Home Assistant integration | 0.3.1-s1.experimental.21 |
| SDK | 0.2.1-s1.experimental.21 |

Settings whose first value arrives after startup now get their entities without an integration reload. If startup had temporarily disabled one of those entities, such as Privacy, Home Assistant may reload the integration once, about 30 seconds after it returns.

After a long outage, the bridge reuses known device models following automatic sign-in. Devices that are ready can refresh their light status and other state while the remaining models are prepared in the background. This passed offline tests. Recovery during a natural outage is still unverified.

- **`rtc_renewal_burst_pause`**. When three connection renewals in a row are accepted by the HomeBase but never completed, the bridge skips the next two attempts so the working connection is left alone for longer. On by default.
- **`rtc_outage_retry_cap`**. During an outage, waits at most 120 seconds between reconnect attempts, down from 300. It only has an effect when `rtc_state_refresh_ms` is on and below 300000, and waits are never shorter than that interval. Off by default.

Diagnostics report renewal pauses, connection signaling traffic, and whether the shorter outage retry cap is enabled.

## Known limits

Lens zoom restores the last displayed level. If zoom changed or the camera was power-cycled while Home Assistant was down, the restored display can be out of date. The camera does not provide a separate zoom read-back.

Occasionally a HomeBase stops answering new connections. It may recover on its own. Opening a live view in the Eufy app can also restore connectivity.

Playback remains silent. Some cameras combine both lenses in one live picture, and Home Assistant provides one live stream per camera. On the SoloCam E30 (T8171) paired with a T9000, Image Flip can move pan or tilt without reliably setting picture orientation.

## Rollback

Roll back the add-on and integration together to experimental.20, then restart Home Assistant. Lens zoom and View Mode remain available.

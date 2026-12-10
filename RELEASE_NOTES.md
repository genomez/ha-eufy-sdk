# S1 experimental.19

Update the add-on and integration together, then restart Home Assistant after the add-on is running.

| Component | Version |
| --- | --- |
| Add-on | 0.4.1-s1.experimental.19 |
| Bridge | 0.3.1-s1.experimental.19 |
| Home Assistant integration | 0.3.1-s1.experimental.19 |
| SDK | 0.2.1-s1.experimental.19 |

## Camera view modes

Home Assistant creates a visible, enabled **View Mode** select for these cameras paired with a T9000 HomeBase S1.

| Camera | Choices |
| --- | --- |
| T8425 | Single View or Dual View |
| T8416 | Single View or Dual View |
| T8214 | Stacked, PiP top-left, PiP top-right, PiP bottom-left or PiP bottom-right |

On the T8425, Dual View was observed as one 960×1080 picture with the wide view above the telephoto view. On the T8416, Dual View combines both lenses in one picture. The Eufy app may still show the previous mode after a change from Home Assistant. In one T8425 test, snapshots resumed about two and a half minutes after the change.

Before rolling back to .18, use Home Assistant to set **Single View** or restore the original PiP layout. The camera keeps the last mode set, even if the Eufy app shows a stale label. After rollback, Home Assistant lists the View Mode selects as no longer provided. You can delete them under Settings → Devices & services → Entities.

## Lens zoom

The Lens zoom select keeps its last known level across Home Assistant restarts, integration reloads, add-on restarts and camera outages, because the camera has no zoom read-back. The kept level is for display only and may be stale if the zoom changed in the Eufy app or the camera was power-cycled while the add-on or Home Assistant was down, or if Home Assistant stopped abruptly before its next periodic save; a newer camera report replaces it while the select is available. The first startup after upgrading may show Unknown until a zoom level is selected or reported. Only an explicit selection sends a zoom command.

## Setup and recordings

- When the bridge falls back to its saved device list, it uses the live model if it is available. This keeps model-specific controls consistent between live and retained lists.
- Home Assistant retries setup if the bridge loses its session while loading device properties. The retry fetches the device list and properties again.
- If the first attempt to load quick responses fails, the integration retries about 30 seconds, 2 minutes, 5 minutes and 10 minutes after that failure. If all retries fail, it logs a warning. You can press **Refresh quick responses** to try again.
- The bridge already logged recordings refresh errors in .18. It now logs them at most once a minute, with one shared limit across the bridge.

## Diagnostics

The bridge has a loopback-only View Mode observation route for the supported cameras. It shows the current camera-reported mode, recent numeric observations and the reason when no mode is available. A separate local read requests fresh station information.

## Known limits

Playback is silent. Supported cameras can combine both lenses in a single live picture in Dual View, Stacked or picture-in-picture, depending on the model. This release provides one live stream per camera. Simultaneous changes in the Eufy app can race with a change in Home Assistant.

On a SoloCam E30 (T8171) behind a T9000, Image Flip can change pan or tilt without reliably setting picture orientation. Avoid using it to correct orientation.

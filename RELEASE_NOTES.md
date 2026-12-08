# S1 experimental.19

Update the add-on and integration together, then restart Home Assistant after the add-on is running.

| Component | Version |
| --- | --- |
| Add-on | 0.4.1-s1.experimental.19 |
| Bridge | 0.3.1-s1.experimental.19 |
| Home Assistant integration | 0.3.1-s1.experimental.19 |
| SDK | 0.2.1-s1.experimental.19 |

## Camera view modes

Home Assistant now offers a **View Mode** select for these cameras paired with a T9000 HomeBase S1:

| Camera | Choices |
| --- | --- |
| T8425 | Single View or Dual View |
| T8416 | Single View or Dual View |
| T8214 | Stacked or picture-in-picture in the upper left, upper right, lower left or lower right |

Dual View delivers one 960×1080 picture with the wide view above the telephoto view. The Eufy app keeps displaying its previous selection after a change from Home Assistant. Snapshots and live view can pause while the camera switches modes. In one T8425 test, snapshots resumed after about two and a half minutes following a change in Home Assistant.

## Setup and recordings

- When the bridge falls back to its saved device list, it uses the live model if it is available. This keeps model-specific controls consistent between live and retained lists.
- Home Assistant retries setup if the bridge loses its session while loading device properties. The retry fetches the device list and properties again.
- Quick-response buttons can appear after setup. If the first attempt to load the list fails, the integration tries again after 30, 90, 180 and 300 seconds between attempts. A successful response, including an empty list, ends discovery.
- Recordings refresh errors now appear in the bridge logs. Repeated errors for a device view are logged at most once per minute.

## Diagnostics

The bridge has a loopback-only View Mode observation route for the supported cameras. It shows the current camera-reported mode, recent numeric observations and the reason when no mode is available. A separate local read requests fresh station information.

## Known limits

Playback is silent. Supported cameras can combine both lenses in a single live picture in Dual View, Stacked or picture-in-picture, depending on the model. This release provides one live stream per camera. Simultaneous changes in the Eufy app can race with a change in Home Assistant.

On a SoloCam E30 (T8171) behind a T9000, Image Flip can change pan or tilt without reliably setting picture orientation. Avoid using it to correct orientation.

# S1 experimental.20

Update the add-on and integration together, then restart Home Assistant after the add-on is running.

| Component | Version |
| --- | --- |
| Add-on | 0.4.1-s1.experimental.20 |
| Bridge | 0.3.1-s1.experimental.20 |
| Home Assistant integration | 0.3.1-s1.experimental.20 |
| SDK | 0.2.1-s1.experimental.20 |

## Lens zoom

Home Assistant offers a **Lens zoom** select with **1x**, **2x**, and **3x** on supported cameras paired with a T9000 HomeBase S1. The T8425 floodlight camera select is enabled by default. The T8416 and T8170 selects start disabled. Enable them individually in Settings → Devices & services → Entities to try them. If the camera reports a privacy property, zoom commands require it to report that privacy mode is off.

Home Assistant keeps the last displayed level across bridge reconnects, outages, and Home Assistant restarts, including when it saves while the camera is unavailable. The select follows subsequent reports and acknowledged changes. The camera does not provide a separate zoom read-back.

## Camera controls, push thumbnails and settings

- Pan and tilt controls now require hardware evidence. Cameras that showed them based solely on their name lose those controls.
- The SDK accepts a v1 push thumbnail for a camera only when the header names that camera or its HomeBase. The bridge exposes diagnostic counts for those checks.
- The bridge checks whether a recordings settings path is a regular file before testing its link count. An irregular file is reported as invalid, while a hard-linked regular file is reported as linked.

## Rollback

Set **Lens zoom** to **1x**, or to the intended level, before rolling back if you want to leave the camera at that setting. Roll back the add-on and integration together to experimental.19, then restart Home Assistant. The camera may retain the last level applied. Home Assistant lists the Lens zoom entities as no longer provided. You can remove those entries under Settings → Devices & services → Entities. The View Mode selects from experimental.19 remain available.

## Known limits

Occasionally a HomeBase stops answering new connections. It may recover on its own. Opening a live view in the Eufy app can also restore connectivity.

Playback remains silent. Some cameras combine both lenses in one live picture, and Home Assistant provides one live stream per camera. On the SoloCam E30 (T8171) paired with a T9000, Image Flip can move pan or tilt without reliably setting picture orientation.

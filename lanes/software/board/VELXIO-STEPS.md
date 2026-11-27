# Run the room node in Velxio

Tested by Claude in the user's Chrome on 2026-11-28:
- Example used: https://velxio.dev/example/seeed-round-display-clock (XIAO ESP32-S3 Sense + 1.28" round screen GC9A01 + camera).
- My sketch compiled (about 100 s, Velxio builds on a server), ran, the screen showed the states
  occupied (red) -> empty, camera LOCKED (orange) -> camera OPEN (green) after EMPTY_MS (20 s for the test, 10 min for real).
- The camera needs a picture: Velxio's camera button asks Chrome for the webcam, so the simulated camera is your real webcam.
  Allow it, point it at an empty background BEFORE the sketch starts (that is the morning photo), then put an item in view.
- Not tested yet: the item result on screen (waiting for a camera picture), posting to the laptop site.

How to repeat:
1. Open the example link above. Replace the sketch with: lines 1-69 of the example (up to `static RoundDisplay tft;`), plus `#include "esp_camera.h"` after `#include <SD.h>`, plus the code of `room_node_velxio.ino` in this folder.
2. Press the green play button. Wait for "Compilation successful".
3. Serial monitor: "state empty long enough, camera open", then `object_flag x_m=.. y_m=.. box=..` or "nothing new".

`room_node.ino` (the Wi-Fi + HTTP version that posts to the site) is not run yet. Velxio's Wi-Fi is virtual and may not reach your Mac; use a tunnel (`cloudflared tunnel --url http://localhost:8080`) or run `python3 board/board_sim.py http://localhost:8080` instead.

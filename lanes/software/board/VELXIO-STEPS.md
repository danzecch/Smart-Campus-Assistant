# Run the room node in Velxio

Tested by Claude in the user's Chrome on 2026-11-28:
- Example used: https://velxio.dev/example/seeed-round-display-clock (XIAO ESP32-S3 Sense + 1.28" round screen GC9A01 + camera).
- My sketch compiled (about 100 s, Velxio builds on a server), ran, the screen showed the states
  occupied (red) -> empty, camera LOCKED (orange) -> camera OPEN (green) after EMPTY_MS (20 s for the test, 10 min for real).
- The camera needs a picture: Velxio's camera button asks Chrome for the webcam, so the simulated camera is your real webcam.
  Allow it, point it at an empty background BEFORE the sketch starts (that is the morning photo), then put an item in view.
- Item test (user's webcam, empty background then an item): screen showed NEW ITEM FOUND, serial `object_flag x_m=3.00 y_m=4.08 box=68,76,24,44`. Whether the box matched the item was not checked against a ground truth.
- Not tested yet: posting to the laptop site, person gate (stub).

How to repeat:
1. Open the example link above. Replace the sketch with: lines 1-69 of the example (up to `static RoundDisplay tft;`), plus `#include "esp_camera.h"` after `#include <SD.h>`, plus the code of `room_node_velxio.ino` in this folder.
2. Press the green play button. Wait for "Compilation successful".
3. Serial monitor: "state empty long enough, camera open", then `object_flag x_m=.. y_m=.. box=..` or "nothing new".

`room_node.ino` (the Wi-Fi + HTTP version that posts to the site) is not run yet. Velxio's Wi-Fi is virtual and may not reach your Mac; use a tunnel (`cloudflared tunnel --url http://localhost:8080`) or run `python3 board/board_sim.py http://localhost:8080` instead.

## Door flow (new design: camera outside next to the door, a person shows the found item)
`room_node_velxio.ino` is now the door camera. Tested in Velxio with the webcam: while the room is busy the button gives "REFUSED room busy";
after the empty time the screen turns green "show the item READY"; the button (type `s` in the serial box) takes a photo: serial `photo taken, bytes=19200 avg_brightness=..`, screen "PHOTO SENT".
Sending the photo to the kiosk (`POST /api/found`) is done by `board/board_sim.py` (run_door), not yet by the sketch. The room-camera version (frame difference) stays in `board_logic.py` + `room_node.ino` as the alternative.

## Connect the simulator to the website (bridge)
Velxio tab (https://velxio.dev) -> your kiosk on http://localhost:8080, through your own browser. No tunnel, nothing public.
1. Update and start the kiosk on your Mac: `cd ~/hackathon-template && git pull && .venv/bin/python lanes/software/kiosk_server.py 8080` (allows calls from velxio.dev only, set KIOSK_CORS_ORIGINS to change).
2. Open the Velxio example, paste `room_node_velxio.ino` as described above, press play.
3. Paste `board/velxio_bridge.js` in the Velxio tab console (Chrome may ask to allow local network access: Allow).
4. Open http://localhost:8080 in another tab. The live strip shows the simulated room state. Serial box: `e` room empties, `o` someone enters, `s` button. After the gate, `s` sends the photo and the item appears in the list.

## Live test 2026-11-28 (Velxio tab -> bridge -> kiosk on the Mac)
- Autostart installed (launchd agent). The Mac pulls new code within 30 s and restarts the kiosk.
- Kiosk tab shows the simulated room state ("K1.07 empty, camera locked, simulated"), posted by the bridge (HTTP 200).
- Button `s` after the gate: the JPEG from the simulated camera (webcam, QVGA) reached the kiosk through the bridge; the kiosk answered `no_item` (HTTP 422) for that frame. Not yet checked what the camera saw. Next: hold the item close and large, press `s` again.

## Room camera that waits for the server (Sat 21:40) - `room_camera_velxio.ino`
New design: the board does not decide "empty". The campus site (Wi-Fi CSI) does and tells the kiosk (camera=open). The sketch takes the BEFORE photo at start, and the AFTER photo only when it gets `c` (server confirmed empty). `velxio_bridge.js` sends `c` for the server (polls /api/room_states), forwards @@BEFORE/@@AFTER to /api/room_photo (auto:true) and sends a heartbeat so the kiosk's own simulated camera stays off.
- Checked here: kiosk side (heartbeat, auto photos -> waiting items -> booker email -> guard at end of day) in tests/test_autoscan.py.
- NOT checked: compiling and running this sketch in Velxio (pressing play sent the tab to a Google sign-in, needs you) and the bridge typing `c` into the serial box (its selector is a guess).

### Live result (Sat 21:25, Velxio in Chrome, kiosk on the Mac)
- Compiled (about 95 s) and ran. Screen: waiting for SERVER. BEFORE photo (6017 bytes) reached the kiosk (reference_saved).
- The campus decision was STOOD IN for by a direct POST of room_state empty + camera open (the real 10 empty minutes were skipped). The bridge then typed `c`, serial said "server says: room empty, camera open", the board took the AFTER photo (6392 bytes), the kiosk flagged it (source esp_sim), campus_app logged 4 lost items and 4 booker emails (skipped: demo address).
- Problem: 4 items were flagged although nothing was put in front of the camera. The webcam picture shifts between the two photos (exposure, noise), so the frame-difference gives false items. Needs a steady camera or a stricter threshold. Not fixed.
- Test items are now in the campus lost list (Z.1.09) and waiting on the kiosk.

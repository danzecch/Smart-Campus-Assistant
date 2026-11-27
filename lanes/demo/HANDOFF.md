# demo handoff
## What exists
- `site.html` (template) + `build_site.py` -> `dist/index.html` (open in Chrome, no server needed).
- Data in contract format: room_state (6 rooms), booking, object_flag (from lane software) with crops.
- Demo clock: Sat 28 Nov 14:22 Vienna time. K1.07 is the ghost booking (booked 14:00 to 16:00, empty 22 min). Items: bottle K1.03, book K2.11, yellow object K1.07 (detector said unknown, shown honestly).
## How to run
`bash lanes/demo/run_demo.sh` (build + 48 checks). Needs python3, playwright and Chrome for the browser checks (contract checks run without).
## Untested
- Real room_state from lane hardware (the page reads constants in build_site.py).
- Projector resolution and a live board. Open the page full screen before the demo.
## Next
- Lane hardware: when real `room_state` JSON lines exist, load them in build_site.py instead of ROOMS.
- Lane pitch: the screens to record are the Assistant tab (beat 1 to 3) and the 3D map.

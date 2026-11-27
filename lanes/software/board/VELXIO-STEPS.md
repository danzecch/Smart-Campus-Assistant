# Run the room node in Velxio (needs a human, I could not run it)

Status: `board_logic.py` is tested (9 checks, 7 of 9 fixed-camera scenes). `room_node.ino` is the same logic in C++ but has NOT been compiled or run. Expect small fixes.

1. Open https://velxio.dev/xiao-esp32s3-sense-simulator/ and choose Arduino C++.
2. Paste `board/room_node.ino`. Copy the camera pin map from Velxio's own camera example into `setup()` (the `camera_config_t c` is empty here).
3. In the simulator camera panel, upload `testdata/base_cup_0.jpg` first (empty room). The sketch grabs it as the morning photo at start.
4. Switch the camera image to `testdata/scene_cup_0.jpg` (same room with a cup). Set `EMPTY_MS` to `20000` for a quick test.
5. Open the Serial monitor. Expect `POST /api/room_state -> 200` every 10 s, then one `POST /api/flag -> 200` after the room has been empty long enough.
6. Network: Velxio's Wi-Fi is virtual (Velxio-GUEST). It may NOT reach `localhost` on your Mac. If `POST` returns -1, you need a public tunnel to the laptop (for example `cloudflared tunnel --url http://localhost:8080`) and put that URL in `SITE`. Tell me the result and I will adapt.
7. If it cannot reach the laptop at all: run `python3 board/board_sim.py http://localhost:8080` instead. Same logic, same site, honest label "board logic simulated on the laptop".

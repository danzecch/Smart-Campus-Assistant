# Velxio proof test: CSI presence on the simulated XIAO ESP32-S3 Sense

The simulated board downloads recorded CSI from your laptop, runs the presence model **on the
device**, decides occupied or empty over 30 s, and takes a camera photo when the room turns empty.

```
laptop: replay_server.py  --(2-s CSI windows over Wi-Fi)-->  Velxio XIAO: model + 30-s decision
        status page        <--(results, photos)------------   (xiao_csi_presence.ino)
```

## Files
| File | What |
|---|---|
| `xiao_csi_presence/xiao_csi_presence.ino` | The sketch (single file). The model is the block between `CSI_FEATURE_BEGIN/END`. |
| `replay_server.py` | Laptop server: CSI windows, receives results/photos, status page at `/` |
| `replay_data/*.i16` | Your recordings, magnitude × 10 as int16 (made by `export_replay.py`) |
| `test_feature_parity.py` | Compiles the sketch's model block on the laptop and checks it against Python |
| `sim_device.py` | Laptop stand-in for the board (same protocol and C code), for testing without Velxio |

## Already verified on the laptop
- Sketch model code vs. Python: max difference **6 × 10⁻⁶**. 30-s decisions on all 4 recordings: **48/48 correct**.
- Server + stand-in device end to end: switched to empty at window 20; device said EMPTY at window 26 (12 s) and sent the photo.
- **Not verified yet:** compiling and running the sketch in Velxio (no Arduino toolchain here), emulator speed, the camera.

## Run it

1. **Start the server** (needs Python + numpy):
   ```bash
   python replay_server.py --port 8000
   ```
   Open http://127.0.0.1:8000 for the status page and scenario buttons.

2. **Connect the simulator to your laptop.** Pick one:
   - **A. Velxio local gateway (Maker plan):** download `velxiogw` from github.com/velxio/velxiogw/releases, run `./velxiogw`, and enter its pairing code in the editor's Wi-Fi panel (use Chrome, not Safari). Keep `SERVER = "http://host.velxio.internal:8000"`.
     If the board can't reach the server, restart it with `--host 0.0.0.0`.
   - **B. Free: a public tunnel.** For example, `cloudflared tunnel --url http://localhost:8000` prints an `https://….trycloudflare.com` URL. Set `SERVER` to that URL. The sketch handles https, but TLS is slower in the emulator. Anyone with the URL can reach the server while the tunnel runs.

3. **Velxio:** create a *XIAO ESP32-S3 Sense* project, paste the `.ino`, and set `SERVER`. Turn on the camera with the Camera button (webcam or uploaded image). Then run it and open the Serial Monitor (115200).

4. **Demo:** on the status page, switch `occupied_b` → `empty_b`. Within about 15–30 s the device says EMPTY and posts a photo.

## What to read from the Serial Monitor (the three open questions)
```
[occupied_b] seq=12 feat=+1.162 p=0.98 p30=0.97 -> OCCUPIED | download 850 ms, model 2100 us, heap 251000
Camera: 640x480 JPEG, 23104 bytes (room_empty)
```
1. **Speed:** if `download` is under ~2000 ms, the board keeps up with real time (one window = 2 s of data). Slower is still fine for the demo; it just replays slower than real time.
2. **Gateway/tunnel:** do `GET /window` and the result posts succeed?
3. **Camera:** the init line, the resolution, and whether the photo shows up on the status page.

## If something fails
- `Camera: init FAILED`: set `#define ENABLE_CAMERA 0`. Presence still works, and we fix the camera separately.
- Compile error on `camera_config_t` fields: the camera library version differs. Send me the error.
- `GET /window -> -1`: the board can't reach the server. Check the gateway pairing / tunnel URL.
- Velxio rewrites every Wi-Fi name in code to `Espressif` (blank password). That's expected.

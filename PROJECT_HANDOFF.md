# Project handoff: Smart Campus Room Assistant (CSI presence + room booking website)

> Written for a Claude agent that has to **merge this work into an existing GitHub repo**, where a teammate already runs
> a server on a private machine and is working on camera input. Read this first, then `campus_app/README.md` and
> `csi_ml/RESULTS.md` for details.

## 1. What the project does (one paragraph)
Infineon hackathon, "Smart Campus Room Assistant". A XIAO ESP32-S3 Sense board detects whether a room is occupied from
**Wi-Fi CSI** (channel state information). There was no Live Lab slot, so the board runs in the **Velxio simulator**, and
**recorded real CSI** (from `cleaned_data/`) is replayed to it as if it came from the radio. The board computes a presence
score on the device and reports OCCUPIED/EMPTY. A **FastAPI website** (modeled on the AAU Klagenfurt library room booking)
shows all rooms, a calendar, door displays with QR booking, lost & found and an admin backend. If a room is **booked but
the board sees nobody for 5 windows in a row (10 s)**, the booking is released as a **ghost booking** and the booker gets
an email. Status: **everything works end to end** (Velxio board → MQTT → website → Gmail emails).

## 2. Architecture

```
 cleaned_data/*.csv ──export_replay.py──▶ csi_ml/velxio_test/replay_data/*.i16   (recorded CSI, int16 = magnitude×10)
                                                   │
                     campus_app (FastAPI, port 8000) reads them
                                                   │  every 2 s publishes one 2-s CSI window
                                                   ▼
                         MQTT broker.hivemq.com:1883, topic prefix <MQTT_TOPIC>
              <TOPIC>/csi  (website → board, binary)      <TOPIC>/result (board → website, JSON)
              <TOPIC>/hello (board → website, "board online")
                                                   │
                                                   ▼
             Velxio XIAO ESP32-S3 sketch: csi_ml/velxio_test/xiao_csi_mqtt/xiao_csi_mqtt.ino
             feature → logistic regression → 30-s rolling average → occupied 0/1
                                                   │
                                                   ▼
             website: logic.board_result() → ghost rule → release + email → calendar/door display update
```

Why MQTT: the simulator's HTTP through tunnels (localhost.run, Cloudflare, Pinggy) was unstable (throttling, TLS errors,
link rotation). With MQTT the board needs **no URL of the server**, only the public broker and the shared topic.

## 3. CSI presence model (`csi_ml/`)
- Data: 4 recordings (empty / 1 person, 10 min and 3 min), ~20 packets/s, 980 subcarriers. **Magnitude only** (phase was useless).
- Feature per **2-s window** (40 packets): average the 980 subcarriers into **49 groups of 20**, per group take the DFT
  energy in **0.5–3 Hz (slow, body motion)** ÷ **5–10 Hz (fast, noise)**, take the **median over groups**, then `log`.
  Self-normalizing: it cancels each session's noise level (that is what broke the first models).
- Model: logistic regression on that one number (`MODEL_COEF`, `MODEL_INTERCEPT` in the sketch, from
  `csi_ml/results/final_model.json`). Room decision = mean of the last `CSI_HORIZON = 15` windows (30 s) > 0.5.
- Results: 2-s windows 81 %, 30-s decision 100 % on both cross-session splits. **Caveat:** only 2 sessions per class.
- Scripts: `experiment.py` (v1, failed), `experiment_v2.py` (final), `experiment_cnn.py` (unstable). Full write-up: `csi_ml/RESULTS.md`.

## 4. Board sketch (`csi_ml/velxio_test/xiao_csi_mqtt/xiao_csi_mqtt.ino`)
- Paste into Velxio (board: XIAO ESP32-S3 Sense). Wi-Fi SSID `Velxio-GUEST`.
- Config at the top: `MQTT_HOST "broker.hivemq.com"`, `TOPIC "<same as MQTT_TOPIC in .env>"`, `ROOM`.
- Contains its **own mini MQTT 3.1.1 client** (QoS 0) because Velxio has no PubSubClient library.
- Message on `<TOPIC>/csi`: 4-byte seq + 40 packets × 49 group means as int16 = **3924 bytes** ("g49" compact format).
- Publishes JSON on `<TOPIC>/result`: `{room, seq, feature, p, p30, occupied, cpu_us, heap}` (`occupied` is -1 until 5 windows are in).
- **Arduino gotcha:** all `typedef`s must be above the first function (the IDE inserts prototypes there). The block
  order is MQTT_TYPES → CSI_FEATURE → MQTT_MINI functions. `test_arduino_compile.py` reproduces the error.
- The 30-s rolling average means the board needs some time before it says EMPTY. Lower `CSI_HORIZON` for a faster demo.
- Older HTTP version: `xiao_csi_presence/` + `replay_server.py` (superseded, kept for reference).

Test helpers in `csi_ml/velxio_test/`: `sim_mqtt_device.py` (stand-in board over MQTT, runs on a laptop),
`sim_device.py` (HTTP stand-in), `test_feature_parity.py` (Python vs C feature match), `test_mqtt_mini.py`, `test_arduino_compile.py`.

## 5. Website (`campus_app/`)
Stack: FastAPI + SQLite + vanilla HTML/JS/CSS (no build step), `segno` for QR codes, `smtplib` with the certifi CA bundle,
`paho-mqtt`, `python-dotenv`. Requirements: `campus_app/requirements.txt`.

| File | Role |
|---|---|
| `app.py` | All routes; loads replay data; `handle_result()` (board result → logic, keeps the last ~8 min for the chart); starts the MQTT link |
| `logic.py` | Rules and state: booking validation, `room_status()`, `board_result()` (ghost rule), `release_ghost()`, still-here hold, lost items |
| `db.py` | SQLite schema + demo seed. Tables: rooms, bookings, room_state, events, lost_items, settings, emails. `CAMPUS_DB` env overrides the path |
| `mailer.py` | Sends emails via SMTP in a thread, logs every email to the `emails` table (admin outbox). Skips `example.com` addresses |
| `mqtt_link.py` | paho client: publishes a CSI window every `MQTT_PACE` s (2.0), receives results and hello |
| `tunnel.py` | Optional: localhost.run SSH tunnel for phones/QR; posts the new public link to `/api/admin/public-link` |
| `static/common.js` | Shared header (clock, A+ zoom, DE/EN), i18n dictionary, booking modal, toasts, SVG sensor chart |
| `static/*.html` | `index` (rooms + calendar), `map` (floor map + live chart), `display` (door tablet), `book` (QR mobile page), `lost`, `admin` |

Rules (constants in `logic.py`): 30-min slots, max 4 h (`MAX_HOURS`), up to 5 days ahead (`DAYS_AHEAD`), bookable 24/7
(`OPEN_H, CLOSE_H = 0, 24`), `WINDOW_S = 2`, `EMPTY_WINDOWS_TO_RELEASE = 5`, `HOLD_MINUTES = 10` ("I'm still here" button
on the door display pauses the release).

Ghost rule (`logic.board_result`): only for the room the board is assigned to (admin dropdown "Board is installed in",
default Z.1.09). Counts consecutive `occupied == 0` results during an active booking; resets on `occupied == 1`, a new
booking, or an active hold. At 5 → booking `status='released'`, `released_at` set (original end time kept so it stays
visible, crossed out, on the calendar), event logged, booker emailed.

Important endpoints:
- Board (HTTP fallback): `GET /window`, `POST /result`, `POST /snapshot` (raw JPEG body → `data/uploads/`)
- Public: `/api/now`, `/api/rooms`, `/api/rooms/{id}`, `/api/bookings` (GET/POST), `/api/qr/{id}.svg`, `/api/lost`,
  `/api/lost/{id}/claim`, `/api/sensor/history`, `/api/events/recent`, `/api/rooms/{id}/still-here`, `/cancel/{token}`
- **Lost item upload (camera integration point):** `POST /api/lost-items`, multipart: `room`, `image` (jpg/png),
  optional `label`, `confidence`, `notify`. Saves the photo, links it to the last booking of that room, emails that booker, shows it on `/lost`.
- Admin (header `X-Admin-Key` or `?key=` if `ADMIN_KEY` is set): `/api/admin/overview`, `/scenario` (switch replayed
  recording: "CSI recording: 1 person" / "empty room"), `/public-link`, `/board-room`, `/bookings/{id}/cancel`,
  `/lost/{id}/status`, `/test-email`

Data: `campus_app/data/campus.db` (delete it to reseed demo bookings), photos in `campus_app/data/uploads/`.

## 6. Configuration (`campus_app/.env`, template `campus_app/.env.example`)
`PUBLIC_BASE_URL` (used in QR codes and email links; the DB setting `public_url` overrides it), `SMTP_HOST/PORT/USER/PASSWORD`,
`MAIL_FROM` (currently a Gmail account with an **app password**), `ADMIN_EMAIL`, `ADMIN_KEY`, `MQTT_HOST`, `MQTT_PORT`,
`MQTT_TOPIC` (must equal `TOPIC` in the sketch).

**Never commit `.env`** (it holds the real SMTP password). Ask the human to fill it in on the server.

## 7. Run
```bash
python3 -m venv .venv && .venv/bin/pip install -r campus_app/requirements.txt
cd campus_app && cp .env.example .env    # human fills in secrets
../.venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8000
```
Optional for phones on a laptop: `../.venv/bin/python tunnel.py`. On a **private server with a public address or domain**
no tunnel is needed: set `PUBLIC_BASE_URL` to that address (or paste it in Admin → Public link) and run uvicorn with
`--host 0.0.0.0` (or behind nginx). The app expects `../csi_ml/velxio_test/replay_data/` relative to `campus_app/`.

Demo: open `/display/z-1-09` and `/admin`; in Admin click "CSI recording: empty room" → after ~5 empty windows the booking
is released, the door display shows "Room freed", the email is sent. "I'm still here" on the door display holds it 10 min.

## 8. Merging into the existing repo: notes for the agent
1. **Copy:** `campus_app/` (without `.env`, `data/campus.db`, `data/uploads/*`, `__pycache__/`), `csi_ml/`
   (scripts, `results/`, `velxio_test/` incl. `replay_data/*.i16`, ~58 MB, which the server needs), `cleaned_data/` only if
   retraining is wanted (~1 GB of CSVs, too big for normal GitHub: use Git LFS or leave it out), `vision_tests/CAMERA_PLAN.md` and `RESULTS.md`.
2. **Do not copy:** `.venv/`, `.env`, the database, `vision_tests/*.pt` (YOLO weights, large; re-download instead),
   the Infineon reference folders (`board/`, `chip/`, `application-notes/`, `code-examples/`, `live-lab/`, `training/`, `tools/`).
3. Add a `.gitignore` with: `.env`, `.venv/`, `__pycache__/`, `campus_app/data/campus.db`, `campus_app/data/uploads/`, `*.pt`.
4. If the other repo already has a server: **don't run two web servers for the same thing.** Either mount this FastAPI app,
   or keep it as its own service and connect the camera side to it via HTTP. Check for port conflicts (8000).
5. **Camera ↔ website contract:** the camera pipeline should send finished crops to `POST /api/lost-items`
   (`room` = room id like `z-1-09`; an unknown id falls back to the board's room), and optional full photos to `POST /snapshot?room=..&reason=..`.
   The plan (`vision_tests/CAMERA_PLAN.md`): take a photo only when CSI says the room turned EMPTY (privacy), detect
   changes against an empty-room reference on the board, send only crops, classify on the server, blur faces.
   Prototypes: `vision_tests/change_detect.py`, `classify_crops.py`, `yolo_*.py`. Finding: pretrained YOLO fails on
   items of 10–60 px in 0.3 MP images, so change detection plus classifying crops is the chosen path.
6. **Hook point for "room became empty":** `logic.board_result()` in `campus_app/logic.py`, where `occupied` changes to 0.
   That is where a camera trigger (e.g. an MQTT message `<TOPIC>/camera` or an HTTP call) would go.
7. Keep the MQTT topic secret-ish and identical in `.env` and the sketch. If two servers subscribe to the same topic,
   both get results and both stream CSI, which doubles the windows. Only one server should run `mqtt_link`.
8. After merging, test: start the server → `/admin` shows "MQTT connected" → run `csi_ml/velxio_test/sim_mqtt_device.py`
   (or the Velxio sketch) → "board online" → switch to the empty-room recording → release + email in the outbox.

## 9. Known limits / open items
- CSI model is validated on one setup only (2 sessions per class).
- Board EMPTY decision lags ~30 s because of the rolling average (`CSI_HORIZON`).
- Public MQTT broker: no authentication, fine for the demo, not for production.
- Camera / lost-item vision is not built yet (see `vision_tests/CAMERA_PLAN.md`); the website side (`/api/lost-items`, `/lost`, emails) is ready.
- `/api/stats` and `logic.stats()` still exist but the UI no longer shows the counters (removed on purpose: too much detail).

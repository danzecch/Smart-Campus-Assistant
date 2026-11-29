# Smart Campus

Smart Campus Room Assistant (Infineon challenge, AAU AI Hackathon "Campus Compile", 27 to 29 Nov 2026).

**The idea.** A booked room that stays empty is released automatically, so others can use it. After the release the room camera takes one photo, the laptop checks it for things left behind, and the person who booked the room gets an email with the photo and a claim link. Things nobody claims by the end of the day go to the guard.

A 4 page summary with questions and answers for the jury is in [`lanes/software/JURY-BRIEF.pdf`](lanes/software/JURY-BRIEF.pdf).

## How it works

```mermaid
flowchart LR
  A[1 Student books a room] --> B[2 Wi-Fi CSI says the room is empty]
  B --> C[3 Booking released, mail sent]
  C --> D[4 Room camera takes ONE photo]
  D --> E{5 Person in photo?}
  E -- yes --> D2[drop photo, retry up to 3 times]
  E -- no --> F[6 YOLOv8s finds watched objects]
  F --> G[7 Mail to the booker with photo and claim link]
  G --> H[8 End of day: unclaimed items go to the guard]
```

1. **Booking.** A student books a 30 minute slot on the campus site. A confirmation mail goes out.
2. **Sensing.** Wi-Fi channel state information (CSI) arrives in 2 second windows. The board model decides occupied or empty. No camera is used for this.
3. **Release.** Five empty windows in a row (10 s in the demo) release the booking. The booker gets a "released" mail.
4. **Photo.** Only after that mail is sent, the kiosk asks the room board for ONE photo.
5. **Privacy gate.** If a person is in the photo, the whole photo is thrown away. The camera retries up to 3 times, 10 s apart.
6. **Detection.** YOLOv8s (ONNX, CPU, about 0.25 s, no cloud) looks for: laptop, bag, phone, book, umbrella, bottle, cup, keyboard, mouse, remote, scissors, teddy bear, tie, ball. Minimum score 0.45, bags 0.60. Two boxes on one object are merged.
7. **Booker mail.** "Did you leave something in room X?" with the photo attached and a claim link.
8. **End of day.** Unclaimed items become guard alerts. The guard publishes them to the lost items list. A student claims an item with a pickup code.

## What is real and what is simulated

| Part | Status |
|---|---|
| XIAO ESP32-S3 Sense board | **Simulated** in the Velxio browser simulator, with our own sketch (`lanes/software/board/room_camera_velxio.ino`) |
| Wi-Fi CSI signal | **Simulated input**: recorded CSI replayed over MQTT (public broker `broker.hivemq.com`) to a stand-in script that runs the same C model as the ESP32 sketch |
| Camera picture | **Simulated source**: the Mac webcam (label `webcam_sim`), because Velxio's own camera stream was blank |
| Object detection | Real, local (YOLOv8s ONNX). No cloud AI |
| Emails | Real, through a Gmail account (SMTP) |
| Booking site, kiosk, guard page | Real, run locally. A Cloudflare tunnel can give a public link |

## Repository map

| Folder | What is in it |
|---|---|
| `campus_app/` | Booking site (FastAPI, SQLite): bookings, release logic, mails, lost items, admin page with pop-ups |
| `csi_ml/` | Wi-Fi CSI presence model, recorded replay data, stand-in board script (`velxio_test/sim_mqtt_device.py`) |
| `lanes/software/` | **Kiosk server** (`kiosk_server.py`), object detector, guard page, student pages, Velxio bridge, board sketches, 200+ tests |
| `lanes/software/visual_sim/` | **Wi-Fi sensing simulator**: one HTML file (no install), a 3D room with a door and our device. Add or remove people and watch the waves bounce and change. Illustration, not real data. |
| `lanes/demo/`, `lanes/hardware/`, `lanes/pitch/` | Team lanes: demo site, hardware notes, pitch |
| `docs/` | Working log (`ai-log.md`), requests between team members, reflection report |
| `SPEC.md`, `PITCH.md` | Challenge spec and pitch notes |

**What the kiosk is.** A small Python server (port 8080) that: takes the room photo and runs the detector, watches the campus site for released bookings, waits for the "released" mail before asking for the photo, serves the guard page (`/guard`) and the student lost items pages, and serves the bridge and pop-up scripts.

## Run it (macOS, Python 3.12)

```bash
git clone https://github.com/danzecch/Smart-Campus-Assistant.git && cd Smart-Campus-Assistant
python3 -m venv .venv
.venv/bin/pip install -r lanes/software/requirements.txt -r campus_app/requirements.txt
cp campus_app/.env.example campus_app/.env      # set MQTT_TOPIC, optional SMTP_USER / SMTP_PASSWORD / MAIL_FROM
```

**MQTT topic.** The broker is public, so pick your own random topic and put it in `campus_app/.env` (`MQTT_TOPIC=`) and, if you use the Velxio board, in the sketch (`TOPIC` in `csi_ml/velxio_test/xiao_csi_mqtt/xiao_csi_mqtt.ino`). Never commit it. The site refuses to start the MQTT link with the placeholder `campus-CHANGE-ME`.

```bash
python3 -c "import secrets; print('campus-' + secrets.token_hex(12))"
```

Then start three things, each in its own terminal (or double-click the `.command` files in `lanes/software/`). The stand-in board can be replaced by the Velxio board (below):

```bash
(cd csi_ml/velxio_test && ../../.venv/bin/python sim_mqtt_device.py "<MQTT_TOPIC>" --host broker.hivemq.com --seconds 86400)   # stand-in CSI board
(cd campus_app && ../.venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8000)                                            # booking site
CAMPUS_URL=http://127.0.0.1:8000 KIOSK_HOST=0.0.0.0 .venv/bin/python lanes/software/kiosk_server.py 8080                         # kiosk, told where the site is
```

Pages: booking site and admin `http://127.0.0.1:8000/admin`, kiosk `http://localhost:8080`, guard `http://localhost:8080/guard` (demo PIN `1234`, set `KIOSK_GUARD_PIN`).

**Simulated board.** Follow `lanes/software/board/VELXIO-STEPS.md` to run the sketch in Velxio, then load the bridge in the Velxio tab with a script tag pointing to `http://localhost:8080/velxio_bridge.js`.

**Demo cycle.** In the admin page: set the CSI scenario to "occupied", book the current slot, set "empty". The booking is released, the mail goes out, the photo is taken, and the booker gets the item mail.

## Links

| What | Link |
|---|---|
| Source code | https://github.com/danzecch/Smart-Campus-Assistant |
| Jury brief (4 pages, how it works, Q&A) | [`lanes/software/JURY-BRIEF.pdf`](lanes/software/JURY-BRIEF.pdf) |
| Board simulator used | Velxio, XIAO ESP32-S3 Sense: https://velxio.dev (steps in `lanes/software/board/VELXIO-STEPS.md`) |
| Live demo during the hackathon | https://rooms.olivotics.com (booking site), https://campus.olivotics.com (kiosk). Ran on a team laptop through a Cloudflare tunnel, so it may be offline now; run it locally as above |
| Detector | YOLOv8 by Ultralytics (pretrained COCO / ImageNet weights, exported to ONNX): https://github.com/ultralytics/ultralytics |

## Settings worth knowing

| Setting | Effect |
|---|---|
| `KIOSK_GUARD_PIN` | Guard page PIN |
| `KIOSK_END_OF_DAY` | Time when unclaimed items go to the guard (default `18:00`) |
| `KIOSK_MAIL_WAIT_S` | How long the photo waits for the "released" mail (default 30 s) |
| `KIOSK_CORS_ORIGINS` | Websites allowed to call the kiosk (default Velxio and the local admin page) |
| `lanes/software/kiosk_data/PHOTO_ON_RELEASE_ONLY` | Demo mode: the photo is taken only when a booking is released |
| `lanes/software/kiosk_data/KEEP_TEST_PHOTOS` | Test only: keep every photo and the detector's raw guesses. **Delete it for the real demo** |

## Tests

```bash
(cd lanes/software && ../../.venv/bin/python -m pytest tests -q)
(cd campus_app && ../.venv/bin/python -m pytest tests -q)
```

## Honest limits

Tested on a handful of real photos, not a benchmark. Large objects fully in view work best (ball 0.92 to 0.97, open umbrella up to 0.92, laptop 0.75). Folded umbrellas and small flat items are missed. Detection runs on the laptop, not on the board; the on-device person check is a stub.

## Privacy

Detection runs locally. External services are used only for the MQTT broker (CSI replay; public broker without a password, so the topic is kept secret and out of git, and a real deployment would use a broker with authentication), Gmail (mails) and an optional Cloudflare link. Occupancy comes from Wi-Fi, not from pictures of people. The full photo is not kept; the cropped item and a picture with a red box stay until the guard decides.

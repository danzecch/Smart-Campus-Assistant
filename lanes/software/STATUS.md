# software status (lost items)
- done: baseline-diff region finder (tolerates lighting and noise), person gate (photo deleted, nothing stored), camera gate (room empty >= 10 min), two-photo confirmation, crop + position output in the object_flag contract, YOLOv8n ONNX detector, tests on real photos (31 pass), CLI, demo_output for the demo lane
- numbers (12 item scenes from real COCO128 photos, items pasted into empty-room photos): location 9 of 9 (IoU >= 0.6), correct name only 3 of 9 (bottle x2, book), the rest named wrongly or "unknown". Person photos discarded 3 of 3. Lighting change and noise: 0 false items in 6 runs. Known false alarm: moved chair_1 is reported as "unknown".
- doing: nothing
- blocked: no real room photos yet. Naming accuracy must be re-measured on Daniele's office photos. The Live Lab camera is unverified.
- others can rely on: object_flag.jsonl and crops/ in `lanes/software/demo_output/` (contract fields only), `lostitems.ItemScanner`, `lostitems.camera_allowed(room_state)`.

## Kiosk (added Fri evening): device with screen + camera, same idea as findmylost
- done: `finder.py` (colour naming, EN/DE/IT description parser, ranked search with reasons, catalog with claim + 6 digit pick-up code, `intake()` for a kiosk photo: person -> rejected and deleted, only an item crop is stored, photo deleted), `kiosk_server.py` (stdlib, no new dependency) + `kiosk.html` (I lost something / I found something, webcam or file upload), `seed.py` (8 real item crops), `check_kiosk.py` (7 browser checks pass), 42 new tests (73 total pass)
- run: `python3 lanes/software/kiosk_server.py` then open http://localhost:8080
- honest numbers: detector names the item correctly on only 3 of 8 close-up photos, so the person picks the category with a button and the camera only suggests and crops. Colour is computed from the crop (rule based, middle 60% of the crop). All seeded items are real photos but simulated as found items (`source: sim`).
- extra fields on the kiosk items (additive to object_flag): color, note, via=kiosk, status found|claimed, pickup_code.
- not mine: booking and week calendar on the kiosk screen belong to lane demo (needs one more view in site.html).

## Real office photos (Fri 21:46): 2 views, empty vs one item
- umbrella (view A) found at the right place (IoU 0.99), but only named "unknown". Black travel bottle (view B) found (IoU 1.0) and named "cup" (it is a tumbler, so acceptable). 1 stray blob in view A (a pen that moved on a desk). Shifted empty photo: 0 flags. Ceiling light fires falsely without the ignore zone.
- needed for real photos, now options of `ItemScanner`: `align=True` (hand held or shaky camera, ORB + homography), `min_frac=0.0006` (items are small in a wide shot), `small_unknown=True` (report small blobs the detector can not name), `ignore_zones=[(0,0,1,0.30)]` (ceiling). Photos scaled to 60%.
- person gate on region crops now needs 0.60 (was 0.35): a ceiling light was read as a person at 0.51 and blocked the whole photo. The whole photo is still checked at 0.30. Known gap: a partly visible arm at the image edge is NOT detected as a person (no face, and only the item crop is stored anyway).
- tests: tests/test_office.py (7 pass), 80 total. Photos in testdata/office (4 files).

## Room simulator -> website (Fri 22:20)
- `room_sim.py` replays the office photos through the real camera gate (locked until the room is empty 10 min), POSTs room_state and object_flag + crop to the kiosk. The site shows a live strip (room state, camera locked/open) and the found items, refreshing every 2 s. Tests: tests/test_sim.py (5), `check_sim.py` (6 browser checks). 85 tests total.
- run: terminal 1 `python3 lanes/software/kiosk_server.py`, terminal 2 `python3 lanes/software/room_sim.py --speed 1.5`, open http://localhost:8080. Room state is simulated (`source: sim`); hardware lane replaces it by POSTing the same JSON to /api/room_state.
- known: the stray pen in view A also shows up as an "unknown" item.
- Kiosk starts EMPTY (no COCO items). Fill it with room_sim.py or start with --seed (office items). Items the camera can not name (umbrella) are listed for any label search and can be named on the card (POST /api/label). Stable ids: running the sim twice does not duplicate. 87 tests.

## Automatic naming (Fri 22:55)
- Tested on the office crops: YOLOv8n, ImageNet classifier (yolov8s/x-cls) and open-vocabulary YOLOE all fail on the folded umbrella lying on paper (pen / letter opener). Bottle: YOLOE says cup 0.70, ImageNet says milk can.
- Added `namer.py`: optional vision model naming (Claude API, claude-haiku-5-5), only for items the detector left "unknown", only the item crop is sent. Active when `ANTHROPIC_API_KEY` is set when starting kiosk_server.py; otherwise manual "Name it". Costs a fraction of a cent per item. NOT tested against the real API (no key here), only against a local fake: tests/test_namer.py. 95 tests pass.
- New labels in the kiosk: pen, keys, wallet, glasses (additive to the SPEC list).
- Kiosk: after a photo is taken, /api/suggest names the item (Claude if key set, else detector) and preselects the category. 99 tests.

## Kiosk privacy change (Fri 23:05)
- At the kiosk the person holding the item is always in view, so a person in the photo is no longer a reason to reject. Instead faces are pixelated (Haar cascades in models/, no network) BEFORE detection, naming and cropping; the photo is still deleted and only the item crop is stored. The room camera (ItemScanner) still discards any photo with a person.
- Weak: Haar misses turned-away or tilted faces, so a partly visible face may stay. On Daniele's glasses test the crop held no face. Without an API key the detector guessed "phone" for sunglasses (wrong); with the vision model it should say glasses (untested on the real API). 99 tests.
- Setup: use lanes/software/requirements.txt (OpenCV must be 4.10, 5.1 has no face detector).
- Check: detector too weak for kiosk naming (mug->phone at 0.45). Tested YOLOE open vocab: glasses ok 0.63, mug->bottle 0.30, umbrella never. Vision model (API key) is the reliable path. Detector guesses shown only at >=0.60. cup/bottle are twins in search. 101 tests.
- Kiosk naming order: vision model (API key) -> local ImageNet classifier (models/yolov8s-cls.onnx, 25 MB, glasses 0.99 on Daniele's photo, mug 0.28 and a 2nd mug photo not recognised) -> detector (>= 0.60). The page now says "A face found and hidden" and shows the face-hidden picture. 104 checks. Mug seen from below with a black strap is still not recognised locally: use the API key or pick the category.

- Naming is local by default: taught examples (kNN on yolov8s-cls features) -> ImageNet -> detector. Claude vision only if KIOSK_ALLOW_CLOUD=1 and a key are both set. Teach: `python3 teach.py photos/` (folders named by category).

- Board logic (board/): board_logic.py portable reference (vote, 10 min gate, person drop, new-object box, crop only), board_sim.py posts it to the site, room_node.ino = C++ port for Velxio (NOT run yet, see board/VELXIO-STEPS.md). Real fixed-camera scenes: item found 7 of 9. Hand-held office photos do not work with the simple diff (needs a fixed camera). Board crops are named locally only when sure (0.5), otherwise "unknown". 122 tests.

- Door flow (new design): board_logic.DoorNode (gate, button, face drop, keeps no photo), board_sim.run_door -> kiosk /api/found, Velxio door sketch tested with round screen + webcam (refuse, ready, photo). SPEC still says "room camera": team must update SPEC.md/demo script (I may not). Earlier "person scene leaves nothing" test was vacuous (no person scenes were iterated); fixed. 126 tests.

## Guard flow (2026-11-28)
- Board flags go to `/api/flag` with `to_guard: true` and wait as `pending`. Guard page: `http://<laptop>:8080/guard`, PIN from `KIOSK_GUARD_PIN` (demo default 1234). 5 wrong PINs lock the login for 30 s.
- Phone access: start with `KIOSK_HOST=0.0.0.0`, same Wi-Fi.
- Light changes (off to on, sun, lamp on one side) are removed per column and row before the item search.
- Not done: push alert (the page polls every 5 s), real HTTPS, a face detector on the board.

## Fixed public address (2026-11-28)
- `https://campus.olivotics.com` (phone camera `/phone`, guard `/guard`, kiosk `/`). Named Cloudflare tunnel `campus-kiosk` in the Olivotics Cloudflare account (Zero Trust Free), routes campus.olivotics.com and lost.olivotics.com -> http://localhost:8080 (DNS CNAMEs added by the dashboard). campus is the default because lost.olivotics.com was cached as "not found" by the uni Wi-Fi DNS; it works on mobile data and should work everywhere after the cache expires. To switch, put the host in lanes/software/.tools/public_url and restart.
- On the Mac: `.tools/tunnel_token` and `.tools/public_url` (git-ignored). Set up with `use_fixed_link.command` (token comes from the clipboard after pressing the copy button on the tunnel page). Delete those two files to go back to random links.
- The Mac's own DNS may cache "not found" for up to ~30 minutes after the record was created.

## Board code check (2026-11-28 evening)
- `board/room_node.ino` CORE block (block means, light removal, up to 4 items, largest first) now equals `board_logic.py`. `tests/test_board_cpp.py` compiles that block with g++ and compares the boxes on 160x120 frames: one, two, four items, lights on/off, gradient, real test scenes, 25 random noise frames. A deliberately wrong threshold makes it fail, so the test is real. Same logic proven; the ESP32 toolchain compile in Velxio is a separate check (see VELXIO-STEPS.md).
- Cost on the board: about 50 KB static RAM for the core plus two 19 KB frames (of 512 KB SRAM); 27 microseconds on a laptop, the ESP32-S3 is roughly 50 times slower, so about 2 ms.
- Diagrams: `board/diagram/board-connections-static.(svg|png)` and `-animated.svg`, drawn by `board/make_diagram.py`.

## Auto room scan (Sat 21:30)
- Flow: campus_app sees the room empty (Wi-Fi CSI, admin demo controls) -> POSTs room_state with camera=open -> kiosk runs the SIMULATED room camera by itself (empty-room scene vs scene with one left item, real board logic, source `sim_camera`) -> item is `waiting` (not shown to guard or public) and is sent to campus_app, which emails the person who booked last -> at end of day (KIOSK_END_OF_DAY, default 18:00, or POST /api/end_of_day) unclaimed items become guard alerts with the reason; items claimed on the campus site are closed. Guard publishing such an alert does not email again.
- One scan per empty period; people return -> re-armed. Demo: POST /api/auto_scan {"room","scene"} scans now. Camera gate is the campus_app one (CAMERA_AFTER_MIN, default 10): set CAMERA_AFTER_MIN=1 in campus_app/.env for a short demo.
- Photos: simulated scenes from testdata, nothing is stored except the item crop and the before|after overview (kept until the guard decides). 195 tests.

## Booking released -> picture (Sat 21:40)
- The kiosk watches the booking website's event feed (GET /api/events/recent, server side). A "ghost" event (booking released, room free again) for a mapped room makes the room "empty, camera open" with `confirm_id` +1. The ESP32 bridge types `c` when `confirm_id` goes up and the board takes the AFTER photo and sends it. No board connected: the kiosk's SIMULATED camera scans instead. Old events from before startup are ignored. 200 tests (test_tunnel is flaky on DNS, passes alone).

## ONE photo, object detection (Sat 21:50) - replaces the before/after comparison for the room camera
- The room board takes ONE photo when the server says the room is free (booking released, or camera gate open). The kiosk runs the detector (YOLOv8n) on that single photo and keeps only the watched objects: laptop, backpack/handbag/suitcase (label bag), cell phone, book (WATCH in kiosk_server.py). COCO has NO "tablet": a tablet is detected as laptop, phone or book, if at all. A person in the photo throws the photo away. Items wait (booker emailed), guard only at end of day.
- The kiosk's own simulated camera is gone: the camera is the ESP32 in Velxio (its webcam) or POST /api/auto_scan {room, image}.
- NOT measured: how well YOLOv8n finds a laptop or backpack in the real room photo. COCO128 has no clean test photo of them, so the tests use a fake detector. Needs 3 real photos (laptop on a table, backpack on a chair, phone) to measure.
- The phone page (/phone) still uses before/after. 201 tests.

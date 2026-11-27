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

# software handoff
## What exists
- `lostitems.py`: `ItemScanner(room_id, baseline_bgr, OnnxDetector(), out_dir).scan(photo_bgr, ts, empty_minutes, photo_path=None)`
  returns `{status, flags}`. status: `camera_locked`, `discarded_person`, `candidates`, `confirmed`. `flags` are object_flag dicts (SPEC contract). Same photo twice confirms an item.
- `lostitems.camera_allowed(room_state)`: use the room_state from lane hardware to decide if the camera may fire.
- `cli.py`: `python3 cli.py --baseline base.jpg --photo now.jpg --room K1.07 --empty-minutes 22`
- `demo_output/`: three real examples (bottle K1.03, book K2.11, yellow bag K1.07 labelled unknown) in contract format, with crops.
- `make_scenes.py` + `fetch_data.sh`: rebuild the test scenes from real COCO128 photos.
## How to run
`./lanes/software/test.sh` (31 tests, about 13 s). Needs numpy, opencv, onnxruntime, pytest.
## Untested
- Real room photos (add your office photos: put an empty-room photo as baseline and photos with items in testdata, extend manifest).
- Camera on the Live Lab board.
- Labels beyond the ones in the contract table: the code also emits `cup`, `phone`, `book`, `umbrella` (see docs/requests.md).
## Next for the demo lane
Read `demo_output/object_flag.jsonl`, show `crop_path` images, place pins at `x_m`, `y_m`.

## Kiosk API (for lane demo)
`python3 lanes/software/kiosk_server.py [port]`: GET /api/items, GET /api/search?q=black+bag&room=K1.07&lost_on=2026-11-27, POST /api/found {image dataURL, category?, note?, room}, POST /api/claim {object_id, name}. Page: kiosk.html (self contained, can be iframed). Catalog files: kiosk_data/items.jsonl + crops/.

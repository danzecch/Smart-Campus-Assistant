# software status (lost items)
- done: baseline-diff region finder (tolerates lighting and noise), person gate (photo deleted, nothing stored), camera gate (room empty >= 10 min), two-photo confirmation, crop + position output in the object_flag contract, YOLOv8n ONNX detector, tests on real photos (31 pass), CLI, demo_output for the demo lane
- numbers (12 item scenes from real COCO128 photos, items pasted into empty-room photos): location 9 of 9 (IoU >= 0.6), correct name only 3 of 9 (bottle x2, book), the rest named wrongly or "unknown". Person photos discarded 3 of 3. Lighting change and noise: 0 false items in 6 runs. Known false alarm: moved chair_1 is reported as "unknown".
- doing: nothing
- blocked: no real room photos yet. Naming accuracy must be re-measured on Daniele's office photos. The Live Lab camera is unverified.
- others can rely on: object_flag.jsonl and crops/ in `lanes/software/demo_output/` (contract fields only), `lostitems.ItemScanner`, `lostitems.camera_allowed(room_state)`.

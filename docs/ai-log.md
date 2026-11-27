# AI log (one short entry per session)

Format: `YYYY-MM-DD HH:MM | lane | asked | AI did | human checked`


## 2026-11-27 evening (Daniele, lanes software and demo, Claude Code)
- Asked: build the lost item detection and a website for booking and lost items, test with real internet photos, no questions.
- AI did: lane software (baseline diff, person gate, camera gate, YOLOv8n ONNX, tests on COCO128 composites), lane demo (self-contained website, 3D room map, three one-click demo beats, 48 browser checks), extended the label list in the contract (cup, phone, book, umbrella).
- Human checked: nothing yet. Open: real office photos, real Live Lab signals, naming accuracy (3 of 9 on harsh composites).
- 2026-11-27 night: asked for a kiosk (screen + camera) with findmylost style search for lost items. AI wrote finder.py, kiosk_server.py, kiosk.html, seed.py with tests first (73 pass) and a Chrome check (7 pass). Human still to check: try the kiosk with real office photos and judge the match list.

# AI log (one short entry per session)

Format: `YYYY-MM-DD HH:MM | lane | asked | AI did | human checked`


## 2026-11-27 evening (Daniele, lanes software and demo, Claude Code)
- Asked: build the lost item detection and a website for booking and lost items, test with real internet photos, no questions.
- AI did: lane software (baseline diff, person gate, camera gate, YOLOv8n ONNX, tests on COCO128 composites), lane demo (self-contained website, 3D room map, three one-click demo beats, 48 browser checks), extended the label list in the contract (cup, phone, book, umbrella).
- Human checked: nothing yet. Open: real office photos, real Live Lab signals, naming accuracy (3 of 9 on harsh composites).
- 2026-11-27 night: asked for a kiosk (screen + camera) with findmylost style search for lost items. AI wrote finder.py, kiosk_server.py, kiosk.html, seed.py with tests first (73 pass) and a Chrome check (7 pass). Human still to check: try the kiosk with real office photos and judge the match list.
- 2026-11-27 night: Daniele sent 4 office photos (2 empty, umbrella, black bottle). AI added align, ignore zones, small-item options, tests on the photos (80 pass). Human still to check: item crops look right; try a mounted camera view.
- 2026-11-27 night: asked to connect the simulator to the lost-items site. AI added room_sim.py, /api/room_state and /api/flag, live strip in kiosk.html, tests + browser check. Human still to check: run both terminals and watch the site.
- 2026-11-27 night: Daniele wanted only own photos and umbrella search to work. AI removed COCO seed, unknown items now match label searches, added Name-it on cards, stable ids. Human: rerun on Mac.
- 2026-11-27 night: Daniele wants automatic naming. AI compared 3 local models on office crops (all fail on umbrella), added optional Claude vision namer. Human: set ANTHROPIC_API_KEY and check the umbrella gets named.
- 2026-11-27: local few-shot recognizer (fewshot.py, teach.py), cloud naming opt-in only. AI built + 111 tests; human to try own mug photos.
- 2026-11-27: board logic reference + Velxio sketch + board_sim to site. AI wrote and tested logic (122 pass); sketch unrun, human must try Velxio (VELXIO-STEPS.md).
- 2026-11-28: ran room node in Velxio (round screen + webcam as camera): gate and item found verified by eye; AI drove the browser, human placed the item.
- 2026-11-28: door flow (DoorNode, run_door, Velxio sketch tested with screen+webcam). Human placed item and confirmed; AI drove Chrome.
- 2026-11-28: bridge Velxio -> kiosk (CORS for velxio.dev only, velxio_bridge.js, @@ROOM/@@PHOTO serial protocol). AI wrote + tested parsing and CORS; live test pending.
- 2026-11-28: autostart on the Mac (launchd + supervisor), Velxio tab connected to kiosk via bridge: room state live, photo reached kiosk (no_item on first frame). AI drove Finder/Chrome with approval; human approved access.
- 2026-11-28: design change (room camera before/after class, board decides, only the crop goes to the server, guard publishes on a phone). AI made frame difference robust to light (column/row median), added /guard page with PIN + 5-try lock + publish/dismiss; 139 pass. Human must try it on a real phone and set KIOSK_GUARD_PIN.
- 2026-11-28: guard page got several photos, brand/colour/date fields, tap to enlarge; kiosk cards show them. AI wrote tests first (141 pass); human must look at both pages in a browser.
- 2026-11-28: phone as test camera (/phone: before/after photo, board logic compares, crop to guard, photo not kept; faces discard it) + kiosk listens on the LAN. AI wrote tests first (147 pass); human must try it with a real phone on the same Wi-Fi.
- 2026-11-28: guard overview picture (before | after, red box, faces pixelated, zoom, beep + banner on new alert). Kept only while the alert is open, then deleted. AI wrote tests first; human must check the look on a phone.
- 2026-11-28: optional free public https link via Cloudflare quick tunnel (cloudflared downloaded by install_tunnel.command, started by the kiosk when present). AI tested URL parsing and /api/info; the tunnel itself cannot be tested from the sandbox (no DNS), human must run the installer on the Mac. Dependency added at the user's request.
- 2026-11-28: phone test no longer discards a photo on a (false) face; faces are pixelated instead. Reason: Haar detector gave false alarms. 154 pass.
- 2026-11-28: phone page opens the live camera by itself (https via tunnel) with take-photo buttons, plus gallery pickers. Camera needs https, so only through the tunnel link. AI tested page content; human must try on the phone.
- 2026-11-28: guard page photos: live camera (Snap/Done) or pick from gallery, several photos, remove with x. Human must try on phone (https link only for the live camera).
- 2026-11-28: tunnel restarts itself when it dies (Mac sleep, network change). Found because the public link was dead after a long pause while the kiosk still ran. 155 pass.
- 2026-11-28: start_all.command (double-click: restart kiosk + tunnel, print and copy links). Syntax checked only; human must double-click it once.
- 2026-11-28: guard list of all stored items (search, age, claimed by + code), handover (time, name, AAU card photo, code check), remove; ID photos private, guard-only, purged after 30 days. Tests first (6 new). Human must try the forms on a phone and decide if photographing the AAU card is OK for data protection (GDPR).
- 2026-11-28: guard list shows room and the before/after camera picture for each stored item; deleted on handover/remove, purged after 30 days. 163 pass.
- 2026-11-28: guard tabs made distinctive (colour per tab, count badges, sticky), remove/false alarm red, publish/handover green.
- 2026-11-28: fixed address on the Olivotics domain via a named Cloudflare tunnel (Cloudflare Zero Trust Free activated by the human, tunnel campus-kiosk created in the dashboard). Token goes Chrome clipboard -> use_fixed_link.command -> .tools/tunnel_token (git-ignored); it never passes through chat or git. Human accepted the terms. Needs: dashboard public hostname lost.olivotics.com -> http://localhost:8080.
- 2026-11-28: lost.olivotics.com failed on uni Wi-Fi (cached DNS miss), worked on mobile data. AI added second route campus.olivotics.com in Cloudflare (Chrome) and set it as public_url.
  Human to check: open https://campus.olivotics.com/guard on phone Wi-Fi and mobile data.
- 2026-11-28: asked for front/rear camera switch on the kiosk photo screen. AI added a Flip camera button (facingMode ideal user/environment) and a test.
  Human to check: tap Flip camera on a phone or Mac, see the view change.
- 2026-11-28 Asked: on /phone, show the photos shrinking to 0.3 MP before they are uploaded. AI: added a step-by-step downscale animation (MP counter, size readout) in lanes/software/phone.html; the page now uploads the 0.3 MP JPEG (about 640x480, like the board camera).
  Human to check: JS ran in headless Chrome (posted 632x475 for a 2212x1661 photo), but pytest and the live phone flow were not run by the AI. Run tests/test_phone.py and try the real phone; small items may be harder to name at 0.3 MP.
- 2026-11-28 Asked: push AI commits to GitHub automatically (the AI sandbox cannot push). AI: kiosk_supervisor.sh now also runs git push every 30 s, and restarts the kiosk when HEAD changes (also for local commits).
  Human to check: run install_autostart.command once, then confirm a new commit shows up on GitHub within about a minute (errors go to /tmp/kiosk-push.log).
- 2026-11-28: asked for front/rear switch on the phone test camera page (/phone). AI added a Flip camera button and a test.
  Human to check: open /phone on the phone and tap Flip camera.
- 2026-11-28: user wanted the phone own camera app instead of an in-page camera. AI made /phone BEFORE/AFTER and guard "Take photo" open the native camera app (input capture), removed the in-page camera on /phone, updated tests.
  Human to check: tap Take photo on the phone, camera app opens, photo comes back to the page.
- 2026-11-28: /phone status unclear ("Uploading..." stayed after the upload worked). AI added a sticky status banner (green SENT / red NOT sent), errors shown, gallery tucked into a small collapsed section.
  Human to check: take two photos on the phone, banner at top turns green with SENT.
- 2026-11-28: user asked for AAU account sign-in; AI had only proposed it and waited. Built a SIMULATED sign-in (@aau.at/@edu.aau.at address only, no password, nothing stored, session only) as a header button; claims use the signed-in identity instead of the name prompt. Not required to browse.
  Human to check: tap Sign in with AAU, then claim an item. SPEC owner to decide if real SSO is wanted.
- 2026-11-28: asked that /phone clearly shows it simulates the 0.3 MP room camera, with an animation for the jury. AI added a SIMULATED badge, an animated ceiling-camera drawing, and a 4-step strip (phone photo, shrunk to 0.3 MP, sent, guard alerted) that lights up as it runs.
  Human to check: open /phone, take two photos, watch the steps light up.
- 2026-11-28: user found the phone page drawing unclear. AI replaced it with an 8 s loop: empty room (BEFORE), flash, bag appears, flash (AFTER), red box and Guard alerted; removed description and small text, title now Room camera + SIMULATED badge, 0.3 MP pill on the camera.
  Human to check: open /phone and watch one loop.
- 2026-11-28: user wanted /phone simpler. AI removed the 4-step strip and long text: title Room camera + SIMULATED + AUTO 0.3 MP badges, the animated before/after drawing, two buttons BEFORE/AFTER.
  Human to check: open /phone, it should be clear at a glance.
- 2026-11-28: asked to improve the BEFORE/AFTER buttons on /phone. AI made two large step cards (1 blue BEFORE, 2 green AFTER, camera icon, check mark when sent).
  Human to check: open /phone, tap both, see the check marks.
- 2026-11-28: user asked to remove the blurring (false patches). AI removed all blurring from room photos (/phone, overview, guard item photos); kiosk found-item photos still hide faces. Test changed to check room photos are never blurred.
  Human to check: take a room photo with a person in view, nothing is blurred. SPEC owner: this conflicts with the privacy rule "blur faces".
- 2026-11-28: asked for booker email and guard sees who booked. AI did not build it (teammate owns booking); wrote the needed interface and the SPEC privacy conflict (booked_by is an anonymous hash) in docs/requests.md.
  Human to check: tell teammate to read docs/requests.md; decide on real email vs simulated.
- 2026-11-28: asked if several left items are detected. It found only the biggest one. AI added changed_boxes (up to 4 items, largest first), one alert per item on /phone, board flags each; phone page shows all crops. Tests added.
  Human to check: put two objects in the room before the AFTER photo, the guard gets two alerts.
- 2026-11-28: asked for a board connections picture and to test everything for the ESP32. AI drew static + animated diagram, added multi-item + light removal to the C++ core of room_node.ino and a host compile test against board_logic.py (8 tests, mutation checked).
  Human to check: open the animated svg in Chrome; Velxio live run still needs a human (webcam).
- 2026-11-28: asked to merge the CSI presence + FastAPI booking part (branch import/campus) into the repo. AI merged lane/software, copied campus_app/, csi_ml/, vision_tests/ and PROJECT_HANDOFF.md to the root, extended .gitignore, added hook D1 (campus_app/kiosk_link.py: board room state -> kiosk /api/room_state, camera open after 10 empty min) and D2 (kiosk_server.push_to_campus: guard-published item -> campus /api/lost-items). New deps in .venv: campus_app/requirements.txt, pytest; mosquitto (apt, test only). Tests: campus 6 pass, kiosk 185 pass, CSI parity + compile OK. Live run with a LOCAL mosquitto broker + sim_mqtt_device.py: /admin "board online", ghost booking released, kiosk camera opened, published item on /lost.
  Human to check: on the Mac, run campus_app against broker.hivemq.com (this container cannot reach it) and see "board online" in /admin; fill in SMTP in campus_app/.env.
- 2026-11-28: teammate branch (campus website + kiosk hook) merged into lane/software after 185 tests passed; AI added .tools/campus_url switch + use_campus_site.command (no terminal on the Mac).
  Human to check: run the campus site on the Mac, double-click use_campus_site.command, publish an item as the guard, the booker gets the email.
- 2026-11-28: asked that the room scan runs by itself when the admin page says the room is empty, email the booker, guard only at end of day. AI: kiosk runs a SIMULATED camera on room_state camera=open (real board logic), items wait, booker emailed via campus_app, end-of-day alerts the guard if unclaimed, 9 tests.
  Human to check: admin demo "1 person" then "empty room" replay, see the email outbox, then POST /api/end_of_day and look at the guard alerts.
- 2026-11-28: asked to check the ESP32 simulator takes the photo only after the server confirms the room is empty. AI: new sketch room_camera_velxio.ino (BEFORE at start, AFTER on server confirmation), bridge forwards photos and sends the confirmation, kiosk takes photos from the board as waiting items; 198 tests. Velxio run NOT done: play button redirected to a Google sign-in.
  Human to check: sign in to Velxio, press play, watch the screen go waiting -> taking -> photo sent.
- 2026-11-28: user asked to retry the Velxio run. AI pasted the room camera sketch, compiled, ran, installed the bridge and drove the chain with a stand-in "room empty" message. Worked end to end, but 4 false items from webcam noise.
  Human to check: watch the screen go waiting -> taking -> photo sent; decide on camera steadiness or threshold.
- 2026-11-28: user said the CSI data does not work. Cause: /admin showed "board offline", no board answers the MQTT CSI stream. AI added start_csi_board.command (runs the teammate's stand-in board with the topic from .env) and started it.
  Human to check: /admin shows "board online" and the presence score moves after "CSI recording" buttons.
- 2026-11-28: user: take the picture when the room is freed and send it. AI: kiosk watches campus events, a booking release confirms "free" (ESP bridge types c, board takes the AFTER photo, server gets it), fallback simulated camera; 2 new tests.
  Human to check: book Z.1.09, send the empty CSI, after the release the board screen shows taking, then photo sent.
- 2026-11-28: user: no 2 photos, take ONE image when the room is freed and run object detection for selected objects (tablet, laptop, computer, backpack). AI: kiosk detects WATCH objects in the single photo (laptop, bag, phone, book; COCO has no tablet), removed the simulated-scenes camera and the before photo from the auto path, bridge ignores BEFORE; 201 tests.
  Human to check: put a laptop or backpack in front of the Velxio webcam, free the room, see the lost item on /admin.
- 2026-11-28 asked: rerun live cycle. AI: found Velxio serial cuts long lines, photo now sent as 300-char chunks and rebuilt by the bridge; recompiled sketch, manual `c` gives a full photo, kiosk answers 200 no_item.
  Human check needed: Velxio camera source is blank (1.2 KB frames), so no real object seen yet; needs an uploaded laptop/backpack photo.
- 2026-11-28 asked: auto webcam photo after release, retry on person, pop-ups on admin page. AI: bridge webcam mode (3 tries), kiosk /api/scan_status + CORS for :8000, admin_toasts.js; tests 23 pass.
  Human check: watch the bottom right of /admin during a release.
- 2026-11-28 asked: demo takes the photo only when the booking is released (CSI), not earlier. AI: flag file PHOTO_ON_RELEASE_ONLY turns off the empty-minutes trigger, bridge waits 6 s before the webcam shot; 23 tests pass.
  Human check: run one cycle, step away within 6 s of the release pop-up.
- 2026-11-28 asked: watch more items. AI: added bottle, cup, keyboard, mouse, remote, scissors, teddy bear, tie, ball to the watched list (test with fake detector, 24 pass). Real detection of each not measured.
  Human check: try 2 props live.
- 2026-11-28 asked: basketball test. AI: YOLOv8s finds the basketball at 0.97, YOLOv8n finds nothing; kiosk now uses models/yolov8s.onnx (45 MB) when present, n as fallback; real-photo test added. 25 tests pass.
  Human check: run the cycle with the ball again, expect "sports_ball" item and mail.
- 2026-11-28 found: after a kiosk restart (update) confirm_id counts from 0 again, so the running bridge ignored the release and no photo was taken. AI: /api/room_states carries a boot id, bridge resets when it changes, bridge served at /velxio_bridge.js; 27 tests pass.
  Human check: cycle again, photo must be taken right after the release.
- 2026-11-29 asked: photo only after the "released" mail is sent. AI: kiosk waits (max 30 s, KIOSK_MAIL_WAIT_S) until the newest "was released" mail in campus is no longer "sending", then asks for the picture; not-sendable mails count as done; 28 tests pass.
  Human check: cycle once, the picture must come after the released mail.
- 2026-11-29 asked: why is it always "bag". AI: the label is the detector's own guess: a basketball cut by the top frame edge scored handbag 0.46-0.49 and no sports_ball at all; bags now need 0.60. 29 tests pass.
  Human check: keep the ball fully inside the picture.
- 2026-11-29 asked: remove "upload test lost item" from the admin page. AI: removed the form and its script, added the pop-up script line (campus_app/static/admin.html is Nebi's file: edited on Daniele's request, Nebi must pull). JS syntax checked, campus tests pass.
  Human check: reload /admin, the upload box is gone, pop-ups still show.
- 2026-11-29 asked: PDF of how everything works for jury questions. AI: wrote a 4 page brief (flow, real vs simulated, honest numbers, privacy, 16 Q&A, rubric, checklist) at lanes/software/JURY-BRIEF.pdf.
  Human check: read it once and fix anything that does not match what you will say.
- 2026-11-29 asked: make GitHub presentable for the jury, README, remove clutter. AI: scanned the whole history for secrets (none found), wrote a top-level README.md (flow, real vs simulated, repo map, run steps, tests, limits). README is outside the lane folder: written on Daniele's request.
  Human check: repo is still private and main still has the old template; deletions and visibility need his OK.
- 2026-11-29 asked: clean up repo and make it public. AI removed check_sim.py and check_kiosk.py, fixed test_bridge for chunked photos, deleted merged branch claude/eloquent-euler-pvdpud, kept seed.py (test_kiosk needs it) and import/campus (unique history). Human checked: merged PR #1.
- 2026-11-29 asked: do not name the item in the lost-item mail (detection not reliable). AI changed one line in campus_app/logic.py (Nebi file, on user request) and added campus_app/tests/test_lost_mail.py. Human checked: next real mail.
- 2026-11-29 asked: test run. Ball (large, close) was not found: detector sees it at 0.65x (0.92) but not at 1.0x. AI added detect_wide (also scans a zoomed-out copy) + real-photo test. Human checked: live test with webcam next.
- 2026-11-29 asked: trim admin page (no German switch, no test-email box, no small explainer texts, short scenario button names). AI edited campus_app/static/admin.html, common.js, app.py labels (Nebi files, on request) + test_admin_page.py. Human checked: look at /admin.
- 2026-11-29 asked: replace scenario buttons with room sketches. AI drew two inline SVG buttons (room with a person, empty room) in admin.html + test. Human checked: look at /admin.
- 2026-11-29 asked: make the room sketches prettier. AI redrew both SVGs (desk, laptop, chairs, door, person on a chair) in admin.html. Human checked: look at /admin.
- 2026-11-29 asked: sketches as side view (person at a PC / empty desk and chair). AI redrew both SVGs in admin.html. Human checked: look at /admin.
- 2026-11-29 asked: captions under the sketches. AI added "CSI replay: 1 person" / "CSI replay: no person" under the two buttons + test. Human checked: look at /admin.
- 2026-11-29 asked: wifi waves in the sketches. AI added a router with wave arcs (empty: waves cross the room; person: waves stop and yellow reflections) in admin.html + test. Human checked: look at /admin.
- 2026-11-29 asked: undo admin layout change; door display shows only last 3 changes; button to remove old images/actions and restore the pre-booked calendar. AI reverted admin layout (kept moving waves), door display list = 3 newest bookings, new Reset demo button (campus /api/admin/reset + kiosk /api/reset_demo, loopback only, confirm dialog) + tests. Human checked: click Reset demo on /admin.
- 2026-11-29 asked: keep the current version, build a 3D animated simulator of the room (door, device with waves, people). AI saved branch backup/demo-stable-2026-11-29 (tag push blocked), built lanes/software/visual_sim/index.html (no library, rays bounce off walls and people, people add/remove, signal meter) + 4 node tests, checked it in Chrome. Human checked: open the page and add people.
- 2026-11-29 asked: put the 3D simulator into the admin page, replacing the scenario sketches. AI embedded it as an iframe (campus_app/static/sim.html), add/clear person sets the real CSI replay scenario (1 person / empty) and the page state syncs back, tests updated. Human checked: click Add person in admin and see the board verdict change.
- 2026-11-29 asked: simulator more minimal, people do not move. AI set people still by default and hid titles, toggles, chart and legend in the admin embed. Human checked: look at the admin page.
- 2026-11-29 asked: no camera rotation in admin, slower and clearer waves. AI disabled drag/zoom when embedded, slowed waves (1.6 m/s), drew only up to 2 bounces with thicker lines. Human checked: look at the admin simulator.
- 2026-11-29 asked: remove the PERSON DETECTED box in the admin simulator. AI hid the meter in the embed. Human checked: look at the admin page.
- 2026-11-29 asked: make the admin simulator color minimal. AI added a grey/white palette for the embed (only touched waves stay amber). Human checked: look at the admin page.
- 2026-11-29 asked: waves too chaotic, show clearly how a person disturbs them, maybe red. AI redrew waves: one clean arc from the device that stops at walls and people (shadow), plus a red echo ring sent by each person. Human checked: look at the admin page.
- 2026-11-29 asked: person must not emit waves, show rays that go around the room and turn red and bounce back when they hit a person. AI replaced the echo rings with 15 moving rays (bounce off walls, turn red after hitting a person). Human checked: look at the admin page.
- 2026-11-29 asked: only a Spawn person and a Remove person button, not an add-many button. AI made spawn place one person at a fixed spot, remove clears, hid Clear room. Human checked: look at the admin page.
- 2026-11-29 asked: ray lines should be sinusoidal waves. AI draws each ray pulse as a sine wave across its direction (red after a person hit). Human checked: look at the admin page.
- 2026-11-29 asked: CSI replay labels on the buttons, and go back to wave fronts instead of radial lines. AI restored arc wave fronts (white direct, red only after hitting a person, wall bounces hidden) and added CSI replay captions to the buttons. Human checked: look at the admin page.
- 2026-11-29 asked: Spawn person should show about 3 people. AI spawns 3 people at fixed spots (Remove clears all). Human checked: look at the admin page.
- 2026-11-29 asked: remove team-process files from the public repo. AI removed CLAUDE.md, PLAYBOOK.md, .claude/, scripts/, 4 process docs and PROJECT_HANDOFF.md on branch cleanup/public (still in git history). Human checked: asked for it.

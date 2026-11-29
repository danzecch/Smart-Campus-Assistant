# Requests between lanes
Format: [from lane -> to lane] what you need. Owner marks DONE.
[from software -> all] object_flag.label now also allows cup, phone, book, umbrella (the detector sees them). SPEC Contracts updated. DONE
[from software -> hardware] software needs room_state JSON (state, empty_minutes) to open the camera: lostitems.camera_allowed(room_state). Please publish it in lanes/hardware/HANDOFF.md.
[from demo -> hardware] demo reads room_state constants from lanes/demo/build_site.py (ROOMS). Replace them with your real room_state files when they exist.
[from demo -> software] demo uses lanes/software/demo_output copied to lanes/demo/data. Re-copy after software changes.
- [software -> demo] The kiosk (screen + camera) idea: lost and found already has its own page `lanes/software/kiosk.html`. For one device, lane demo could add the booking form and a live week view of booked hours in site.html and show both on one screen (tabs) or iframe kiosk.html. Needs no change from software. Status: open.

## From software lane to hardware lane (board logic)
- lanes/software/board/board_logic.py is the tested reference of what runs ON the board: Wi-Fi + radar vote, 10 min gate, person drop, new-object box, crop only leaves. Port it to the E84 or use room_node.ino (Velxio). Votes and person detector are simulated stubs. Needs: real vote inputs and the NPU person detector.
- Hardware lane / SPEC owner: door camera design (camera outside next to the door, person shows found item, unlocks only when room empty) replaces the room camera. See lanes/software/board/VELXIO-STEPS.md.

## 2026-11-28 Guard flow (software lane, for SPEC owner)
Team decision: room camera takes a photo before and after class, the board compares and sends only the crop of the new item; a guard gets the alert on a phone (/guard, PIN), confirms and publishes it to the lost list. object_flag stays as is; the kiosk adds `status: pending|found|dismissed` and `guard_confirmed` (additive). SPEC and demo script still say "room camera" without the guard step: please add it.

## 2026-11-28 Guard overview picture (SPEC owner: please confirm)
SPEC says the full photo is deleted. For the guard to verify an alarm, the phone test now keeps ONE side-by-side overview (before | after, faces pixelated, red box) in `kiosk_data/private/`, served only with the guard token, and deletes it as soon as the guard publishes or dismisses. Photos with a face are discarded at once. If the jury reads the rule as "never keep the full photo", turn this off by not calling overview().

## 2026-11-28 Overview now kept while the item is stored (update to the note above)
At the guard's wish the before | after room picture (faces pixelated, red box) stays visible on the guard's "Lost items" list until the item is handed over or removed, then it is deleted; also purged after 30 days. Guard login needed. Same SPEC question as before: it is a kept room picture.

- 2026-11-28 privacy: face blur removed from room camera photos, the overview and guard item photos (it hid parts of items). Still on: kiosk found-item photo. Conflicts with the SPEC privacy line "blur faces": SPEC owner decides (e.g. ceiling camera sees few faces, guard-only, photos deleted after the decision).

- 2026-11-28 booking link (for the teammate who owns the booking system; lane software waits for him, does not touch booking):
  Wanted: when a booked room is empty and the camera finds a left item, (1) the guard sees who booked the room, (2) the booker gets an email about the item.
  Conflict: SPEC contract says `booking.booked_by` is an anonymous hash, never a name. This needs a real contact, so SPEC owners must decide (suggestion: keep the hash in the public site, add a guard-only `booked_by_email` that never reaches the kiosk or the demo page; email only in a labelled SIMULATED outbox unless real SMTP is approved).
  What lane software needs from him: a file or small function `bookings_for(room_id, at_time)` returning `[{room_id, start, end, booked_by_email, booked_by_name}]` (the booking ending last before the item was found).
  What lane software will then do: show "Booked by ..." on the guard alert and list, and send the email (SMTP from environment variables in a git-ignored `.env`, or a simulated outbox file the demo shows).
[from merge -> all] campus_app (port 8000) is now the ONLY MQTT client and the only source of room state. It POSTs room_state to the kiosk (KIOSK_URL, KIOSK_ROOM_MAP z-1-09=K1.07). The kiosk sends guard-published items to campus_app (CAMPUS_URL, CAMPUS_ROOM_MAP K1.07=z-1-09). Do not run room_sim.py / board_sim.py room states at the same time in the demo.
[from merge -> human] SPEC.md still says radar + room K1.07; the merged part is CSI only (radar_vote "unavailable") with the board in Z.1.09. Please update SPEC.md / demo script.

## For the teammate (admin page), Sat 21:30
- Optional button "End of day" on /admin: `fetch(KIOSK_URL + "/api/end_of_day", {method:"POST", body:"{}"})` (kiosk allows CORS). Optional button "Scan room now" -> POST KIOSK_URL/api/auto_scan {"room":"K1.07"}.
- For a short demo set CAMERA_AFTER_MIN=1 in campus_app/.env (10 is the SPEC value).
- Campus lost items: the kiosk asks GET /api/lost and treats status "claimed" as picked up. Keep that field name.

## For Nebi (campus_app admin page), optional
- Pop-ups on /admin when a room is released and when a photo is sent: add ONE line before </body> in the admin page:
  `<script src="http://localhost:8080/admin_toasts.js"></script>` (script is in lanes/software/board/admin_toasts.js, nothing else changes).

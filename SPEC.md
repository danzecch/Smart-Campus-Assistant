# SPEC (early plan)

> **Note:** this is the plan written at the start of the hackathon. Some parts changed: the final solution uses
> Wi-Fi CSI only (recorded CSI replayed to a simulated XIAO ESP32-S3 in Velxio), no radar and no Infineon Live Lab board.
> The final solution is described in [README.md](README.md).

Project: "Alive or Left Behind" (working title). Infineon challenge: Smart Campus Room Assistant on the PSOC Edge E84 via the Infineon Live Lab.

## Key times (needed for the reminders)
- Kickoff: Fri 2026-11-27 18:00 (ASSUMED, not confirmed)
- Working skeleton deadline: Sat 2026-11-28 05:00 (kickoff + 11h, assumed)
- Feature freeze: Sun 2026-11-29 09:00
- Submission: Sun 2026-11-29 13:30 at the latest (deadline assumed 14:00, not confirmed)
- Demo slot and length: not known yet, we plan 3 minutes

## Challenge (official text, shortened)
A room is booked, but nobody is inside. A student looking for a place to work needs to know whether it is free. Elsewhere on the same floor, someone is trying to find an item they lost. Build an interactive assistant that helps students or staff solve one of these everyday problems in shared campus spaces, using the Infineon PSOC Edge E84 board via the Infineon Live Lab. Show one scenario working end to end with the board. Remote hardware and simulated signals are allowed. Two boards exist, one team per board, never book more than one consecutive hour.

## Judging criteria -> proof in the demo
Official criteria and weights are NOT known yet. Ask a mentor. Working assumption: creativity counts most, then challenge fit, proof it works, feasibility, wow moment, safety and privacy.
| Criterion | Weight | What the jury sees that proves it |
|---|---|---|
| Creativity | unknown, assumed highest | Two sensors vote before a room is called empty, and the camera only opens when the room is empty |
| Challenge fit | unknown | Ghost booking and lost item in one story, on the Infineon board |
| Proof it works | unknown | Real board signals where the Live Lab allows, declared simulated signals elsewhere, end to end run |
| Privacy and safety | unknown | No phones tracked, no people filmed, photos with people deleted |
| Presentation | unknown | 3-minute demo, 3D room map with a pin |

## Goal (one sentence)
A student has a booked room that is empty and a friend who lost a backpack. Today they walk around and ask. Our assistant senses the room with Wi-Fi and radar, opens a camera only when the room is empty, and tells them where the free room and the lost item are.

## Demo script (3 minutes, one user flow)
1. Ghost booking (0:00 to 0:45): Mia needs a quiet room. The booking system says K1.07 is taken 14:00 to 16:00. She asks if it is really in use. Wi-Fi sensing shows no movement and radar shows nobody breathing. Answer: "Booked, but empty for 22 min. Free to use."
2. Two sensors, one answer (0:45 to 1:30): same room, three scenes (person walking, person sitting still, empty). Wi-Fi reacts to movement, radar sees breathing. This is why both must agree before a room is called empty.
3. Lost item (1:30 to 2:45): the room has been empty for 10 minutes, so the camera opens. It compares with the morning photo: new object, black backpack, third desk, since 11:20. The full photo is deleted, only the crop stays. A 3D room map shows a pin.
4. Closing line (2:45 to 3:00): "The camera only opens its eye when the room is empty."

## What is real and what is simulated
| Part | Real or simulated | Note |
|---|---|---|
| Board signals (Wi-Fi sensing, radar) | REAL where the Live Lab exposes them, else recorded or simulated and said openly | Decide after the first Live Lab slot, Sat 10:00 |
| Person walking and sitting still scenes | Simulated or recorded | A remote board cannot be staged with a person live |
| Camera photos | Real if the Live Lab exposes the camera, else prepared photos | Say so openly |
| Booking system | Simulated | Small JSON file |
| Room state logic, item detection, assistant, 3D map | REAL, never mocked | This is our work |

## Must-have (the demo fails without these)
- [ ] room_state from presence_signal, with two sensor votes, works on mock scenes (empty, walking, still)
- [x] Item detection from an empty-room baseline photo and a later photo, person photos deleted (lane software, 31 tests, naming accuracy only 3 of 9 on test composites)
- [x] Assistant screen plays the three beats from one click each (lane demo, 48 checks, simulated sensor data)

## Nice-to-have (only after every must-have passes, never after the freeze)
- [ ] 3D room map with pin and item crop
- [ ] Real board stream replaces the mock in beat 1
- [ ] Live camera frame from the Live Lab

## Interfaces between lanes (written BEFORE anyone codes against them)
See "Contracts" below. Presence lane writes room_state, items lane reads it and writes object_flag, demo lane reads both plus booking.

## Lanes
| Lane | Owner | Deliverable |
|---|---|---|
| Hardware = presence sensing | Teammate (nebigoncu132-cpu) | presence_signal frames, room_state with Wi-Fi and radar votes, mock scenes, recorder for the Live Lab stream |
| Software = lost items (merge lead) | Daniele (danzecch) | object_flag from baseline photo diff and a small detector, privacy rules enforced |
| Demo = assistant and 3D map | Daniele | Assistant screen, three one-click beats, 3D room map with pin |
| Pitch | Teammate, Daniele helps | 3-minute script, 5 slides, answers.md for judge questions |

Team of 2: each person owns 2 lanes, AI agents do most of the building. See docs/TEAM-OF-2.md.

## Tech choices (boring and known)
Python for signal logic and item detection, a small local web page for the assistant (three.js or plain canvas for the map), JSON lines for messages, a small pretrained object model for the detector. Infineon PSOC Edge E84 via the Infineon Live Lab (Wi-Fi/Bluetooth chip CYW55513, 60 GHz radar, camera on the AI kit). Which kit the Live Lab uses and what it exposes is UNKNOWN until the first slot.

## Fallbacks
- Live demo fails: backup video + screenshots, keep talking
- Board or Live Lab slot unavailable: recorded and simulated signals, said openly (core logic stays real)
- Wi-Fi CSI not exposed: use RSSI, or radar as the main sensor, keep the two-vote story
- Camera not exposed: prepared photos, said openly
- Wifi fails: phone hotspot, cached data

## Done checklist
- [ ] Demo script runs end to end with no help (`scripts/demo-check.sh`)
- [ ] `./tests/run_all.sh` passes
- [ ] Backup video recorded at freeze
- [ ] Pitch rehearsed 3 times out loud and timed, once with a stranger
- [ ] Submitted at least 30 minutes early
- [ ] `docs/reflection-report.md` filled in

## Contracts (interfaces between lanes)
Every message is one JSON object. Every field has a unit and an example. `source` marks `live` (real board) or `sim` (recording or simulation). A missing field goes into docs/requests.md first. Nobody changes a field name or unit alone.

| Message | Field | Type | Meaning and unit | Example |
|---|---|---|---|---|
| presence_signal | frame_id | int | Counter, starts at 0 per session | 412 |
| presence_signal | ts | string | UTC time, ISO 8601 | 2026-11-28T10:15:03Z |
| presence_signal | sensor | string | wifi_csi, wifi_rssi, or radar | wifi_csi |
| presence_signal | value | float[] | CSI amplitude per subcarrier in dB, or one RSSI in dBm, or radar echo per range bin in dB | [-41.2, -40.8] |
| presence_signal | motion_score | float | Signal variation over the last 5 s, normalised 0 to 1 | 0.04 |
| presence_signal | breathing_energy | float | Radar only: motion energy 0.1 to 0.5 Hz, 0 to 1, otherwise null | 0.02 |
| presence_signal | source | string | live or sim | live |
| room_state | room_id | string | Room code | K1.07 |
| room_state | state | string | occupied or empty | empty |
| room_state | wifi_vote | string | occupied, empty, or unavailable | empty |
| room_state | radar_vote | string | occupied, empty, or unavailable | empty |
| room_state | confidence | float | 0 to 1 | 0.91 |
| room_state | empty_minutes | int | Minutes since both sensors last saw anyone | 22 |
| object_flag | object_id | string | Unique per item | obj-3 |
| object_flag | room_id | string | Room code | K1.07 |
| object_flag | label | string | bag, bottle, laptop, cup, phone, book, umbrella, jacket, or unknown | bag |
| object_flag | x_m | float | Position on the room map, metres right of the board | -0.4 |
| object_flag | y_m | float | Position on the room map, metres in front of the board | 2.1 |
| object_flag | first_seen | string | UTC time the object appeared | 2026-11-28T09:20:00Z |
| object_flag | crop_path | string | Small image of the item only | crops/obj-3.jpg |
| object_flag | photo_deleted | bool | True once the full photo was deleted | true |
| booking | room_id | string | Room code | K1.07 |
| booking | start, end | string | UTC times | 2026-11-28T13:00:00Z |
| booking | booked_by | string | Anonymous hash, never a name | a91f |
| assistant_answer | verdict | string | free_to_use, in_use, or item_found | free_to_use |
| assistant_answer | text | string | One or two sentences for the user | Booked, but empty for 22 min. |
| assistant_answer | pins | list | Items for the 3D map: x_m and y_m plus a label | [{x_m:-0.4, y_m:2.1, label:bag}] |

Camera rule: no photo is taken unless room_state has been empty for at least 10 minutes, and any photo showing a person is deleted.

INTAKE: DONE

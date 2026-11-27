# Lane: hardware

Owner: Teammate (GitHub nebigoncu132-cpu)
Branch: lane/hardware
Owns: Presence sensing: Wi-Fi sensing plus radar vote, mock scenes, recorder for the Live Lab stream.

## Deliverable
Decide if a room is occupied using Wi-Fi sensing (CSI if the Infineon Live Lab board exposes it, otherwise RSSI per packet), with radar as a second vote, and publish `room_state`.

## First tasks (no board needed)
1. Mock generator: `python lanes/hardware/mock.py --scene empty|walking|still` prints valid `presence_signal` frames (see SPEC.md Contracts).
2. Classifier: turns frames into `room_state` with `wifi_vote`, `radar_vote`, `confidence`, `empty_minutes`. It says `empty` only when every available sensor agrees.
3. Recorder: saves whatever stream the Live Lab gives into `lanes/hardware/recordings/<date>.jsonl`.
4. First Live Lab slot checklist: see the spec doc. Write the answers into `docs/requests.md`.

Write `STATUS.md` and `HANDOFF.md` (how to run, a sample `room_state`) after every task.

## Done when
- The lane's part of the demo script works with no help
- ./lanes/hardware/test.sh passes
- PLAN.md has every task ticked

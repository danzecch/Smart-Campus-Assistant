# Lane: software

Owner: Daniele (GitHub danzecch), merge lead
Branch: lane/software
Owns: Lost items: baseline photo diff, small detector, privacy rules. Merges all lanes every 3 hours.

## Deliverable
When `room_state` says empty for at least 10 minutes, take a photo, compare it with the empty-room baseline photo, find changed regions, classify only those regions with a small model (bag, bottle, laptop, jacket), and publish `object_flag`.

## Privacy rules (never break)
- If any person is detected in a photo, delete the whole photo and keep nothing.
- Keep only the crop of the item, its position and the time. Delete the full photo right after processing.
- Confirm an item with a second photo before reporting it.

## First tasks
1. Use a mock `room_state` until `lanes/hardware/HANDOFF.md` has the real one. Use prepared photos if the camera is not available.
2. Tests for: empty room, room with a bag, room with a person (photo deleted, nothing stored), moved chair (no false item).

Write `STATUS.md` and `HANDOFF.md` after every task.

## Done when
- The lane's part of the demo script works with no help
- ./lanes/software/test.sh passes
- PLAN.md has every task ticked

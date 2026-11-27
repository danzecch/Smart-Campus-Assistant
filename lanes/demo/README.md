# Lane: demo

Owner: Daniele (GitHub danzecch)
Branch: lane/demo
Owns: Assistant screen and 3D room map for the 3-minute demo.

## Deliverable
A chat box plus a 3D room map (three.js or plain canvas) with the room, the board and item pins. It reads `room_state`, `object_flag` and `booking`, and produces `assistant_answer`. Until the other lanes exist, use mock files with the three demo answers.

## First tasks
1. Make the three beats work with one click each: ghost booking, two sensors one answer (three scenes side by side), lost item with a pin and the crop.
2. `bash lanes/demo/run_demo.sh` plays all three beats from mock data without errors.

Write `STATUS.md` and `HANDOFF.md` after every task.

## Done when
- The lane's part of the demo script works with no help
- ./lanes/demo/test.sh passes
- PLAN.md has every task ticked

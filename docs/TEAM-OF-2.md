# Team of 2: how we run 4 lanes

Honest truth: a team of 2 cannot out-hand-build teams of 4. We win by scope (smaller, sharper demo) and by AI doing the building while we make decisions and test on real hardware.

## Who owns what
- Person A: Hardware + Demo (anything physical, wiring, the live demo flow, backup video).
- Person B: Software (merge lead) + Pitch (code integration, slides, story, rehearsals).
Swap if skills say otherwise. Decide in the first 10 minutes of kickoff.

## Rules that change with 2 people
1. Scope: ONE core demo moment. Cut half of what a 4 person team would plan. If the intake says more than 3 must-haves, cut to 3.
2. Each person runs autopilot on their 2 lanes at the same time. Max 3 agents per laptop. Second lane needs its own checkout:
   `git worktree add ../<project>-pitch lane/pitch` then run `scripts/autopilot.sh pitch` from that folder (autopilot refuses the wrong branch).
3. Sleep in shifts, never both asleep (schedule.tsv has it). One person always watches `scripts/status.sh`.
4. Handover when swapping: say what runs, what is stuck, what is next. 5 minutes.
5. Merge every 3 hours still, but Person B merges alone: `scripts/merge-lanes.sh`, then Person A pulls.
6. Use sponsor mentors more: with 2 people, an expert 10 minutes saves hours. Ask early (K+2h), not at the end.
7. Usage limits: 2 laptops means 2 Claude accounts. If autopilot exits with code 5 (limit), switch the lane to the other laptop or do the lane by hand with /start-lane.
8. Ask the organizers if teams may be matched with others on site. A third person who owns the pitch only would be worth it.

---
description: Run independent tasks of one lane in parallel in separate git worktrees
argument-hint: <hardware|software|demo|pitch>
---
Lane: $ARGUMENTS
1. Read lanes/$ARGUMENTS/README.md. Pick at most 3 unchecked tasks that touch different files and do not depend on each other. If fewer than 2 qualify, say so and stop.
2. For each, write `docs/fanout/$ARGUMENTS-N.md`: a self-contained prompt with the goal, the files it may touch, and the exact test or observable result that proves it is done.
3. Run `scripts/fanout.sh $ARGUMENTS docs/fanout/$ARGUMENTS-*.md`. It runs each task in its own worktree, merges them one by one into this branch, runs the lane test after each merge, and undoes a merge that breaks the tests.
4. Report in 3 lines: merged, rejected, what is next.

---
description: Start the plan, build, review, test loop for one lane
argument-hint: <hardware|software|demo|pitch>
---
Lane: $ARGUMENTS

1. Confirm you are on branch `lane/$ARGUMENTS` (`git branch --show-current`). If not, stop and tell the human.
2. Read CLAUDE.md, SPEC.md, PLAYBOOK.md and `lanes/$ARGUMENTS/README.md`.
3. Use the planner subagent to write `lanes/$ARGUMENTS/PLAN.md`. Show me the plan and wait for my OK.
4. After my OK, run the loop on the first task: builder, then reviewer, then tester.
5. After each task report in 3 lines: what changed, test result, what is next. Wait for me before the next task.

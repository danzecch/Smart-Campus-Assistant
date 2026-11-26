# Playbook

## The loop (every lane, every task)
1. Planner: break the lane goal into small tasks (max 30 minutes each), each with a test.
2. Builder: do ONE task inside your lane, commit.
3. Reviewer: compare the change with SPEC.md and the demo script, list problems. Does not edit.
4. Tester: run the tests for real. Fail: back to Builder. Pass: next task.

In Claude Code: `/start-lane <lane>` starts the loop. `/review-lane`, `/test-lane` run the other roles.

## People
| # | Lane | Owns |
|---|---|---|
| 1 | Hardware | Boards, sensors, wiring, real-device tests |
| 2 | Software | Core feature, merging lanes every 3 hours |
| 3 | Demo | What the jury sees, the demo script |
| 4 | Pitch | Story, slides, rehearsal, mentors |

## Rhythm
- Friday: spec, lanes, plan. No big code yet.
- Saturday: working version by evening. Merge every 3 hours.
- Sunday: freeze features, bug fixes, backup video, rehearse.

## When agents get stuck
Stop after 2 failed attempts at the same problem. Write what you tried and ask the human.

## Parallel work (inside your lane)
- Max 3 agents at once per lane. More costs more attention than it saves.
- Plan first, then split: only tasks that touch different files and have no order between them.
- Use `/fanout <lane>`: each task runs in its own git worktree, then merges one by one with the lane test after each merge.
- Research and idea work runs in parallel too: `scripts/research.sh`, `/ideate`, `/judge`.

## Team of 2
Read docs/TEAM-OF-2.md. Person A: Hardware + Demo. Person B: Software + Pitch. One core demo moment, max 3 must-haves, sleep in shifts.

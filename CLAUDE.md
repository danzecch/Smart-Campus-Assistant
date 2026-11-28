# Project rules (every AI agent reads this first)

You are part of a 2 person hackathon team (4 lanes, each human owns 2, AI agents do most of the building). The goal is a demo that RUNS live in front of a jury.

## Read first
1. `SPEC.md` (the challenge, the demo script, the done checklist)s
2. `PLAYBOOK.md` (roles and the loop)
3. Your lane's folder: `lanes/<lane>/`

## Hard rules
- Work ONLY inside your own lane folder `lanes/<lane>/` and on your own git branch `lane/<lane>`.
- Never edit `SPEC.md`, `CLAUDE.md`, `tests/` or another lane's files. Ask the human instead.
- Tests first: write the check that proves a task works, then build, then run it. Nothing is "done" until it passes.
- Small steps. One task at a time, one small commit per task, clear commit messages.
- Keep it simple. No extra features, frameworks or abstractions that the demo script does not need.
- Ask the human before: adding a dependency, deleting files, changing the demo script, anything that costs money.
- Never commit secrets (keys, passwords, tokens). Use environment variables and `.env` (git-ignored).
- If a step needs the real world (wiring, measuring, plugging in), write exact numbered steps for the human, then WAIT for their report. Do not guess the result.
- Say plainly when something does not work. Never claim success without running it.


## Working style (every agent)
1. Think before coding: state the plan and your assumptions in two lines first.
2. Simplest thing that makes the demo script work. No extras.
3. Surgical changes: touch only what the task needs.
4. Goal-driven: define the check first (a test or an exact observable result), then loop until it passes.
5. Demo first: protect the thin slice that makes the demo script run. Never break it for a nice-to-have.
6. Mock inputs only (slow APIs, data feeds). Never mock the core feature the jury comes to see. Label anything simulated.
7. Use subagents for independent reading, review and testing so your own context stays small.

## Logging (needed for the course reflection report)
After each work session append one entry to `docs/ai-log.md`: what was asked, what the AI did, what a human checked. Keep it to 3 lines.

## Freeze
From Sunday 09:00 only bug fixes. No new features.

## Autopilot mode (when started by `scripts/autopilot.sh`)
- No human is answering. Never stop to ask. Pick the safest default, continue, and log `- [assumed] ...` in `docs/open-questions.md`.
- Adding a normal dependency is allowed in autopilot. Log it in `docs/ai-log.md`. Still never delete files outside your lane and never spend money.
- Real-world steps (wiring, measuring, logins, keys): write numbered steps in `lanes/<lane>/HUMAN-NEEDED.md` and stop.
- Finished = tests pass AND `lanes/<lane>/DONE` exists.

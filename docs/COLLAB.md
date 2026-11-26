# How agents and humans share work (no Notion needed)

The repo is the shared place. Everything agents need to know lives in files.

## 5 rules
1. One lane = one folder (`lanes/<lane>/`) and one branch (`lane/<lane>`). An agent only edits its own lane folder.
2. Shared code (`src/`, interfaces) is changed only by the merge lead (Person B), or via a request in `docs/requests.md`.
3. Every lane keeps `lanes/<lane>/STATUS.md`: done, doing, blocked, what other lanes can rely on. Update after each task.
4. Interfaces between lanes are written in SPEC.md under "Contracts" (names, formats, ports, message shapes). Change a contract only after writing it there first.
5. Start of every session: `git pull`, then read SPEC.md, docs/requests.md and the STATUS.md of the lanes you depend on. End of session: commit and push.

## Talking between agents
- Need something from another lane? Add a line to `docs/requests.md`: `[from software -> hardware] need sensor readings as JSON, 10 Hz`.
- The owner lane answers in the same file and marks it `DONE`.
- Questions for humans go to `docs/open-questions.md`.

## Two humans, four lanes
- Each human runs sessions on their own two lanes, each lane in its own folder copy (git worktree or clone).
- Commit small and often. Push after every finished task.
- Person B merges every 3 hours, then Person A pulls.

## Chain, not islands: handoffs
Work is a pipeline. Each finished task leaves a handoff that the next lane starts from.
1. When a task is done, the agent writes `lanes/<lane>/HANDOFF.md`: what now exists, how to call it, what is untested, what the next lane should do with it. Then commit and push.
2. Every task in a lane's TASKS.md can say `needs: <lane>/<task>`. A session never starts a task whose needs are not DONE. It reads that lane's HANDOFF.md instead, then branches from the latest merged main.
3. Typical chain: hardware (readings format) -> software (uses it) -> demo (runs both) -> pitch (describes what the demo shows).
4. While a lane waits, it works on the parts that do not need the other lane, using a mock from the Contracts section.
5. After every merge, each agent runs `git pull` and rereads the HANDOFF.md files of the lanes it depends on.

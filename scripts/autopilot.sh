#!/usr/bin/env bash
# Autopilot: plan, build, review, test rounds for ONE lane until tests pass and the lane is DONE.
# Usage: scripts/autopilot.sh <hardware|software|demo|pitch> [max_rounds=6]
# Exit codes: 0 done | 1 cannot start | 2 human step needed | 3 out of rounds | 4 stuck (same failure twice) | 5 usage limit hit
# Requires: intake finished (SPEC.md has "INTAKE: DONE"), you are on branch lane/<lane>.
# Test without the real CLI: CLAUDE_BIN=./scripts/fake-claude.sh scripts/autopilot.sh software 3
set -u
lane="${1:-}"; max="${2:-6}"; CLAUDE_BIN="${CLAUDE_BIN:-claude}"
cd "$(dirname "$0")/.." || exit 1
case "$lane" in hardware|software|demo|pitch) ;; *) echo "usage: $0 <hardware|software|demo|pitch> [rounds]"; exit 1;; esac
[ "$(git branch --show-current)" = "lane/$lane" ] || { echo "Switch first: git checkout lane/$lane"; exit 1; }
grep -q '^INTAKE: DONE' SPEC.md 2>/dev/null || { echo "Intake not finished. On main run: claude, then /intake. Then: git merge main"; exit 1; }
command -v "$CLAUDE_BIN" >/dev/null || { echo "claude CLI not found. Run setup-mac.sh first."; exit 1; }
mkdir -p docs/autopilot; rm -f "lanes/$lane/HUMAN-NEEDED.md"
failures=""; prev=""
for round in $(seq 1 "$max"); do
  echo "=== autopilot $lane round $round/$max ($(date +%H:%M)) ==="
  log="docs/autopilot/$lane-round$round.log"
  prompt="You are running in AUTOPILOT for lane '$lane' (round $round of $max). Nobody will answer questions now.
Read CLAUDE.md, SPEC.md, PLAYBOOK.md, docs/open-questions.md, docs/research/ (if present) and lanes/$lane/README.md.
If lanes/$lane/PLAN.md is missing, use the planner subagent to create it from the task list, thin vertical slice first.
Then work through the unchecked tasks in order. For each: write the check first, builder implements, reviewer (a fresh subagent) checks the diff, tester runs lanes/$lane/test.sh. Fix every failure yourself. Tick the task '- [x]' in lanes/$lane/README.md and make one small git commit.
Use subagents for independent reading, review and testing to keep your own context small.
Never stop to ask a question. When something is unclear choose the safest default, continue, and append '- [assumed] ... | $lane | default used | who answers' to docs/open-questions.md.
If a step needs the real world (wiring, plugging in, measuring, a login, a key) write exact numbered steps to lanes/$lane/HUMAN-NEEDED.md and stop.
When every task passes its test create the empty file lanes/$lane/DONE and append 3 lines to docs/ai-log.md.
Failures from the last round to fix first (may be empty):
$failures"
  "$CLAUDE_BIN" -p "$prompt" --permission-mode acceptEdits --max-turns 80 \
    --allowedTools "Bash(git:*)" "Bash(./lanes/*/test.sh)" "Bash(./tests/run_all.sh)" "Bash(python3:*)" "Bash(pip:*)" "Bash(node:*)" "Bash(npm:*)" "Bash(ls:*)" "Bash(mkdir:*)" "Bash(cat:*)" "Bash(chmod:*)" \
    > "$log" 2>&1
  rc=$?
  git add -A >/dev/null 2>&1; git commit -qm "autopilot $lane round $round" >/dev/null 2>&1 || true
  if grep -qiE 'usage limit|rate limit|limit reached|too many requests|quota' "$log"; then
    echo ">>> USAGE LIMIT hit (see $log). Wait for the reset or let another laptop take over. Run autopilot again later: it resumes from the repo state."; exit 5
  fi
  [ $rc -ne 0 ] && echo "(claude exited with code $rc, probably the turn limit; continuing)"
  if [ -f "lanes/$lane/HUMAN-NEEDED.md" ]; then
    echo ">>> HUMAN NEEDED. Do this, then run autopilot again:"; cat "lanes/$lane/HUMAN-NEEDED.md"; exit 2
  fi
  if out=$("./lanes/$lane/test.sh" 2>&1); then
    if [ -f "lanes/$lane/DONE" ]; then echo ">>> $lane DONE. Tests pass."; exit 0; fi
    failures="Tests pass but the lane is not marked DONE. Finish the remaining tasks in lanes/$lane/README.md."; prev=""
  else
    failures="$(echo "$out" | tail -30)"; echo "tests failed, feeding back"
    h=$(printf %s "$failures" | cksum)
    if [ "$h" = "$prev" ]; then echo ">>> STUCK: the same failure twice. Read $log, split the task smaller or steer with /start-lane $lane."; exit 4; fi
    prev="$h"
  fi
done
echo ">>> Not done after $max rounds. Read docs/autopilot/$lane-round*.log and docs/open-questions.md."
exit 3

#!/usr/bin/env bash
# Run independent tasks of ONE lane in parallel git worktrees, then merge them one by one with the lane test after each.
# Usage: scripts/fanout.sh <lane> <prompt-file> [<prompt-file> ...]   (max 3 run at once)
set -u
lane="${1:-}"; shift || true
CLAUDE_BIN="${CLAUDE_BIN:-claude}"
cd "$(dirname "$0")/.." || exit 1
case "$lane" in hardware|software|demo|pitch) ;; *) echo "usage: $0 <lane> <prompt-file>..."; exit 1;; esac
[ $# -ge 1 ] || { echo "no prompt files"; exit 1; }
[ "$(git branch --show-current)" = "lane/$lane" ] || { echo "Switch first: git checkout lane/$lane"; exit 1; }
git diff --quiet && git diff --cached --quiet || { echo "Commit or stash your changes first"; exit 1; }
root="$(pwd)"; wtdir="$root/../$(basename "$root")-wt"; mkdir -p "$wtdir"
branches=(); i=0
for pf in "$@"; do
  i=$((i+1)); b="fan/$lane-$i"; wt="$wtdir/$lane-$i"
  git worktree remove --force "$wt" >/dev/null 2>&1; git branch -D "$b" >/dev/null 2>&1
  git worktree add -q -b "$b" "$wt" HEAD || { echo "worktree failed for $pf"; continue; }
  branches+=("$b")
  (
    cd "$wt" || exit 1
    "$CLAUDE_BIN" -p "$(cat "$root/$pf" 2>/dev/null || cat "$pf")
You are one of several agents working in parallel on lane '$lane'. Touch ONLY the files this task needs. Write or run the check first. Commit when it passes. Never ask questions: choose the safest default and note it in docs/open-questions.md." \
      --permission-mode acceptEdits --max-turns 60 \
      --allowedTools "Bash(git:*)" "Bash(./lanes/*/test.sh)" "Bash(python3:*)" "Bash(pip:*)" "Bash(node:*)" "Bash(npm:*)" "Bash(ls:*)" "Bash(mkdir:*)" "Bash(cat:*)" "Bash(chmod:*)" \
      > "$wtdir/$lane-$i.log" 2>&1
    git add -A >/dev/null 2>&1; git commit -qm "fanout $lane task $i" >/dev/null 2>&1 || true
  ) &
  [ $((i % 3)) -eq 0 ] && wait
done
wait
merged=0; rejected=0
for b in ${branches[@]+"${branches[@]}"}; do
  before=$(git rev-parse HEAD)
  if ! git merge --no-edit -q "$b" >/dev/null 2>&1; then
    git merge --abort >/dev/null 2>&1; echo "[REJECT] $b: merge conflict (resolve by hand or re-run alone)"; rejected=$((rejected+1)); continue
  fi
  if out=$("./lanes/$lane/test.sh" 2>&1); then echo "[MERGED] $b"; merged=$((merged+1))
  else git reset -q --hard "$before"; echo "[REJECT] $b: lane test failed"; echo "$out" | tail -8; rejected=$((rejected+1)); fi
done
for b in ${branches[@]+"${branches[@]}"}; do
  n=${b##*-}; git worktree remove --force "$wtdir/$lane-$n" >/dev/null 2>&1; git branch -D "$b" >/dev/null 2>&1
done
echo "fanout done: $merged merged, $rejected rejected. Logs: $wtdir"
[ $rejected -eq 0 ]

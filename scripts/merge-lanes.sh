#!/usr/bin/env bash
# Merge lane branches into main one at a time. Runs the tests after each merge.
# On a conflict or a test failure it stops and puts main back exactly as it was.
cd "$(dirname "$0")/.." || exit 1
git fetch --all -q 2>/dev/null
git switch main || exit 1
for lane in hardware software demo pitch; do
  ref="lane/$lane"
  git rev-parse --verify -q "origin/$ref" >/dev/null && ref="origin/$ref"
  git rev-parse --verify -q "$ref" >/dev/null || { echo "[skip] $lane (no branch)"; continue; }
  before=$(git rev-parse HEAD)
  echo "== merging $ref"
  if ! git merge --no-ff -m "Merge $ref" "$ref"; then
    echo "CONFLICT in $ref. Resolve it with the lane owner, then run this again."
    git merge --abort; exit 1
  fi
  if ! ./tests/run_all.sh; then
    echo "TESTS FAILED after merging $ref. Putting main back."
    git reset --hard "$before"; exit 1
  fi
done
echo "All lanes merged and tests pass."

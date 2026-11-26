#!/usr/bin/env bash
# Runs every lane's test.sh and reports a summary. Exit 1 if any lane fails.
cd "$(dirname "$0")/.." || exit 1
fail=0
for lane in hardware software demo pitch; do
  t="lanes/$lane/test.sh"
  [ -x "$t" ] || { echo "[skip] $lane (no test.sh)"; continue; }
  if out=$("$t" 2>&1); then
    if echo "$out" | grep -q "NO TESTS YET"; then echo "[warn] $lane: no tests yet"; else echo "[pass] $lane"; fi
  else
    echo "[FAIL] $lane"; echo "$out" | tail -20; fail=1
  fi
done
[ $fail -eq 0 ] && echo "ALL PASS" || echo "SOME FAILED"
exit $fail

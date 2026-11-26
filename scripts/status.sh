#!/usr/bin/env bash
# One-screen team status: branches, last commits, tests, open questions, blockers.
cd "$(dirname "$0")/.." || exit 1
echo "== Lanes =="
for lane in hardware software demo pitch; do
  b="lane/$lane"
  if git rev-parse --verify -q "$b" >/dev/null; then
    last=$(git log -1 --format='%cr: %s' "$b" 2>/dev/null)
    flags=""
    [ -f "lanes/$lane/DONE" ] && flags="$flags [DONE]"
    [ -f "lanes/$lane/HUMAN-NEEDED.md" ] && flags="$flags [HUMAN NEEDED]"
    done=$(git show "$b:lanes/$lane/README.md" 2>/dev/null | grep -c "^- \[x\]"); todo=$(git show "$b:lanes/$lane/README.md" 2>/dev/null | grep -c "^- \[ \]")
    echo "$lane$flags | tasks $done done, $todo open | $last"
  fi
done
echo; echo "== Tests =="; ./tests/run_all.sh 2>&1 | tail -8
echo; echo "== Open questions =="; grep -E '^\- \[(open|assumed)\]' docs/open-questions.md || echo "none"
echo; echo "== Human needed =="
found=0; for f in lanes/*/HUMAN-NEEDED.md; do [ -f "$f" ] && { echo "--- $f"; head -15 "$f"; found=1; }; done
[ $found -eq 0 ] && echo "none"
exit 0

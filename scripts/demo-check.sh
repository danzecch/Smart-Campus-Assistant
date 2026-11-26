#!/usr/bin/env bash
# Runs the tests, then walks you through the demo script from SPEC.md step by step.
cd "$(dirname "$0")/.." || exit 1
./tests/run_all.sh || echo "(tests failing, fix those first)"
echo
echo "Demo script. Run each step for real and answer y/n."
fails=0
while IFS= read -r line; do
  step=$(echo "$line" | sed -n 's/^[0-9]\{1,2\}\. \(.*\)$/\1/p')
  [ -z "$step" ] && continue
  read -r -p "Step: $step  works? [y/n] " a </dev/tty
  [ "$a" = "y" ] || { echo "  -> NOT working: $step"; fails=$((fails+1)); }
done < <(awk '/^## Demo script/{f=1;next} /^## /{f=0} f' SPEC.md)
echo
[ $fails -eq 0 ] && echo "Demo script OK." || echo "$fails step(s) not working."
echo "Record a backup video once it is all OK."

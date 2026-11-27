#!/usr/bin/env bash
# Lane software tests. Exit 0 = pass.
cd "$(dirname "$0")"
python3 -m pytest -q tests 2>&1 | tail -15
exit "${PIPESTATUS[0]}"

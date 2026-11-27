#!/usr/bin/env bash
# Lane demo tests. Exit 0 = pass.
cd "$(dirname "$0")" && python3 check_site.py | grep -v '^PASS'; exit "${PIPESTATUS[0]}"

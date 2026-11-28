#!/bin/bash
# Keeps the kiosk running on http://localhost:8080. Every 30 s: git pull; if the code changed, restart the kiosk.
cd "$(dirname "$0")/../.." || exit 1
[ -x .venv/bin/python ] || { PY=$(ls /opt/homebrew/bin/python3.12 /usr/local/bin/python3.12 2>/dev/null | head -1); "${PY:-python3}" -m venv .venv; }
.venv/bin/pip install -q -r lanes/software/requirements.txt
start() { lsof -ti :8080 | xargs kill 2>/dev/null; KIOSK_HOST=0.0.0.0 .venv/bin/python lanes/software/kiosk_server.py 8080 >> /tmp/kiosk.log 2>&1 & PID=$!; }
start
while true; do
  sleep 30
  OLD=$(git rev-parse HEAD)
  git pull -q origin lane/software 2>/dev/null
  if [ "$(git rev-parse HEAD)" != "$OLD" ]; then
    .venv/bin/pip install -q -r lanes/software/requirements.txt
    kill "$PID" 2>/dev/null; sleep 1; start
  fi
  kill -0 "$PID" 2>/dev/null || start
done

#!/bin/bash
# Keeps the kiosk running on http://localhost:8080. Every 30 s: git pull, git push (commits made on this Mac, e.g. by an AI agent), and if the code changed, restart the kiosk.
cd "$(dirname "$0")/../.." || exit 1
[ -x .venv/bin/python ] || { PY=$(ls /opt/homebrew/bin/python3.12 /usr/local/bin/python3.12 2>/dev/null | head -1); "${PY:-python3}" -m venv .venv; }
.venv/bin/pip install -q -r lanes/software/requirements.txt
start() { lsof -ti :8080 | xargs kill 2>/dev/null; KIOSK_HOST=0.0.0.0 .venv/bin/python lanes/software/kiosk_server.py 8080 >> /tmp/kiosk.log 2>&1 & PID=$!; }
start
LAST=$(git rev-parse HEAD)
while true; do
  sleep 30
  git pull -q origin lane/software 2>/dev/null
  git push -q origin lane/software 2>>/tmp/kiosk-push.log || echo "$(date) push failed" >> /tmp/kiosk-push.log
  if [ "$(git rev-parse HEAD)" != "$LAST" ]; then
    LAST=$(git rev-parse HEAD)
    .venv/bin/pip install -q -r lanes/software/requirements.txt
    kill "$PID" 2>/dev/null; sleep 1; start
  fi
  kill -0 "$PID" 2>/dev/null || start
done

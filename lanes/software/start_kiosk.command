#!/bin/bash
# Double-click on the Mac: updates the code, starts the kiosk on http://localhost:8080
cd "$(dirname "$0")/../.." || exit 1
git pull -q origin lane/software || echo "(git pull failed, using the code that is here)"
if [ ! -x .venv/bin/python ]; then
  PY=$(ls /opt/homebrew/bin/python3.12 /usr/local/bin/python3.12 2>/dev/null | head -1)
  "${PY:-python3}" -m venv .venv || exit 1
fi
.venv/bin/pip install -q -r lanes/software/requirements.txt
lsof -ti :8080 | xargs kill 2>/dev/null
(sleep 2; open http://localhost:8080) &
KIOSK_HOST=0.0.0.0 exec .venv/bin/python lanes/software/kiosk_server.py 8080

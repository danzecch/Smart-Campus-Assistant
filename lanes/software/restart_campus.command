#!/bin/bash
# Double-click: (re)starts the campus booking website on port 8000 so it reads campus_app/.env again (SMTP, public link).
# Keep this Terminal window open while the site runs.
cd "$(dirname "$0")/../../campus_app" || exit 1
lsof -ti :8000 | xargs kill 2>/dev/null
sleep 2
exec ../.venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8000

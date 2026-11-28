#!/bin/bash
# Double-click once (after the campus website runs on this Mac at port 8000). The kiosk then tells the booking website
# about every item the guard publishes, and the website emails the person who booked the room.
# Writes a git-ignored file, restarts the kiosk (the supervisor starts it again within seconds). To switch off: delete .tools/campus_url.
cd "$(dirname "$0")" || exit 1
mkdir -p .tools
printf '%s\n' "${1:-http://127.0.0.1:8000}" > .tools/campus_url
echo "Saved. The kiosk now sends published items to ${1:-http://127.0.0.1:8000}"
lsof -ti :8080 | xargs kill 2>/dev/null
sleep 20
open http://localhost:8080/guard

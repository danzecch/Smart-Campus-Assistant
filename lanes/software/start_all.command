#!/bin/bash
# Double-click: (re)starts the kiosk + public tunnel, waits for the public link, copies the phone link, opens the pages.
# Safe to run any time. If autostart is installed (install_autostart.command) everything also starts by itself at login.
cd "$(dirname "$0")/../.." || exit 1
UIDN=$(id -u)
if launchctl print "gui/$UIDN/com.campus.kiosk" >/dev/null 2>&1; then
  launchctl kickstart -k "gui/$UIDN/com.campus.kiosk"          # restart the background service
else
  pkill -f kiosk_supervisor.sh 2>/dev/null
  nohup bash lanes/software/kiosk_supervisor.sh >> /tmp/kiosk-agent.log 2>&1 &
fi
echo "Starting... (first start can take a minute)"
for i in $(seq 1 60); do
  sleep 2
  J=$(curl -s --max-time 2 http://localhost:8080/api/info) && [ -n "$J" ] || continue
  URL=$(echo "$J" | sed -n 's/.*"tunnel_url": *"\([^"]*\)".*/\1/p')
  [ -n "$URL" ] && break
done
echo
echo "Kiosk:         http://localhost:8080"
if [ -n "$URL" ]; then
  echo "Phone camera:  $URL/phone"
  echo "Guard (PIN):   $URL/guard"
  printf '%s/phone' "$URL" | pbcopy && echo "(phone link copied to the clipboard)"
else
  echo "No public link yet (no internet, or the tunnel is not installed: run install_tunnel.command once)."
fi
open http://localhost:8080
sleep 5

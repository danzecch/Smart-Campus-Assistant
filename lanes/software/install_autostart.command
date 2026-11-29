#!/bin/bash
# Run ONCE (double-click). The kiosk then starts by itself at every login, restarts if it crashes,
# and picks up new code from GitHub within 30 s. Undo: launchctl bootout gui/$(id -u)/com.campus.kiosk
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
PLIST="$HOME/Library/LaunchAgents/com.campus.kiosk.plist"
mkdir -p "$HOME/Library/LaunchAgents"
cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>com.campus.kiosk</string>
<key>ProgramArguments</key><array><string>/bin/bash</string><string>$REPO/lanes/software/kiosk_supervisor.sh</string></array>
<key>RunAtLoad</key><true/><key>KeepAlive</key><true/>
<key>EnvironmentVariables</key><dict><key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string></dict>
<key>StandardOutPath</key><string>/tmp/kiosk-agent.log</string><key>StandardErrorPath</key><string>/tmp/kiosk-agent.log</string>
</dict></plist>
PL
launchctl bootout "gui/$(id -u)/com.campus.kiosk" 2>/dev/null
launchctl bootstrap "gui/$(id -u)" "$PLIST" && echo "Installed. The kiosk starts by itself now: http://localhost:8080"
sleep 3; open http://localhost:8080

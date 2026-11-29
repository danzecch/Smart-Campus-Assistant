#!/bin/bash
# Run ONCE (double-click). Downloads cloudflared (free, no account) next to the kiosk and restarts the kiosk.
# The kiosk then prints a public https link (also shown on the kiosk page). Undo: delete lanes/software/.tools
cd "$(dirname "$0")" || exit 1
mkdir -p .tools && cd .tools || exit 1
case "$(uname -m)" in arm64) A=arm64 ;; *) A=amd64 ;; esac
curl -fsSL -o cf.tgz "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-darwin-$A.tgz" || { echo "Download failed."; exit 1; }
tar xzf cf.tgz cloudflared && rm cf.tgz && chmod +x cloudflared
xattr -d com.apple.quarantine cloudflared 2>/dev/null
./cloudflared --version
lsof -ti :8080 | xargs kill 2>/dev/null   # the supervisor starts the kiosk again within seconds
echo "Done. Open http://localhost:8080 in about 20 seconds: the public link is shown at the top."
sleep 20; open http://localhost:8080

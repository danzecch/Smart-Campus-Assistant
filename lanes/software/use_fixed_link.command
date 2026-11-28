#!/bin/bash
# Run after copying the "run tunnel" command from the Cloudflare tunnel page (the copy button).
# Takes the token from the clipboard, stores it in .tools/ (git-ignored, only you can read it), clears the clipboard,
# and restarts the kiosk so it uses the fixed address instead of a random one.
cd "$(dirname "$0")" || exit 1
HOST="${1:-https://lost.olivotics.com}"
TOKEN=$(pbpaste | grep -o 'eyJ[A-Za-z0-9_=-]\{40,\}' | head -1)
if [ -z "$TOKEN" ]; then echo "No tunnel token in the clipboard. Copy the command on the Cloudflare page first."; sleep 8; exit 1; fi
[ -x .tools/cloudflared ] || { echo "Run install_tunnel.command first."; sleep 8; exit 1; }
umask 077
printf '%s\n' "$TOKEN" > .tools/tunnel_token
printf '%s\n' "$HOST" > .tools/public_url
pbcopy < /dev/null
echo "Saved. Fixed address: $HOST"
lsof -ti :8080 | xargs kill 2>/dev/null     # the supervisor starts the kiosk again within seconds
sleep 25
open "$HOST/guard"

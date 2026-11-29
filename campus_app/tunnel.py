"""
Tunnel helper: keeps a free localhost.run tunnel to the website open and handles link changes.

- reconnects automatically when the tunnel drops
- every time localhost.run hands out a new link, it updates the website (QR codes + email links)
- prints the link for the board in big letters: paste it into the Velxio Serial Monitor

Usage (website must run on port 8000):  ../.venv/bin/python tunnel.py
"""
import json, os, subprocess, sys, time, urllib.request
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(HERE, ".env"))
except ImportError:
    pass
SITE = "http://127.0.0.1:8000"
CMD = ["ssh", "-T", "-o", "StrictHostKeyChecking=accept-new", "-o", "ServerAliveInterval=30",
       "-o", "ServerAliveCountMax=6", "-o", "ExitOnForwardFailure=yes",
       "-R", "80:localhost:8000", "nokey@localhost.run", "--", "--output", "json"]


def tell_website(url):
    req = urllib.request.Request(f"{SITE}/api/admin/public-link", json.dumps({"url": url}).encode(),
                                 {"Content-Type": "application/json", "X-Admin-Key": os.getenv("ADMIN_KEY", "")})
    try:
        urllib.request.urlopen(req, timeout=5).read()
        return "website updated (QR codes + email links)"
    except Exception as e:  # noqa: BLE001
        return f"could not update website ({e}); is it running on port 8000?"


def banner(addr, note):
    line = "=" * 64
    print(f"\n{line}\n  {datetime.now():%H:%M:%S}  NEW TUNNEL LINK\n\n"
          f"  Board (paste into the Velxio Serial Monitor, press Send):\n\n"
          f"      http://{addr}\n\n"
          f"  Phones / QR codes:  https://{addr}\n  {note}\n{line}\n", flush=True)


def run_once():
    p = subprocess.Popen(CMD, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    for raw in p.stdout:
        raw = raw.strip()
        if not raw.startswith("{"):
            continue
        try:
            ev = json.loads(raw)
        except ValueError:
            continue
        addr = (ev.get("data") or {}).get("address")
        if ev.get("type", "").endswith("tunnel.registered") and addr:
            banner(addr, tell_website(f"https://{addr}"))
        elif ev.get("type", "").endswith("unregistered"):
            print(f"{datetime.now():%H:%M:%S}  tunnel link {addr or ''} removed, waiting for the new one…", flush=True)
    return p.wait()


if __name__ == "__main__":
    print("Starting tunnel to the website on port 8000 … (Ctrl-C to stop)", flush=True)
    while True:
        try:
            code = run_once()
        except KeyboardInterrupt:
            sys.exit(0)
        print(f"{datetime.now():%H:%M:%S}  tunnel closed (code {code}), reconnecting in 3 s…", flush=True)
        try:
            time.sleep(3)
        except KeyboardInterrupt:
            sys.exit(0)

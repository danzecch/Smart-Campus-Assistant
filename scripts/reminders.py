#!/usr/bin/env python3
"""Timed reminders for the hackathon. Notifications on macOS (and speech for lines starting with !).
Usage: scripts/reminders.py --kickoff "2026-11-27 18:00" --deadline "2026-11-29 14:00" [--dry-run] [--file docs/schedule.tsv] [--scale 1.0]
Run it in its own Terminal tab and leave it open. --scale is only for testing (0.01 = 100x faster)."""
import argparse, datetime as dt, subprocess, sys, time, platform, os

def parse_off(tok, kick, dead):
    tok = tok.strip()
    sign = 1 if tok[1] == "+" else -1
    base = kick if tok[0] == "K" else dead
    h, m = tok[2:].split(":")
    return base + sign * dt.timedelta(hours=int(h), minutes=int(m))

def load(path, kick, dead):
    ev = []
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if not line.strip() or line.startswith("#"):
            continue
        when, msg = line.split("\t", 1)
        if when.startswith("EVERY"):
            # EVERY HH:MM FROM K+.. UNTIL D-..
            parts = when.split()
            h, m = parts[1].split(":")
            step = dt.timedelta(hours=int(h), minutes=int(m))
            t, end = parse_off(parts[3], kick, dead), parse_off(parts[5], kick, dead)
            while t <= end:
                ev.append((t, msg)); t += step
        else:
            ev.append((parse_off(when, kick, dead), msg))
    return sorted(ev)

def notify(msg):
    loud = msg.startswith("!")
    msg = msg.lstrip("! ").strip()
    print(f"[{dt.datetime.now():%a %H:%M}] {msg}", flush=True)
    if platform.system() == "Darwin":
        safe = msg.replace('\\', ' ').replace('"', "'")
        subprocess.run(["osascript", "-e", f'display notification "{safe}" with title "Campus Compile" sound name "Glass"'], check=False)
        if loud:
            subprocess.run(["say", safe[:120]], check=False)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kickoff", required=True); ap.add_argument("--deadline", required=True)
    ap.add_argument("--file", default=os.path.join(os.path.dirname(__file__), "..", "docs", "schedule.tsv"))
    ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--scale", type=float, default=1.0)
    a = ap.parse_args()
    fmt = "%Y-%m-%d %H:%M"
    kick, dead = dt.datetime.strptime(a.kickoff, fmt), dt.datetime.strptime(a.deadline, fmt)
    if dead <= kick:
        sys.exit("deadline must be after kickoff")
    ev = load(a.file, kick, dead)
    if a.dry_run:
        for t, msg in ev:
            print(f"{t:%a %d.%m %H:%M}  {msg.lstrip('! ')}")
        print(f"{len(ev)} reminders"); return
    start = time.time(); origin = ev[0][0] if a.scale != 1.0 else None
    for t, msg in ev:
        if a.scale == 1.0:
            wait = (t - dt.datetime.now()).total_seconds()
        else:
            wait = (t - origin).total_seconds() * a.scale - (time.time() - start)
        if wait < -60 and a.scale == 1.0:
            continue  # already in the past
        if wait > 0:
            time.sleep(wait)
        notify(msg)

if __name__ == "__main__":
    main()

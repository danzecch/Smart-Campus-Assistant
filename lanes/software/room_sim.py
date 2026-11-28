"""Room simulator: replays the office photos through the real camera gate and sends the results to the kiosk site.

Story (sim minutes): people are in the room until minute 0, then it is empty. The camera stays locked until the room
has been empty 10 minutes (lostitems.camera_allowed), then it scans. Found items are POSTed to the kiosk and show up
on the website. Everything is labelled source=sim. Photos are real, the room_state is simulated.

  python3 room_sim.py [--url http://localhost:8080] [--speed 1.0]     (speed = real seconds per sim minute)
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import json
import os
import sys
import tempfile
import time
import urllib.request

import hashlib

import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lostitems as L  # noqa: E402

OFFICE = os.path.join(HERE, "testdata", "office")
ROOM = "K1.07"
CAMERAS = [("A", "A_umbrella"), ("B", "B_bottle")]  # two camera views of the same room: (empty photo prefix, photo with item)
CEILING = [(0.0, 0.0, 1.0, 0.30)]


def _img(name, scale=0.6):
    return cv2.resize(cv2.imread(os.path.join(OFFICE, name + ".jpg")), None, fx=scale, fy=scale)


def _post(url, obj):
    req = urllib.request.Request(url, json.dumps(obj).encode(), {"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req).read())


def stable_id(sc, flag) -> str:
    """Same item in the same place gets the same id on every run, so a second run does not duplicate it."""
    box = next(c.box for c in sc.cands if c.object_id == flag["object_id"])
    return "obj-" + hashlib.md5(f"{sc.room_id}{[round(v / 20) for v in box]}".encode()).hexdigest()[:6]


def make_scanners(det):
    out = tempfile.mkdtemp()
    res = []
    for view, photo in CAMERAS:
        sc = L.ItemScanner(ROOM, _img(f"{view}_empty"), det, os.path.join(out, view), align=True,
                           min_frac=0.0006, small_unknown=True, ignore_zones=CEILING)
        res.append((sc, _img(photo)))
    return res


def run(url: str, until_minute: int = 12, person_returns_at: int | None = None, speed: float = 0.0,
        detector=None) -> list[dict]:
    det = detector or L.OnnxDetector()
    scanners = make_scanners(det)
    log, t0 = [], dt.datetime(2026, 11, 28, 9, 0, tzinfo=dt.timezone.utc)
    for m in range(-3, until_minute + 1):
        if person_returns_at is not None and m >= person_returns_at:
            state = {"room_id": ROOM, "state": "occupied", "empty_minutes": 0, "camera": "locked", "source": "sim", "no_auto": True}
            _post(url + "/api/room_state", state)
            log.append({"event": "locked", "minute": m})
            break
        empty = max(0, m)
        rs = {"state": "empty" if m >= 0 else "occupied", "empty_minutes": empty}
        rs["camera"] = "open" if L.camera_allowed(rs) else "locked"
        _post(url + "/api/room_state", dict(rs, room_id=ROOM, source="sim", no_auto=True))
        log.append({"event": "state", "minute": m, **rs})
        if rs["camera"] == "open":
            ts = (t0 + dt.timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M:%SZ")
            for sc, photo in scanners:
                res = sc.scan(photo.copy(), ts, empty)  # the photo only lives in memory, never on disk
                log.append({"event": "scan", "minute": m, "status": res["status"]})
                for f in res["flags"]:
                    crop = open(os.path.join(sc.out_dir, f["crop_path"]), "rb").read()
                    f = dict(f, object_id=stable_id(sc, f))
                    _post(url + "/api/flag", {"flag": dict(f, source="sim"),
                                              "crop": "data:image/jpeg;base64," + base64.b64encode(crop).decode()})
                    log.append({"event": "flag", "minute": m, "label": f["label"]})
        if speed:
            time.sleep(speed)
    return log


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8080")
    ap.add_argument("--speed", type=float, default=1.0)
    a = ap.parse_args()
    for e in run(a.url, speed=a.speed):
        print(e)

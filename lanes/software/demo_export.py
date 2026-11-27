"""Build demo_output/ (object_flag.jsonl + crops) from the real-photo test scenes, for the demo lane."""
import json
import os
import shutil

import cv2

import lostitems as L

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "demo_output")
shutil.rmtree(OUT, ignore_errors=True)
M = json.load(open(os.path.join(HERE, "testdata", "manifest.json")))
det = L.OnnxDetector()
PLAN = [  # scene tag, room, first_seen
    ("bottle_1", "K1.03", "2026-11-28T08:40:00Z"),
    ("book_0", "K2.11", "2026-11-28T09:05:00Z"),
    ("bag_1", "K1.07", "2026-11-28T11:45:00Z"),
]
by = {s["tag"]: s for s in M["scenes"]}
for tag, room, ts in PLAN:
    s = by[tag]
    base, photo = (cv2.imread(os.path.join(HERE, "testdata", s[k])) for k in ("base", "photo"))
    sc = L.ItemScanner(room, base, det, OUT)
    sc.scan(photo, ts, 25)
    r = sc.scan(photo, ts, 30)
    print(tag, room, [f["label"] for f in r["flags"]])

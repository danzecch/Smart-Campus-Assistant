"""python3 cli.py --baseline base.jpg --photo now.jpg --room K1.07 --empty-minutes 22 [--out out]
Run twice with the same photo (or two photos) to confirm an item. The photo file is deleted afterwards."""
import argparse
import datetime
import json

import cv2

import lostitems as L

ap = argparse.ArgumentParser()
ap.add_argument("--baseline", required=True)
ap.add_argument("--photo", required=True)
ap.add_argument("--room", default="K1.07")
ap.add_argument("--empty-minutes", type=int, required=True)
ap.add_argument("--out", default="out")
ap.add_argument("--keep-photo", action="store_true")
a = ap.parse_args()
sc = L.ItemScanner(a.room, cv2.imread(a.baseline), L.OnnxDetector(), a.out)
ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
print(json.dumps(sc.scan(cv2.imread(a.photo), ts, a.empty_minutes, None if a.keep_photo else a.photo), indent=1))

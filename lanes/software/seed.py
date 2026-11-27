"""Fill a kiosk catalog with real item photos (COCO128 crops) so the demo has something to search."""
import json
import os
import sys

import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import finder as F  # noqa: E402
import lostitems as L  # noqa: E402

DATA = os.path.join(HERE, "testdata")
ROOMS = ["K1.03", "K1.07", "K2.11", "K1.03", "K2.11", "K1.07", "K1.03", "K2.11"]


def seed(root: str, detector=None):
    cat = F.Catalog(root)
    if cat.items():
        return cat
    man = json.load(open(os.path.join(DATA, "manifest.json")))
    for n, s in enumerate(man["scenes"]):
        if s["label"] not in L.ITEM_LABELS.values():
            continue
        img = cv2.imread(os.path.join(DATA, s["photo"]))  # empty room + pasted item at box
        x1, y1, x2, y2 = s["box"]
        h, w = img.shape[:2]
        crop = img[max(0, y1 - 8):min(h, y2 + 8), max(0, x1 - 8):min(w, x2 + 8)]
        oid = "fnd-seed%02d" % n
        rel = f"crops/{oid}.jpg"
        cv2.imwrite(os.path.join(root, rel), crop)
        day = 27 if n % 2 == 0 else 28
        cat.add({"object_id": oid, "room_id": ROOMS[n % len(ROOMS)], "label": s["label"],
                 "x_m": 0.0, "y_m": 0.0, "first_seen": f"2026-11-{day}T{8 + n:02d}:{10 * n % 60:02d}:00Z",
                 "crop_path": rel, "photo_deleted": True, "color": F.dominant_color(crop),
                 "note": "", "via": "kiosk", "source": "sim"})
    return cat


if __name__ == "__main__":
    seed(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "kiosk_data"))

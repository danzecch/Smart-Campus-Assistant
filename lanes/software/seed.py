"""Optional start data for the kiosk: the items found in the office photos (same pipeline as room_sim)."""
import base64
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import finder as F  # noqa: E402
import lostitems as L  # noqa: E402
import room_sim as R  # noqa: E402


def seed(root: str, detector=None):
    cat = F.Catalog(root)
    if cat.items():
        return cat
    det = detector or L.OnnxDetector()
    for sc, photo in R.make_scanners(det):
        sc.scan(photo.copy(), "2026-11-28T09:10:00Z", 10)
        for f in sc.scan(photo.copy(), "2026-11-28T09:11:00Z", 10)["flags"]:
            f = dict(f, object_id=R.stable_id(sc, f), source="sim")
            rel = f"crops/{f['object_id']}.jpg"
            raw = open(os.path.join(sc.out_dir, f["crop_path"]), "rb").read()
            open(os.path.join(root, rel), "wb").write(raw)
            import cv2, numpy as np
            crop = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
            cat.add(dict(f, crop_path=rel, color=F.dominant_color(crop), note="", via="room_camera"))
    return cat


if __name__ == "__main__":
    seed(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "kiosk_data"))

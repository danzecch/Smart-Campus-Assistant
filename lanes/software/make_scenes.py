"""Build test scenes from real photos (COCO128, downloaded from GitHub).

An "empty room" is a real photo without items or people. A "scene" is the same photo with a real
item cut out of another COCO photo pasted in. Ground truth is known, so tests can measure recall.

Usage: python make_scenes.py /path/to/coco128   (see fetch_data.sh)
"""
import glob
import json
import os
import random
import sys

import cv2
import numpy as np

from lostitems import COCO, ITEM_LABELS, OnnxDetector

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "testdata")
W, H = 640, 480


def load_labels(root):
    per = {}
    for f in sorted(glob.glob(os.path.join(root, "labels/train2017/*.txt"))):
        k = os.path.basename(f)[:-4]
        if not os.path.exists(os.path.join(root, "images/train2017", k + ".jpg")):
            continue
        rows = [l.split() for l in open(f) if l.strip()]
        per[k] = [(COCO[int(r[0])], *map(float, r[1:])) for r in rows]
    return per


def read(root, k):
    return cv2.imread(os.path.join(root, "images/train2017", k + ".jpg"))


def fit(img):
    """Center-crop to 4:3 then resize to 640x480."""
    h, w = img.shape[:2]
    tw = int(h * 4 / 3)
    if tw <= w:
        x = (w - tw) // 2
        img = img[:, x:x + tw]
    else:
        th = int(w * 3 / 4)
        y = (h - th) // 2
        img = img[y:y + th]
    return cv2.resize(img, (W, H))


def crops(root, per, names, min_px=60, det=None):
    out = []
    for k, rows in per.items():
        img = None
        for n, cx, cy, bw, bh in rows:
            if n in names:
                img = img if img is not None else read(root, k)
                h, w = img.shape[:2]
                x1, y1 = int((cx - bw / 2) * w), int((cy - bh / 2) * h)
                x2, y2 = int((cx + bw / 2) * w), int((cy + bh / 2) * h)
                if x2 - x1 >= min_px and y2 - y1 >= min_px:
                    p = int(0.12 * max(x2 - x1, y2 - y1))  # a little real context around the item
                    c = img[max(0, y1 - p):y2 + p, max(0, x1 - p):x2 + p].copy()
                    if det and "person" not in names and any(d.name == "person" and d.conf >= 0.3 for d in det.detect(c, conf=0.3)):
                        continue  # keep people out of item and furniture crops
                    out.append((n, k, c))
    return out


def paste(bg, crop, long_side, cx, cy):
    """Paste crop with feathered edges. Returns image and the pasted box."""
    ch, cw = crop.shape[:2]
    s = long_side / max(ch, cw)
    crop = cv2.resize(crop, (max(8, int(cw * s)), max(8, int(ch * s))))
    ch, cw = crop.shape[:2]
    x1 = int(np.clip(cx - cw // 2, 0, W - cw))
    y1 = int(np.clip(cy - ch // 2, 0, H - ch))
    alpha = np.ones((ch, cw), np.float32)
    f = max(2, min(ch, cw) // 12)
    alpha = cv2.GaussianBlur(np.pad(alpha[f:-f, f:-f], f), (0, 0), f / 2)
    alpha = alpha[:, :, None]
    roi = bg[y1:y1 + ch, x1:x1 + cw].astype(np.float32)
    bg = bg.copy()
    bg[y1:y1 + ch, x1:x1 + cw] = (roi * (1 - alpha) + crop.astype(np.float32) * alpha).astype(np.uint8)
    return bg, (x1, y1, x1 + cw, y1 + ch)


def main(root):
    rng = random.Random(7)
    per = load_labels(root)
    skip = set(ITEM_LABELS) | {"person"}
    det = OnnxDetector()
    bg_keys = []
    for k, v in per.items():
        if any(n in skip for n, *_ in v):
            continue
        if any(d.name == "person" or d.name in ITEM_LABELS for d in det.detect(fit(read(root, k)), conf=0.2)):
            continue  # an "empty room" must really be empty
        bg_keys.append(k)
    rng.shuffle(bg_keys)
    os.makedirs(OUT, exist_ok=True)
    for f in glob.glob(os.path.join(OUT, "*")):
        os.remove(f)
    manifest = {"scenes": [], "person": [], "furniture": []}
    kinds = {  # contract label -> coco names
        "bag": {"backpack", "handbag", "suitcase"}, "bottle": {"bottle"}, "cup": {"cup"},
        "laptop": {"laptop"}, "phone": {"cell_phone"}, "book": {"book"}, "umbrella": {"umbrella"},
    }
    bi = 0
    for label, names in kinds.items():
        cs = crops(root, per, names, det=det)
        rng.shuffle(cs)
        for j, (n, src, crop) in enumerate(cs[:2]):
            bk = bg_keys[bi % len(bg_keys)]
            bi += 1
            base = fit(read(root, bk))
            cx, cy = rng.randint(180, 460), rng.randint(250, 400)
            scene, box = paste(base, crop, rng.randint(130, 190), cx, cy)
            tag = f"{label}_{j}"
            cv2.imwrite(os.path.join(OUT, f"base_{tag}.jpg"), base, [cv2.IMWRITE_JPEG_QUALITY, 88])
            cv2.imwrite(os.path.join(OUT, f"scene_{tag}.jpg"), scene, [cv2.IMWRITE_JPEG_QUALITY, 88])
            manifest["scenes"].append({"tag": tag, "label": label, "coco": n, "source": src,
                                       "base": f"base_{tag}.jpg", "photo": f"scene_{tag}.jpg", "box": box})
    # a real person pasted in (privacy test)
    people = crops(root, per, {"person"}, min_px=150)
    rng.shuffle(people)
    for j, (n, src, crop) in enumerate(people[:3]):
        base = fit(read(root, bg_keys[(bi + j) % len(bg_keys)]))
        scene, box = paste(base, crop, 300, 320, 300)
        cv2.imwrite(os.path.join(OUT, f"base_person_{j}.jpg"), base, [cv2.IMWRITE_JPEG_QUALITY, 88])
        cv2.imwrite(os.path.join(OUT, f"scene_person_{j}.jpg"), scene, [cv2.IMWRITE_JPEG_QUALITY, 88])
        manifest["person"].append({"tag": f"person_{j}", "base": f"base_person_{j}.jpg",
                                   "photo": f"scene_person_{j}.jpg", "box": box})
    # a chair that was moved in (furniture must not become a lost item)
    chairs = crops(root, per, {"chair", "couch"}, min_px=120, det=det)
    rng.shuffle(chairs)
    for j, (n, src, crop) in enumerate(chairs[:2]):
        base = fit(read(root, bg_keys[(bi + 5 + j) % len(bg_keys)]))
        scene, box = paste(base, crop, 260, 380, 330)
        cv2.imwrite(os.path.join(OUT, f"base_chair_{j}.jpg"), base, [cv2.IMWRITE_JPEG_QUALITY, 88])
        cv2.imwrite(os.path.join(OUT, f"scene_chair_{j}.jpg"), scene, [cv2.IMWRITE_JPEG_QUALITY, 88])
        manifest["furniture"].append({"tag": f"chair_{j}", "base": f"base_chair_{j}.jpg",
                                      "photo": f"scene_chair_{j}.jpg", "box": box})
    # plain empty rooms for the lighting and noise tests
    for j in range(3):
        base = fit(read(root, bg_keys[(bi + 9 + j) % len(bg_keys)]))
        cv2.imwrite(os.path.join(OUT, f"empty_{j}.jpg"), base, [cv2.IMWRITE_JPEG_QUALITY, 88])
    manifest["empty"] = [f"empty_{j}.jpg" for j in range(3)]
    json.dump(manifest, open(os.path.join(OUT, "manifest.json"), "w"), indent=1)
    print(len(manifest["scenes"]), "item scenes,", len(manifest["person"]), "person,", len(manifest["furniture"]), "furniture")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/home/claude/data/coco128")

"""Lost item detection (lane software).

Pipeline, matching SPEC.md:
  room_state says "empty" for >= 10 min  ->  camera may take a photo
  photo vs empty-room baseline           ->  changed regions
  small detector (YOLOv8n via ONNX)      ->  what the changed thing is
  person in photo                        ->  delete the photo, keep nothing
  seen in 2 photos in the same place     ->  object_flag (crop only, photo deleted)

Only numpy, OpenCV and onnxruntime are needed. No network at run time.
"""
from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass, field

import cv2
import numpy as np

EMPTY_MINUTES_REQUIRED = 10  # camera rule in SPEC.md
MAX_ITEM_FRAC = 0.12         # a changed blob larger than this share of the photo is not a lost item
REGION_PERSON_CONF = 0.60    # person score needed on a small changed-region crop (the whole photo is checked at 0.30)

COCO = (
    "person bicycle car motorcycle airplane bus train truck boat traffic_light fire_hydrant "
    "stop_sign parking_meter bench bird cat dog horse sheep cow elephant bear zebra giraffe "
    "backpack umbrella handbag tie suitcase frisbee skis snowboard sports_ball kite baseball_bat "
    "baseball_glove skateboard surfboard tennis_racket bottle wine_glass cup fork knife spoon "
    "bowl banana apple sandwich orange broccoli carrot hot_dog pizza donut cake chair couch "
    "potted_plant bed dining_table toilet tv laptop mouse remote keyboard cell_phone microwave "
    "oven toaster sink refrigerator book clock vase scissors teddy_bear hair_drier toothbrush"
).split()

# detector class -> label in the object_flag contract
ITEM_LABELS = {
    "backpack": "bag", "handbag": "bag", "suitcase": "bag",
    "bottle": "bottle", "cup": "cup", "laptop": "laptop",
    "cell_phone": "phone", "book": "book", "umbrella": "umbrella",
}
# things that are part of the room: a changed region that is one of these is ignored
FURNITURE = {
    "chair", "couch", "bench", "bed", "dining_table", "tv", "potted_plant", "vase", "clock",
    "microwave", "oven", "toaster", "sink", "refrigerator", "toilet",
}

DEFAULT_MODEL = os.path.join(os.path.dirname(__file__), "models", "yolov8n.onnx")


# ---------------------------------------------------------------- detector
@dataclass
class Detection:
    name: str
    conf: float
    box: tuple  # x1, y1, x2, y2 in pixels of the ORIGINAL image


class OnnxDetector:
    """YOLOv8n exported to ONNX. Runs on CPU here, same model family as the board's NPU path."""

    def __init__(self, path: str = DEFAULT_MODEL, size: int = 640):
        import onnxruntime as ort

        self.size = size
        self.sess = ort.InferenceSession(path, providers=["CPUExecutionProvider"])
        self.inp = self.sess.get_inputs()[0].name

    def detect(self, img: np.ndarray, conf: float = 0.25, iou: float = 0.5) -> list[Detection]:
        h, w = img.shape[:2]
        s = self.size
        r = min(s / h, s / w)
        nh, nw = int(round(h * r)), int(round(w * r))
        canvas = np.full((s, s, 3), 114, np.uint8)
        top, left = (s - nh) // 2, (s - nw) // 2
        canvas[top:top + nh, left:left + nw] = cv2.resize(img, (nw, nh))
        x = canvas[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255.0
        out = self.sess.run(None, {self.inp: x})[0][0].T  # (8400, 84)
        scores = out[:, 4:]
        cls = scores.argmax(1)
        cf = scores.max(1)
        keep = cf >= conf
        out, cls, cf = out[keep], cls[keep], cf[keep]
        if len(cf) == 0:
            return []
        boxes = []
        for cx, cy, bw, bh in out[:, :4]:
            boxes.append([cx - bw / 2, cy - bh / 2, bw, bh])
        idx = cv2.dnn.NMSBoxes(boxes, cf.tolist(), conf, iou)
        res = []
        for i in np.array(idx).flatten():
            x0, y0, bw, bh = boxes[i]
            x1 = np.clip((x0 - left) / r, 0, w)
            y1 = np.clip((y0 - top) / r, 0, h)
            x2 = np.clip((x0 + bw - left) / r, 0, w)
            y2 = np.clip((y0 + bh - top) / r, 0, h)
            res.append(Detection(COCO[cls[i]], float(cf[i]), (int(x1), int(y1), int(x2), int(y2))))
        return res


    def detect_wide(self, img: np.ndarray, conf: float = 0.25, iou: float = 0.5, zoom_out: float = 0.6) -> list[Detection]:
        """detect() on the photo and again on a zoomed-out copy. A big, close object (a ball filling half the frame) is
        often missed at full size and found at 0.6x (measured: sports ball not found at 1.0x, 0.92 at 0.65x)."""
        res = self.detect(img, conf, iou)
        h, w = img.shape[:2]
        nh, nw = int(h * zoom_out), int(w * zoom_out)
        top, left = (h - nh) // 2, (w - nw) // 2
        canvas = np.full((h, w, 3), 114, np.uint8)
        canvas[top:top + nh, left:left + nw] = cv2.resize(img, (nw, nh))
        for d in self.detect(canvas, conf, iou):
            x1, y1, x2, y2 = d.box
            box = (int(np.clip((x1 - left) / zoom_out, 0, w)), int(np.clip((y1 - top) / zoom_out, 0, h)),
                   int(np.clip((x2 - left) / zoom_out, 0, w)), int(np.clip((y2 - top) / zoom_out, 0, h)))
            res.append(Detection(d.name, d.conf, box))
        return res


# ---------------------------------------------------------------- image diff
def changed_mask(base: np.ndarray, photo: np.ndarray, thresh: float = 28.0) -> np.ndarray:
    """Binary mask of what changed. Tolerant to brightness change and sensor noise."""
    if photo.shape[:2] != base.shape[:2]:
        photo = cv2.resize(photo, (base.shape[1], base.shape[0]))
    b = cv2.cvtColor(base, cv2.COLOR_BGR2GRAY).astype(np.float32)
    p = cv2.cvtColor(photo, cv2.COLOR_BGR2GRAY).astype(np.float32)
    p = (p - p.mean()) / (p.std() + 1e-6) * b.std() + b.mean()  # exposure match
    b = cv2.GaussianBlur(b, (9, 9), 0)
    p = cv2.GaussianBlur(p, (9, 9), 0)
    m = (np.abs(p - b) > thresh).astype(np.uint8) * 255
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((31, 31), np.uint8))
    return m


def regions(mask: np.ndarray, min_frac: float = 0.004, max_frac: float = 0.5) -> list[tuple]:
    """Bounding boxes of changed blobs. A blob that covers half the image is a lighting change, not an item."""
    h, w = mask.shape
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = []
    for c in cnts:
        x, y, bw, bh = cv2.boundingRect(c)
        frac = bw * bh / float(w * h)
        if min_frac <= frac <= max_frac:
            out.append((x, y, x + bw, y + bh))
    return out


def iou(a: tuple, b: tuple) -> float:
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def frac_inside(box: tuple, mask: np.ndarray) -> float:
    """Share of a detection box that lies on changed pixels."""
    x1, y1, x2, y2 = box
    patch = mask[max(0, y1):y2, max(0, x1):x2]
    return float((patch > 0).mean()) if patch.size else 0.0


# ---------------------------------------------------------------- room geometry
@dataclass
class CameraModel:
    """Rough floor mapping for a fixed camera. Tune with one photo of the real room.

    x_m: metres right of the board (negative = left). y_m: metres in front of the board.
    """
    width_near_m: float = 2.5    # floor width visible at the bottom of the image
    width_far_m: float = 6.0     # floor width visible at the top of the image
    y_near_m: float = 1.0
    y_far_m: float = 6.0

    def to_room(self, box: tuple, w: int, h: int) -> tuple[float, float]:
        u = (box[0] + box[2]) / 2 / w
        v = box[3] / h  # bottom edge of the object sits on the floor or desk
        t = 1.0 - v  # 0 = near, 1 = far
        width = self.width_near_m + t * (self.width_far_m - self.width_near_m)
        return round((u - 0.5) * width, 2), round(self.y_near_m + t * (self.y_far_m - self.y_near_m), 2)


def align_to(base: np.ndarray, photo: np.ndarray, max_features: int = 4000) -> np.ndarray:
    """Warp `photo` onto `base` (ORB features + homography). Handles a camera that moved a little
    (hand held test photos, a shaky mount). Returns the photo unchanged if too few features match."""
    g1, g2 = (cv2.cvtColor(x, cv2.COLOR_BGR2GRAY) for x in (base, photo))
    orb = cv2.ORB_create(max_features)
    k1, d1 = orb.detectAndCompute(g1, None)
    k2, d2 = orb.detectAndCompute(g2, None)
    if d1 is None or d2 is None:
        return photo
    m = sorted(cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True).match(d2, d1), key=lambda x: x.distance)[:800]
    if len(m) < 30:
        return photo
    src = np.float32([k2[x.queryIdx].pt for x in m])
    dst = np.float32([k1[x.trainIdx].pt for x in m])
    H, inl = cv2.findHomography(src, dst, cv2.RANSAC, 2.0)
    if H is None or inl.sum() < 30:
        return photo
    return cv2.warpPerspective(photo, H, (base.shape[1], base.shape[0]), borderMode=cv2.BORDER_REPLICATE)


# ---------------------------------------------------------------- scanner
@dataclass
class Candidate:
    label: str
    box: tuple
    first_ts: str
    seen: int = 1
    reported: bool = False
    object_id: str = field(default_factory=lambda: "obj-" + uuid.uuid4().hex[:6])


class ItemScanner:
    """One scanner per room. Call scan() every time the camera is allowed to fire."""

    def __init__(self, room_id: str, baseline: np.ndarray, detector, out_dir: str,
                 camera: CameraModel | None = None, confirm_after: int = 2,
                 align: bool = False, min_frac: float = 0.004, small_unknown: bool = False,
                 ignore_zones: list | None = None):
        self.room_id = room_id
        self.baseline = baseline
        self.det = detector
        self.out_dir = out_dir
        self.camera = camera or CameraModel()
        self.confirm_after = confirm_after
        self.align = align                  # warp each photo onto the baseline first
        self.min_frac = min_frac            # smallest changed blob that is looked at (share of the photo)
        self.small_unknown = small_unknown  # also report small blobs the detector can not name
        self.ignore_zones = ignore_zones or []  # (x1, y1, x2, y2) as 0..1 shares of the photo: no items there (ceiling, window)
        self.cands: list[Candidate] = []
        os.makedirs(os.path.join(out_dir, "crops"), exist_ok=True)

    # privacy rule: any person -> whole photo is discarded, nothing is stored
    def person_in(self, dets: list[Detection], conf: float = 0.30) -> bool:
        return any(d.name == "person" and d.conf >= conf for d in dets)

    def scan(self, photo, ts: str, empty_minutes: int, photo_path: str | None = None) -> dict:
        """photo: BGR array. photo_path: if given, the file is deleted after processing."""
        if empty_minutes < EMPTY_MINUTES_REQUIRED:
            # the camera must not have fired; delete what exists and do nothing else
            self._delete(photo_path)
            return {"status": "camera_locked", "flags": []}
        dets = self.det.detect(photo)
        if self.person_in(dets):
            self._delete(photo_path)
            return {"status": "discarded_person", "flags": []}
        if self.align:
            photo = align_to(self.baseline, photo)
        h, w = photo.shape[:2]
        mask = changed_mask(self.baseline, photo)
        found: list[tuple[str, tuple]] = []
        for r in regions(mask, min_frac=self.min_frac):  # every changed blob is classified on its own, small crop
            if self.align and (r[0] <= 8 or r[1] <= 8 or r[2] >= w - 8 or r[3] >= h - 8):
                continue  # blobs on the image border are warp edges, not items
            cx, cy = (r[0] + r[2]) / 2 / w, (r[1] + r[3]) / 2 / h
            if any(z[0] <= cx <= z[2] and z[1] <= cy <= z[3] for z in self.ignore_zones):
                continue
            verdict = self._classify_region(photo, r, w, h)
            if verdict == "__person__":
                self._delete(photo_path)
                return {"status": "discarded_person", "flags": []}
            if verdict:
                found.append((verdict, r))
        flags = self._track(found, photo, ts, w, h)
        self._delete(photo_path)
        return {"status": "confirmed" if flags else "candidates", "flags": flags,
                "pending": [c.object_id for c in self.cands if not c.reported]}

    def _classify_region(self, photo, r, w, h):
        """Label of one changed blob: a contract label, "unknown", None (furniture, ignore) or "__person__".

        The blob is looked at twice, tight and with context, and the most confident verdict wins.
        A small model confuses look-alikes on small crops, so a few known look-alikes are mapped.
        """
        area = (r[2] - r[0]) * (r[3] - r[1]) / float(w * h)
        if area > MAX_ITEM_FRAC:
            return None  # too big for a lost item: moved furniture or a lighting change
        best = None  # (conf, verdict)
        for padf in (0.15, 0.5):
            pad = int(padf * max(r[2] - r[0], r[3] - r[1]))
            x1, y1, x2, y2 = max(0, r[0] - pad), max(0, r[1] - pad), min(w, r[2] + pad), min(h, r[3] + pad)
            for d in self.det.detect(photo[y1:y2, x1:x2], conf=0.15):
                if d.name == "person" and d.conf >= REGION_PERSON_CONF:
                    return "__person__"
                v = self._verdict(d, r, area)
                if v is not False and (best is None or d.conf > best[0]):
                    best = (d.conf, v)
        if best is not None:
            return best[1]
        return "unknown" if (area >= 0.01 or self.small_unknown) else None

    @staticmethod
    def _verdict(d: Detection, r: tuple, area: float):
        """str = label, None = furniture to ignore, False = no opinion."""
        if d.name in ITEM_LABELS:
            return ITEM_LABELS[d.name]
        bw, bh = r[2] - r[0], r[3] - r[1]
        if d.name == "tv" and area < 0.15:
            return "laptop"  # a new small screen is a laptop, not a TV
        if d.name == "remote":
            return "phone"
        if d.name in ("bowl", "wine_glass"):
            return "cup"
        if d.name == "vase":
            return "bottle" if bh >= 1.6 * bw else "cup"
        if d.name in FURNITURE and d.conf >= 0.30 and area >= 0.04:
            return None  # a big new blob that looks like furniture is moved furniture
        return False

    def _track(self, found, photo, ts, w, h) -> list[dict]:
        flags = []
        used = set()
        for label, box in found:
            match = None
            for i, c in enumerate(self.cands):
                if i not in used and iou(c.box, box) >= 0.5:
                    match = i
                    break
            if match is None:
                self.cands.append(Candidate(label, box, ts))
                used.add(len(self.cands) - 1)
                continue
            used.add(match)
            c = self.cands[match]
            c.seen += 1
            c.box = box
            if label != "unknown":
                c.label = label
            if c.seen >= self.confirm_after and not c.reported:
                c.reported = True
                flags.append(self._flag(c, photo, w, h))
        return flags

    def _flag(self, c: Candidate, photo, w, h) -> dict:
        pad = 12
        x1, y1, x2, y2 = c.box
        crop = photo[max(0, y1 - pad):y2 + pad, max(0, x1 - pad):x2 + pad]
        rel = f"crops/{c.object_id}.jpg"
        cv2.imwrite(os.path.join(self.out_dir, rel), crop)
        x_m, y_m = self.camera.to_room(c.box, w, h)
        flag = {
            "object_id": c.object_id, "room_id": self.room_id, "label": c.label,
            "x_m": x_m, "y_m": y_m, "first_seen": c.first_ts,
            "crop_path": rel, "photo_deleted": True,
        }
        with open(os.path.join(self.out_dir, "object_flag.jsonl"), "a") as f:
            f.write(json.dumps(flag) + "\n")
        return flag

    @staticmethod
    def _delete(path):
        if path and os.path.exists(path):
            os.remove(path)


def camera_allowed(room_state: dict) -> bool:
    """The privacy gate: the camera opens only for a room that is empty long enough."""
    return room_state.get("state") == "empty" and room_state.get("empty_minutes", 0) >= EMPTY_MINUTES_REQUIRED

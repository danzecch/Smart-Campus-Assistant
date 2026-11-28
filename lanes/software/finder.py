"""Kiosk lost and found (lane software).

Two jobs, same idea as findmylost: describe what you lost in your own words, get a ranked list.
  intake()  a person photographs a found item at the kiosk  -> crop + colour + label stored, photo deleted
  search()  a person describes a lost item (EN, DE, IT)     -> list of similar found items, best first

Privacy: the kiosk camera only fires when a person presses the button. The full photo is never stored,
only a crop of the item. A photo with a person in it is rejected and deleted.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import uuid

import cv2
import numpy as np

import lostitems as L

COLORS = ["black", "white", "grey", "red", "orange", "yellow", "green", "blue", "purple", "pink", "brown"]

# word -> colour, label (English, German, Italian; lower case, umlauts folded)
COLOR_WORDS = {
    "black": "black", "schwarz": "black", "nero": "black", "nera": "black",
    "white": "white", "weiss": "white", "weiß": "white", "bianco": "white", "bianca": "white",
    "grey": "grey", "gray": "grey", "grau": "grey", "grigio": "grey", "grigia": "grey", "silver": "grey",
    "red": "red", "rot": "red", "rote": "red", "roter": "red", "rotes": "red", "rosso": "red", "rossa": "red",
    "orange": "orange", "arancione": "orange",
    "yellow": "yellow", "gelb": "yellow", "gelbe": "yellow", "giallo": "yellow", "gialla": "yellow",
    "green": "green", "grün": "green", "gruen": "green", "grüne": "green", "grüner": "green", "grünes": "green",
    "verde": "green",
    "blue": "blue", "blau": "blue", "blaue": "blue", "blauer": "blue", "blaues": "blue", "blu": "blue",
    "azzurro": "blue",
    "purple": "purple", "violet": "purple", "lila": "purple", "viola": "purple",
    "pink": "pink", "rosa": "pink",
    "brown": "brown", "braun": "brown", "braune": "brown", "marrone": "brown",
}
LABEL_WORDS = {
    "bag": ["bag", "backpack", "rucksack", "handbag", "purse", "tote", "suitcase", "luggage", "tasche",
            "rucksack", "zaino", "borsa", "valigia", "sacca"],
    "bottle": ["bottle", "flask", "thermos", "flasche", "trinkflasche", "bottiglia", "borraccia"],
    "laptop": ["laptop", "notebook", "macbook", "computer", "pc", "portatile"],
    "cup": ["cup", "mug", "glass", "tasse", "becher", "glas", "tazza", "bicchiere"],
    "phone": ["phone", "iphone", "smartphone", "mobile", "handy", "telefono", "cellulare"],
    "book": ["book", "textbook", "notebook", "buch", "skript", "libro", "quaderno"],
    "umbrella": ["umbrella", "regenschirm", "schirm", "ombrello"],
    "pen": ["pen", "pencil", "marker", "stift", "kugelschreiber", "penna"],
    "keys": ["key", "keys", "schluessel", "schlüssel", "chiave", "chiavi"],
    "wallet": ["wallet", "purse", "geldbeutel", "portemonnaie", "portafoglio"],
    "glasses": ["glasses", "spectacles", "brille", "occhiali"],
    "jacket": ["jacket", "coat", "hoodie", "jumper", "sweater", "jacke", "mantel", "giacca", "cappotto"],
}
# labels that are close enough to deserve a weaker hit
NEIGHBOURS = {("bag", "jacket"), ("cup", "bottle"), ("phone", "laptop"), ("book", "laptop")}
TWINS = {("cup", "bottle")}
NEAR_COLORS = {("grey", "black"), ("grey", "white"), ("pink", "red"), ("orange", "yellow"),
               ("brown", "orange"), ("purple", "blue"), ("brown", "black")}
STOP = set("i a an the my me lost have has with and or of in on at ein eine einen mein meine meinen ich "
           "habe verloren hab ho perso un una uno il la lo mio mia con e di something".split())

# the SPEC contract has no colour: the kiosk adds `color`, `note`, `via`, `status` (additive fields)


# ---------------------------------------------------------------- colour
def _name_pixels(hsv: np.ndarray) -> np.ndarray:
    """Colour index (into COLORS) for each HSV pixel."""
    h = hsv[..., 0].astype(np.int32) * 2  # 0..360
    s = hsv[..., 1].astype(np.float32) / 255
    v = hsv[..., 2].astype(np.float32) / 255
    out = np.full(h.shape, COLORS.index("grey"), np.int32)
    chroma = (s >= 0.28) & (v >= 0.18)
    out[(v < 0.18)] = COLORS.index("black")
    out[(~chroma) & (v >= 0.18) & (v >= 0.80)] = COLORS.index("white")
    bands = [("red", 0, 15), ("orange", 15, 40), ("yellow", 40, 70), ("green", 70, 170),
             ("blue", 170, 255), ("purple", 255, 295), ("pink", 295, 345), ("red", 345, 361)]
    for name, lo, hi in bands:
        m = chroma & (h >= lo) & (h < hi)
        out[m] = COLORS.index(name)
    # dark orange / yellow is brown
    br = chroma & (h >= 10) & (h < 50) & (v < 0.72)
    out[br] = COLORS.index("brown")
    return out


def dominant_color(crop: np.ndarray) -> str:
    """Main colour of an item crop. Only the middle 60% is used, the border is mostly desk."""
    h, w = crop.shape[:2]
    inner = crop[int(h * 0.2):int(h * 0.8), int(w * 0.2):int(w * 0.8)]
    if inner.size == 0:
        inner = crop
    hsv = cv2.cvtColor(inner, cv2.COLOR_BGR2HSV)
    idx = _name_pixels(hsv).ravel()
    counts = np.bincount(idx, minlength=len(COLORS))
    return COLORS[int(counts.argmax())]


# ---------------------------------------------------------------- query
class Query:
    def __init__(self, labels, colors, words):
        self.labels, self.colors, self.words = labels, colors, words


def parse_query(text: str) -> Query:
    toks = re.findall(r"[a-zA-ZäöüßÄÖÜàèéìòù]+", (text or "").lower())
    labels, colors, words = [], [], []
    for t in toks:
        if t in COLOR_WORDS:
            c = COLOR_WORDS[t]
            if c not in colors:
                colors.append(c)
            continue
        hit = [lab for lab, ws in LABEL_WORDS.items() if t in ws]
        if hit:
            for lab in hit:
                if lab not in labels:
                    labels.append(lab)
            continue
        if t not in STOP and len(t) > 2:
            words.append(t)
    return Query(labels, colors, words)


# ---------------------------------------------------------------- search
def search(items: list[dict], text: str, room: str | None = None, lost_on: str | None = None,
           min_score: float = 0.2) -> list[dict]:
    """Rank found items by how well they fit the description. Returns [{item, score, why}], best first.

    lost_on: "YYYY-MM-DD". An item found before that day can not be the lost one.
    """
    q = parse_query(text)
    if not (q.labels or q.colors or q.words):
        return []
    out = []
    for it in items:
        if it.get("status", "found") != "found":
            continue
        if room and it.get("room_id") != room:
            continue
        if lost_on and (it.get("first_seen") or "")[:10] < lost_on:
            continue
        score, why = 0.0, []
        lab, col = it.get("label", "unknown"), it.get("color")
        if q.labels:
            if lab in q.labels:
                score += 0.55
                why.append(f"it is a {lab}")
            elif any((lab, x) in TWINS or (x, lab) in TWINS for x in q.labels):
                score += 0.4  # a travel mug is a cup and a bottle: searching one must show the other near the top
                why.append(f"{lab} and what you described are almost the same thing")
            elif any((lab, x) in NEIGHBOURS or (x, lab) in NEIGHBOURS for x in q.labels):
                score += 0.2
                why.append(f"{lab} is close to what you described")
            elif lab == "unknown":
                score += 0.25
                why.append("the camera could not name it")
        if q.colors and col:
            if col in q.colors:
                score += 0.35
                why.append(f"it is {col}")
            elif any((col, x) in NEAR_COLORS or (x, col) in NEAR_COLORS for x in q.colors):
                score += 0.12
                why.append(f"{col} is close to your colour")
        elif q.colors and not col:
            pass
        note = ((it.get("note") or "") + " " + (it.get("brand") or "")).lower()
        brand = (it.get("brand") or "").lower()
        if brand and any(w == brand or w in brand.split() for w in q.words):
            score += 0.5
            why.append(f"brand {it['brand']}")
        hit = [w for w in q.words if w in note and w not in brand.split()]
        if hit:
            score += min(0.3, 0.15 * len(hit))
            why.append("note mentions " + ", ".join(hit))
        # a colour-only query has no label to anchor on, so the colour alone must be enough
        if not q.labels and not q.words and q.colors and col in q.colors:
            score = max(score, 0.5)
        if score >= min_score and why:
            out.append({"item": it, "score": round(min(score, 1.0), 2), "why": why})
    out.sort(key=lambda r: (-r["score"], r["item"].get("first_seen", "")))
    return out


# ---------------------------------------------------------------- catalog
class Catalog:
    """Found items on disk: items.jsonl (one line per change, last line per id wins) + crops/."""

    def __init__(self, root: str):
        self.root = root
        os.makedirs(os.path.join(root, "crops"), exist_ok=True)
        self.path = os.path.join(root, "items.jsonl")

    def _rows(self) -> dict:
        rows = {}
        if os.path.exists(self.path):
            for line in open(self.path):
                if line.strip():
                    r = json.loads(line)
                    rows[r["object_id"]] = r
        return rows

    def items(self) -> list[dict]:
        return list(self._rows().values())

    def _write(self, rec: dict):
        with open(self.path, "a") as f:
            f.write(json.dumps(rec) + "\n")

    def add(self, rec: dict) -> dict:
        rec = dict(rec)
        rec.setdefault("status", "found")
        self._write(rec)
        return rec

    def relabel(self, object_id: str, label: str) -> dict:
        rows = self._rows()
        if object_id not in rows:
            raise KeyError(object_id)
        rec = dict(rows[object_id], label=label, label_by="person")
        self._write(rec)
        return rec

    def claim(self, object_id: str, name: str) -> str:
        rows = self._rows()
        rec = rows.get(object_id)
        if rec is None:
            raise KeyError(object_id)
        if rec.get("status") == "claimed":
            raise ValueError("already claimed")
        code = "".join(secrets.choice("0123456789") for _ in range(6))
        rec = dict(rec, status="claimed", claimed_by=name, pickup_code=code)
        self._write(rec)
        return code


# ---------------------------------------------------------------- intake
BLANK_STD = 5.0            # a photo this flat has nothing in it


_CASCADES = {}


def _cascade(name):
    if not hasattr(cv2, "CascadeClassifier"):
        raise RuntimeError("OpenCV 5.1 has no face detector. Run: python3 -m pip install 'opencv-python-headless==4.10.0.84'")
    if name not in _CASCADES:
        _CASCADES[name] = cv2.CascadeClassifier(os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", name))
    return _CASCADES[name]


def face_boxes(img: np.ndarray) -> list[tuple]:
    """Faces (frontal and side view) as (x, y, w, h). Haar cascades, no network, no new dependency."""
    g = cv2.equalizeHist(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
    w = g.shape[1]
    out = [tuple(int(v) for v in b) for b in _cascade("haarcascade_frontalface_alt2.xml").detectMultiScale(g, 1.1, 3, minSize=(30, 30))]
    prof = _cascade("haarcascade_profileface.xml")
    out += [tuple(int(v) for v in b) for b in prof.detectMultiScale(g, 1.1, 4, minSize=(30, 30))]
    out += [(w - x - bw, y, bw, bh) for (x, y, bw, bh) in prof.detectMultiScale(cv2.flip(g, 1), 1.1, 4, minSize=(30, 30))]
    return out


def blur_faces(img: np.ndarray) -> np.ndarray:
    """Kiosk privacy: the person holding the item is always in view, so faces are pixelated before anything else happens."""
    out = img.copy()
    for x, y, w, h in face_boxes(img):
        m = int(0.25 * max(w, h))  # a bit more than the face box: hair line and chin
        x1, y1, x2, y2 = max(0, x - m), max(0, y - m), min(img.shape[1], x + w + m), min(img.shape[0], y + h + m)
        roi = out[y1:y2, x1:x2]
        small = cv2.resize(roi, (6, 6), interpolation=cv2.INTER_AREA)  # 6 x 6 blocks: nothing recognisable is left
        out[y1:y2, x1:x2] = cv2.resize(small, (x2 - x1, y2 - y1), interpolation=cv2.INTER_NEAREST)
    return out


SUGGEST_MIN_CONF = 0.60  # the small detector is wrong too often below this (a cup was called a phone at 0.45)


def _find_item(photo: np.ndarray, detector):
    """-> (status, label|None, box|None, conf). status: ok | no_item. Faces must already be blurred."""
    h, w = photo.shape[:2]
    dets = detector.detect(photo, conf=0.15)
    best = None  # (score, label, box)
    for d in dets:
        if d.name in L.ITEM_LABELS:
            lab = L.ITEM_LABELS[d.name]
        else:
            v = L.ItemScanner._verdict(d, d.box, (d.box[2] - d.box[0]) * (d.box[3] - d.box[1]) / float(w * h))
            lab = v if isinstance(v, str) else None
        if not lab:
            continue
        area = (d.box[2] - d.box[0]) * (d.box[3] - d.box[1]) / float(w * h)
        score = d.conf * (0.5 + min(area, 0.5))
        if best is None or score > best[0]:
            best = (score, lab, d.box, d.conf)
    if best is not None:
        return "ok", best[1], best[2], best[3]
    if float(photo.std()) < BLANK_STD:
        return "no_item", None, None, 0.0
    return "ok", None, (int(w * 0.2), int(h * 0.2), int(w * 0.8), int(h * 0.8)), 0.0  # item is in the middle


def _crop(photo, box):
    h, w = photo.shape[:2]
    pad = int(0.08 * max(box[2] - box[0], box[3] - box[1]))
    return photo[max(0, int(box[1]) - pad):min(h, int(box[3]) + pad), max(0, int(box[0]) - pad):min(w, int(box[2]) + pad)]


def suggest(photo: np.ndarray, detector, api_key: str | None = None, base_url: str = "https://api.anthropic.com",
            namer=None, examples=None) -> dict:
    """Name the item in a fresh kiosk photo without saving anything.
    Order: vision model (if key) -> taught examples -> local ImageNet classifier -> detector (only if >= 60% sure).
    -> {status: ok|no_item, label: str|None, by: claude|taught|imagenet|detector|None, claude: bool,
        faces: int, preview: JPEG data URL of the photo with faces hidden}"""
    import base64
    n_faces = len(face_boxes(photo))
    photo = blur_faces(photo)
    ok_p, pbuf = cv2.imencode(".jpg", photo, [cv2.IMWRITE_JPEG_QUALITY, 85])
    extra = {"claude": bool(api_key), "faces": n_faces,
             "preview": "data:image/jpeg;base64," + base64.b64encode(pbuf.tobytes()).decode() if ok_p else None}
    status, label, box, conf = _find_item(photo, detector)
    if status != "ok":
        return {"status": status, "label": None, "by": None, **extra}
    if api_key:  # the vision model is far better on odd items (folded umbrella), the others are the fallback
        import namer as vision
        ok, buf = cv2.imencode(".jpg", _crop(photo, box))
        lab = vision.name_crop(buf.tobytes(), api_key, base_url=base_url) if ok else None
        if lab:
            return {"status": "ok", "label": lab, "by": "claude", **extra}
    if namer is not None and examples is not None and examples.count():
        lab, _ = examples.predict(namer.embed(photo))
        if lab:  # seen before (or very like something a person already named): the kiosk learned it
            return {"status": "ok", "label": lab, "by": "taught", **extra}
    if namer is not None:
        lab, _ = namer.name(photo)
        if lab:
            return {"status": "ok", "label": lab, "by": "imagenet", **extra}
    if label and conf >= SUGGEST_MIN_CONF:
        return {"status": "ok", "label": label, "by": "detector", **extra}
    return {"status": "ok", "label": None, "by": None, **extra}


def intake(photo: np.ndarray, detector, catalog: Catalog, room_id: str, ts: str,
           category: str | None = None, note: str = "", photo_path: str | None = None) -> dict:
    """Process one kiosk photo. Returns {status: stored|no_item, item?}. Faces are blurred, the photo is deleted."""
    try:
        photo = blur_faces(photo)  # the stored crop never contains a readable face
        status, label, box, _ = _find_item(photo, detector)
        if status != "ok":
            return {"status": status}
        crop = _crop(photo, box)
        oid = "fnd-" + uuid.uuid4().hex[:6]
        rel = f"crops/{oid}.jpg"
        cv2.imwrite(os.path.join(catalog.root, rel), crop)
        rec = catalog.add({
            "object_id": oid, "room_id": room_id, "label": category or label or "unknown",
            "x_m": 0.0, "y_m": 0.0, "first_seen": ts, "crop_path": rel, "photo_deleted": True,
            "color": dominant_color(crop), "note": note.strip(), "via": "kiosk",
        })
        return {"status": "stored", "item": rec}
    finally:
        if photo_path and os.path.exists(photo_path):
            os.remove(photo_path)  # the full photo never stays on disk

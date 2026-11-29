"""Tests for the kiosk: describe a lost item -> ranked list, and photograph a found item."""
import json
import os
import sys

import cv2
import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import finder as F  # noqa: E402
import lostitems as L  # noqa: E402

DATA = os.path.join(os.path.dirname(HERE), "testdata")
M = json.load(open(os.path.join(DATA, "manifest.json")))


def solid(bgr, size=80):
    return np.full((size, size, 3), bgr, np.uint8)


# ---------------------------------------------------------------- colour
@pytest.mark.parametrize("bgr,name", [
    ((0, 0, 220), "red"), ((200, 60, 20), "blue"), ((40, 170, 40), "green"),
    ((10, 10, 10), "black"), ((240, 240, 240), "white"), ((128, 128, 128), "grey"),
    ((0, 220, 240), "yellow"), ((20, 90, 160), "brown"), ((0, 140, 255), "orange"),
])
def test_dominant_colour(bgr, name):
    assert F.dominant_color(solid(bgr)) == name


def test_colour_ignores_border():
    img = solid((240, 240, 240), 100)       # white desk around ...
    img[25:75, 25:75] = (0, 0, 220)          # ... a red item in the middle
    assert F.dominant_color(img) == "red"


# ---------------------------------------------------------------- query parsing
def test_parse_english():
    q = F.parse_query("I lost a black bag with a laptop")
    assert "bag" in q.labels and "laptop" in q.labels and "black" in q.colors


@pytest.mark.parametrize("text,label,color", [
    ("ho perso uno zaino blu", "bag", "blue"),
    ("ich habe meine rote Flasche verloren", "bottle", "red"),
    ("grüner Regenschirm", "umbrella", "green"),
    ("white iphone", "phone", "white"),
    ("my notebook", "laptop", None),
])
def test_parse_other_languages(text, label, color):
    q = F.parse_query(text)
    assert label in q.labels
    assert (color in q.colors) if color else not q.colors


def test_parse_empty():
    q = F.parse_query("   ")
    assert not q.labels and not q.colors and not q.words


# ---------------------------------------------------------------- search ranking
def item(oid, label, color, room="K1.03", ts="2026-11-28T08:40:00Z", note=""):
    return {"object_id": oid, "room_id": room, "label": label, "color": color,
            "first_seen": ts, "note": note, "crop_path": f"crops/{oid}.jpg", "status": "found"}


ITEMS = [
    item("a", "bottle", "blue"),
    item("b", "bag", "black", room="K1.07", ts="2026-11-28T11:45:00Z"),
    item("c", "bag", "red", room="K2.11"),
    item("d", "unknown", "black", room="K1.07"),
    item("e", "book", "green", note="physics notes, name Anna"),
    item("f", "umbrella", "black", ts="2026-11-20T10:00:00Z"),
]


def ids(res):
    return [r["item"]["object_id"] for r in res]


def test_exact_match_ranks_first():
    assert ids(F.search(ITEMS, "black bag"))[0] == "b"


def test_same_category_other_colour_still_listed_below():
    r = ids(F.search(ITEMS, "black bag"))
    assert "c" in r and r.index("b") < r.index("c")


def test_unknown_item_with_matching_colour_is_a_weak_hit():
    r = ids(F.search(ITEMS, "black bag"))
    assert "d" in r and r.index("c") < r.index("d") or r.index("d") > r.index("b")


def test_unrelated_items_not_listed():
    assert "a" not in ids(F.search(ITEMS, "black bag"))
    assert "e" not in ids(F.search(ITEMS, "black bag"))


def test_description_words_match_note():
    assert ids(F.search(ITEMS, "notebook with physics"))[0] == "e"


def test_colour_only_query():
    assert set(ids(F.search(ITEMS, "something blue"))) == {"a"}


def test_room_filter():
    r = ids(F.search(ITEMS, "bag", room="K2.11"))
    assert r == ["c"]


def test_not_older_than_lost_date():
    r = ids(F.search(ITEMS, "black umbrella", lost_on="2026-11-27"))
    assert "f" not in r  # found a week before it could have been lost


def test_claimed_items_hidden():
    items = [dict(ITEMS[1], status="claimed")] + ITEMS[2:3]
    assert "b" not in ids(F.search(items, "black bag"))


def test_reasons_are_human_readable():
    res = F.search(ITEMS, "black bag")[0]
    assert "bag" in " ".join(res["why"]) and "black" in " ".join(res["why"])
    assert 0 < res["score"] <= 1


def test_empty_query_lists_nothing():
    assert F.search(ITEMS, "") == []


# ---------------------------------------------------------------- intake (kiosk camera)
@pytest.fixture(scope="module")
def det():
    return L.OnnxDetector()


def kiosk_photo(s, h_item=300):
    """What the kiosk camera sees: the item held close, about 60% of the frame height, on a plain desk."""
    img = cv2.imread(os.path.join(DATA, s["photo"]))  # the scene: empty room + the pasted item at box
    x1, y1, x2, y2 = s["box"]
    hh, ww = img.shape[:2]
    c = img[max(0, y1 - 10):min(hh, y2 + 10), max(0, x1 - 10):min(ww, x2 + 10)]
    r = min(h_item / c.shape[0], 560 / c.shape[1])
    c = cv2.resize(c, None, fx=r, fy=r)
    canvas = np.full((480, 640, 3), (200, 205, 210), np.uint8)
    y, x = (480 - c.shape[0]) // 2, (640 - c.shape[1]) // 2
    canvas[y:y + c.shape[0], x:x + c.shape[1]] = c
    return canvas


def test_intake_stores_crop_only_and_deletes_photo(det, tmp_path):
    s = next(s for s in M["scenes"] if s["tag"] == "bottle_0")
    photo = tmp_path / "shot.jpg"
    cv2.imwrite(str(photo), kiosk_photo(s))
    cat = F.Catalog(str(tmp_path / "cat"))
    r = F.intake(cv2.imread(str(photo)), det, cat, room_id="K1.03", ts="2026-11-28T09:00:00Z",
                 category="bottle", photo_path=str(photo))
    assert r["status"] == "stored"
    assert not photo.exists()                                  # photo deleted
    rec = r["item"]
    assert rec["photo_deleted"] is True and rec["via"] == "kiosk" and rec["status"] == "found"
    crop = os.path.join(str(tmp_path / "cat"), rec["crop_path"])
    assert os.path.exists(crop)
    assert rec["color"] in F.COLORS
    assert len(cat.items()) == 1
    # only the item is kept: the stored crop is smaller than the photo
    assert cv2.imread(crop).size < 0.6 * (480 * 640 * 3)


def test_intake_user_category_overrides_detector(det, tmp_path):
    s = next(s for s in M["scenes"] if s["tag"] == "bag_1")
    cat = F.Catalog(str(tmp_path / "cat"))
    r = F.intake(kiosk_photo(s), det, cat, "K1.03", "2026-11-28T09:00:00Z", category="bag", note="has a keychain")
    assert r["status"] == "stored"
    assert r["item"]["label"] == "bag" and r["item"]["note"] == "has a keychain"


def test_intake_without_category_still_stores_unknown(det, tmp_path):
    s = next(s for s in M["scenes"] if s["tag"] == "cup_0")
    cat = F.Catalog(str(tmp_path / "cat"))
    r = F.intake(kiosk_photo(s), det, cat, "K1.03", "2026-11-28T09:00:00Z")
    assert r["status"] == "stored" and r["item"]["label"] in list(L.ITEM_LABELS.values()) + ["unknown"]


def flat_share(img, box):
    """Share of neighbouring pixels that are (almost) equal inside a box: ~0.25 for a real face, ~0.9 when pixelated."""
    x, y, w, h = box
    x, y, w, h = x + w // 4, y + h // 4, w // 2, h // 2  # the middle of the face box: eyes, nose, mouth
    r = cv2.cvtColor(img[y:y + h, x:x + w], cv2.COLOR_BGR2GRAY).astype(int)
    return float((np.abs(np.diff(r, axis=1)) < 3).mean())


def test_face_is_found_and_blurred():
    img = cv2.imread(os.path.join(DATA, "face_nasa.jpg"))
    faces = F.face_boxes(img)
    assert faces, "face detector must see the astronaut"
    out = F.blur_faces(img)
    x, y, w, h = faces[0]
    a, b = img[y:y + h, x:x + w].astype(float), out[y:y + h, x:x + w].astype(float)
    assert np.abs(a - b).mean() > 5                      # face region changed
    assert flat_share(img, faces[0]) < 0.5 < 0.8 < flat_share(out, faces[0])  # real face has detail, the result is flat blocks
    assert (out[: max(0, y - 80)] == img[: max(0, y - 80)]).all()  # rest of the photo untouched


def test_intake_with_a_person_in_view_stores_item_crop_with_blurred_face(det, tmp_path):
    img = cv2.imread(os.path.join(DATA, "face_nasa.jpg"))
    p = tmp_path / "s.jpg"
    cv2.imwrite(str(p), img)
    cat = F.Catalog(str(tmp_path / "cat"))
    r = F.intake(img, det, cat, "K1.03", "2026-11-28T09:00:00Z", category="glasses", photo_path=str(p))
    assert r["status"] == "stored" and not p.exists()
    crop = cv2.imread(os.path.join(str(tmp_path / "cat"), r["item"]["crop_path"]))
    assert all(flat_share(crop, b) > 0.8 for b in F.face_boxes(crop))  # nothing readable left (a detector may still fire on the blocks)


def test_intake_blank_photo_is_rejected(det, tmp_path):
    cat = F.Catalog(str(tmp_path / "cat"))
    r = F.intake(solid((200, 200, 200), 400), det, cat, "K1.03", "2026-11-28T09:00:00Z")
    assert r["status"] == "no_item"
    assert cat.items() == []


def test_intake_detector_naming_is_measured(det, tmp_path):
    """The detector only suggests a category. Measured here so STATUS.md can quote the number."""
    hits = n = 0
    for s in M["scenes"]:
        if s["label"] not in L.ITEM_LABELS.values():
            continue
        n += 1
        cat = F.Catalog(str(tmp_path / ("c_" + s["tag"])))
        r = F.intake(kiosk_photo(s), det, cat, "K1.03", "2026-11-28T09:00:00Z")
        assert r["status"] == "stored", s["tag"]
        hits += r["item"]["label"] == s["label"]
    print(f"NAMING HITS (no category chosen): {hits} of {n}")
    assert 0 <= hits <= n


# ---------------------------------------------------------------- catalog
def test_catalog_roundtrip_and_claim(tmp_path):
    cat = F.Catalog(str(tmp_path))
    rec = cat.add(item("x", "bag", "black"))
    assert [i["object_id"] for i in cat.items()] == ["x"]
    code = cat.claim("x", name="Anna")
    assert len(code) == 6 and code.isdigit()
    assert cat.items()[0]["status"] == "claimed"
    # survives reload, and a claimed item can not be claimed twice
    cat2 = F.Catalog(str(tmp_path))
    assert cat2.items()[0]["status"] == "claimed"
    with pytest.raises(ValueError):
        cat2.claim("x", name="Bob")
    assert rec["object_id"] == "x"


def test_cup_search_shows_bottle_near_the_top():
    r = F.search(ITEMS, "blue cup")
    assert r and r[0]["item"]["object_id"] == "a" and r[0]["score"] >= 0.7  # blue bottle: twin label + colour

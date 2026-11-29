"""Real photos from Daniele's office (phone, hand held, evening light). Two views, each with an empty shot and a shot with one item.
A: empty vs purple umbrella on the cabinet.   B: empty vs black travel bottle/tumbler on the cabinet.
Photos are scaled to 60% (items are small in a wide shot). The camera moved a little between shots, so photos are aligned first.
"""
import os
import sys

import cv2
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import lostitems as L  # noqa: E402

OFFICE = os.path.join(os.path.dirname(HERE), "testdata", "office")
S = 0.6
# hand measured boxes at 60% scale
TRUTH = {"A": (599, 603, 713, 681), "B": (588, 565, 608, 615)}
CEILING = [(0.0, 0.0, 1.0, 0.30)]


def load(name):
    return cv2.resize(cv2.imread(os.path.join(OFFICE, name + ".jpg")), None, fx=S, fy=S)


@pytest.fixture(scope="module")
def det():
    return L.OnnxDetector()


def run(det, tmp_path, view, photo=None):
    base = load(f"{view}_empty")
    photo = load({"A": "A_umbrella", "B": "B_bottle"}[view]) if photo is None else photo
    sc = L.ItemScanner("K1.07", base, det, str(tmp_path), align=True, min_frac=0.0006,
                       small_unknown=True, ignore_zones=CEILING)
    sc.scan(photo, "t1", 10)
    return sc, sc.scan(photo, "t2", 10)


@pytest.mark.parametrize("view", ["A", "B"])
def test_item_is_found_where_it_is(det, tmp_path, view):
    sc, r = run(det, tmp_path, view)
    assert r["status"] == "confirmed"
    assert max(L.iou(c.box, TRUTH[view]) for c in sc.cands if c.reported) >= 0.4


@pytest.mark.parametrize("view", ["A", "B"])
def test_no_false_items(det, tmp_path, view):
    sc, r = run(det, tmp_path, view)
    wrong = [c for c in sc.cands if c.reported and L.iou(c.box, TRUTH[view]) < 0.1]
    assert len(wrong) <= 1, [(c.label, c.box) for c in wrong]  # measured, one stray blob is tolerated


def test_bottle_is_named_cup_or_bottle(det, tmp_path):
    sc, _ = run(det, tmp_path, "B")
    hit = max((c for c in sc.cands if c.reported), key=lambda c: L.iou(c.box, TRUTH["B"]))
    assert hit.label in ("cup", "bottle")


def test_empty_vs_empty_same_view_is_quiet(det, tmp_path):
    base = load("A_empty")
    shifted = cv2.warpAffine(base, __import__("numpy").float32([[1, 0, 6], [0, 1, 4]]), (base.shape[1], base.shape[0]),
                             borderMode=cv2.BORDER_REPLICATE)  # camera moved by a few pixels
    sc, r = run(det, tmp_path, "A", photo=shifted)
    assert r["flags"] == []


def test_photo_with_a_person_is_discarded(det, tmp_path):
    # real room photo with a COCO person pasted in: nothing stored
    import json
    M = json.load(open(os.path.join(os.path.dirname(HERE), "testdata", "manifest.json")))
    s = M["person"][0]
    person = cv2.imread(os.path.join(os.path.dirname(HERE), "testdata", s["photo"]))
    sc = L.ItemScanner("K1.07", cv2.imread(os.path.join(os.path.dirname(HERE), "testdata", s["base"])), det, str(tmp_path))
    r = sc.scan(person, "t", 10)
    assert r["status"] == "discarded_person" and r["flags"] == []

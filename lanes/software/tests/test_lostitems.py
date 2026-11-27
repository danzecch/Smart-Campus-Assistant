"""Lane software tests. Real photos from COCO128 (see make_scenes.py), known ground truth."""
import json
import os
import sys

import cv2
import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import lostitems as L  # noqa: E402

DATA = os.path.join(os.path.dirname(HERE), "testdata")
M = json.load(open(os.path.join(DATA, "manifest.json")))


def rd(name):
    return cv2.imread(os.path.join(DATA, name))


@pytest.fixture(scope="module")
def det():
    return L.OnnxDetector()


def scanner(det, tmp_path, base):
    return L.ItemScanner("K1.07", base, det, str(tmp_path))


def test_camera_gate():
    assert L.camera_allowed({"state": "empty", "empty_minutes": 10})
    assert not L.camera_allowed({"state": "empty", "empty_minutes": 9})
    assert not L.camera_allowed({"state": "occupied", "empty_minutes": 30})


@pytest.mark.parametrize("s", M["scenes"], ids=lambda s: s["tag"])
def test_changed_region_finds_item(s):
    regs = L.regions(L.changed_mask(rd(s["base"]), rd(s["photo"])))
    assert max(L.iou(r, tuple(s["box"])) for r in regs) >= 0.6


@pytest.mark.parametrize("s", M["scenes"], ids=lambda s: s["tag"])
def test_item_reported_after_two_photos_only(det, tmp_path, s):
    sc = scanner(det, tmp_path, rd(s["base"]))
    first = sc.scan(rd(s["photo"]), "2026-11-28T09:20:00Z", 20)
    assert first["flags"] == []          # one photo is never enough
    second = sc.scan(rd(s["photo"]), "2026-11-28T09:25:00Z", 25)
    assert len(second["flags"]) == 1
    f = second["flags"][0]
    assert f["first_seen"] == "2026-11-28T09:20:00Z" and f["photo_deleted"] is True
    assert os.path.exists(tmp_path / f["crop_path"])
    # position is where the item is: its centre is left or right of the image centre accordingly
    box = s["box"]
    assert (f["x_m"] < 0) == ((box[0] + box[2]) / 2 < 320)


def test_labels_for_clear_cases(det, tmp_path):
    right = {}
    for s in M["scenes"]:
        sc = scanner(det, tmp_path / s["tag"], rd(s["base"]))
        sc.scan(rd(s["photo"]), "t1", 20)
        right[s["tag"]] = [f["label"] for f in sc.scan(rd(s["photo"]), "t2", 20)["flags"]]
    # regression guard for what works today (3 of 9 on these harsh composites, see STATUS.md)
    assert right["bottle_0"] == ["bottle"] and right["bottle_1"] == ["bottle"] and right["book_0"] == ["book"]


@pytest.mark.parametrize("s", M["person"], ids=lambda s: s["tag"])
def test_person_photo_is_deleted_and_nothing_stored(det, tmp_path, s):
    photo = tmp_path / "shot.jpg"
    cv2.imwrite(str(photo), rd(s["photo"]))
    sc = scanner(det, tmp_path / "out", rd(s["base"]))
    r = sc.scan(rd(s["photo"]), "t", 20, photo_path=str(photo))
    assert r["status"] == "discarded_person" and r["flags"] == []
    assert not photo.exists()
    assert os.listdir(tmp_path / "out" / "crops") == []
    assert not os.path.exists(tmp_path / "out" / "object_flag.jsonl")


def test_camera_locked_when_room_not_empty_long_enough(det, tmp_path):
    s = M["scenes"][0]
    photo = tmp_path / "shot.jpg"
    cv2.imwrite(str(photo), rd(s["photo"]))
    sc = scanner(det, tmp_path / "out", rd(s["base"]))
    r = sc.scan(rd(s["photo"]), "t", 3, photo_path=str(photo))
    assert r["status"] == "camera_locked" and not photo.exists()


@pytest.mark.parametrize("gain", [0.8, 1.2])
@pytest.mark.parametrize("name", M["empty"])
def test_lighting_change_and_noise_is_not_an_item(det, tmp_path, name, gain):
    base = rd(name)
    noise = np.random.RandomState(1).normal(0, 6, base.shape)
    photo = np.clip(base.astype(np.float32) * gain + noise, 0, 255).astype(np.uint8)
    sc = scanner(det, tmp_path, base)
    sc.scan(photo, "t1", 20)
    assert sc.scan(photo, "t2", 20)["flags"] == []


def test_moved_chair_is_not_a_lost_item(det, tmp_path):
    s = M["furniture"][0]
    sc = scanner(det, tmp_path, rd(s["base"]))
    sc.scan(rd(s["photo"]), "t1", 20)
    assert sc.scan(rd(s["photo"]), "t2", 20)["flags"] == []

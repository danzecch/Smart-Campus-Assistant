"""Board logic (portable, no numpy): two sensors vote, 10 min rule, person gate, new-object box."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "board"))
import board_logic as B  # noqa: E402

W, H = 64, 48


def frame(v=100, rect=None, rv=220):
    f = bytearray([v]) * (W * H)
    if rect:
        x, y, w, h = rect
        for j in range(y, y + h):
            for i in range(x, x + w):
                f[j * W + i] = rv
    return f


def test_vote_needs_both_sensors_empty_and_fails_closed():
    assert B.vote("empty", "empty") == ("empty", 0.95)
    assert B.vote("occupied", "empty")[0] == "occupied"
    assert B.vote("empty", "occupied")[0] == "occupied"
    assert B.vote("empty", "unavailable") == ("empty", 0.6)      # one sensor left: allowed, less sure
    assert B.vote("unavailable", "unavailable")[0] == "occupied"  # nothing known: assume someone is there


def mk(person=False, cur=None):
    ref = frame()
    node = B.BoardNode("K1.07", ref, W, H, grab=lambda: cur if cur is not None else frame(),
                       person_fn=lambda f: person)
    return node


def kinds(ev):
    return [e["type"] for e in ev]


def test_camera_locked_until_ten_minutes_empty():
    n = mk(cur=frame(rect=(20, 20, 10, 10)))
    for t in (0, 300, 599):
        ev = n.step(t, "empty", "empty")
        assert ev[0]["camera"] == "locked" and "object_flag" not in kinds(ev)
    ev = n.step(600, "empty", "empty")
    assert ev[0]["camera"] == "open" and "object_flag" in kinds(ev)


def test_new_object_box_covers_it_and_photo_is_dropped():
    n = mk(cur=frame(rect=(20, 16, 12, 12)))
    n.step(0, "empty", "empty")
    ev = n.step(600, "empty", "empty")
    f = next(e for e in ev if e["type"] == "object_flag")
    x, y, w, h = f["box"]
    assert x <= 20 and y <= 16 and x + w >= 32 and y + h >= 28 and w * h < 3 * 12 * 12
    assert f["photo_deleted"] is True and 0 <= f["x_m"] and 0 <= f["y_m"]


def test_person_in_frame_means_nothing_is_kept():
    n = mk(person=True, cur=frame(rect=(20, 16, 12, 12)))
    n.step(0, "empty", "empty")
    ev = n.step(600, "empty", "empty")
    assert kinds(ev) == ["room_state", "photo_discarded"]


def test_light_change_alone_is_not_an_object():
    n = mk(cur=frame(v=140))
    n.step(0, "empty", "empty")
    assert "object_flag" not in kinds(n.step(600, "empty", "empty"))


def test_one_flag_per_empty_period_and_relock_when_someone_returns():
    n = mk(cur=frame(rect=(20, 16, 12, 12)))
    n.step(0, "empty", "empty")
    assert "object_flag" in kinds(n.step(600, "empty", "empty"))
    assert "object_flag" not in kinds(n.step(660, "empty", "empty"))     # same object, not again
    assert n.step(700, "occupied", "empty")[0]["camera"] == "locked"
    n.step(710, "empty", "empty")
    assert "object_flag" in kinds(n.step(1310, "empty", "empty"))        # new empty period, scans again


def test_stray_noise_blocks_do_not_stretch_the_box():
    cur = frame(rect=(20, 16, 12, 12))
    for x, y in ((0, 0), (56, 40), (60, 4)):     # three lone bright spots far away
        for j in range(4):
            for i in range(4):
                cur[(y + j) * W + x + i] = 250
    n = mk(cur=cur)
    n.step(0, "empty", "empty")
    f = next(e for e in n.step(600, "empty", "empty") if e["type"] == "object_flag")
    x, y, w, h = f["box"]
    assert x >= 16 and y >= 12 and x + w <= 36 and y + h <= 32


def test_fixed_camera_scenes_find_the_item_7_of_9():
    import cv2
    sys.path.insert(0, HERE)
    from test_finder import M
    w, h = 160, 120
    g = lambda im: cv2.GaussianBlur(cv2.cvtColor(cv2.resize(im, (w, h), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY), (3, 3), 0).tobytes()
    ok = n = 0
    for s in M["scenes"]:
        if s["label"] == "person":
            continue
        base = cv2.imread(os.path.join(os.path.dirname(HERE), "testdata", s["base"]))
        sc = cv2.imread(os.path.join(os.path.dirname(HERE), "testdata", s["photo"]))
        bx = B.changed_box(g(base), g(sc), w, h)
        x1, y1, x2, y2 = s["box"]
        sx, sy = w / sc.shape[1], h / sc.shape[0]
        gx = (x1 * sx, y1 * sy, x2 * sx, y2 * sy)
        n += 1
        if bx:
            iw = min(gx[2], bx[0] + bx[2]) - max(gx[0], bx[0])
            ih = min(gx[3], bx[1] + bx[3]) - max(gx[1], bx[1])
            inter = max(0, iw) * max(0, ih)
            union = (gx[2] - gx[0]) * (gx[3] - gx[1]) + bx[2] * bx[3] - inter
            ok += inter / union >= 0.5
    assert (ok, n) >= (7, 9)


# ---- door flow: the camera sits outside next to the door, a person shows the found item ----
def door(face=False, gate=600):
    return B.DoorNode("K1.07", grab=lambda: frame(rect=(20, 16, 12, 12)), face_fn=lambda f: face, gate_s=gate)


def test_door_camera_refuses_while_room_is_not_empty_long_enough():
    d = door()
    d.step(0, "occupied", "empty")
    assert d.press(10)["type"] == "photo_refused"
    d.step(20, "empty", "empty")
    assert d.press(300)["type"] == "photo_refused"           # empty, but not for 10 minutes yet


def test_door_camera_takes_photo_when_room_empty_long_enough_and_keeps_nothing():
    d = door()
    d.step(0, "empty", "empty")
    ev = d.press(600)
    assert ev["type"] == "photo_ready" and len(ev["frame"]) == W * H
    assert not any(isinstance(v, (bytes, bytearray)) for v in vars(d).values())   # the board keeps no photo
    assert d.press(620)["type"] == "photo_ready"             # next item, same empty room


def test_door_camera_drops_photo_with_a_face_and_relocks_when_someone_returns():
    d = door(face=True)
    d.step(0, "empty", "empty")
    assert d.press(600) == {"type": "photo_discarded", "reason": "face"}
    d = door()
    d.step(0, "empty", "empty")
    d.step(700, "occupied", "empty")
    assert d.press(710)["type"] == "photo_refused"


def test_door_room_state_reports_camera_locked_or_open():
    d = door()
    assert d.step(0, "empty", "empty")["camera"] == "locked"
    assert d.step(600, "empty", "empty")["camera"] == "open"


# ---- light changes must not look like a new item (lights off before class, on after; sun over 4 hours)
def textured(w=W, h=H):
    return bytearray(60 + ((i % w) * 5 + (i // w) * 7) % 120 for i in range(w * h))


def relit(f, gain=1.0, add=0, grad=0):
    out = bytearray(len(f))
    for i, v in enumerate(f):
        x = i % W
        out[i] = max(0, min(255, int(v * gain + add + grad * x / W)))
    return out


def test_lights_change_alone_flags_nothing():
    ref = textured()
    for kw in ({"gain": 0.4}, {"gain": 1.5}, {"add": -40}, {"add": 40}, {"grad": 60}, {"gain": 0.5, "grad": 40}):
        assert B.changed_box(ref, relit(ref, **kw), W, H) is None, kw


def test_item_still_found_when_lights_changed():
    ref = textured()
    for kw in ({"gain": 0.6}, {"gain": 1.3}, {"add": 30}, {"grad": 50}):
        cur = relit(ref, **kw)
        for j in range(20, 30):
            for i in range(30, 42):
                cur[j * W + i] = 255 if cur[j * W + i] < 150 else 0
        box = B.changed_box(ref, cur, W, H)
        assert box is not None, kw
        x, y, w, h = box
        assert x <= 36 <= x + w and y <= 25 <= y + h, (kw, box)


def with_patches(f, rects, add=70):
    out = bytearray(f)
    for (x0, y0, w, h) in rects:
        for y in range(y0, y0 + h):
            for x in range(x0, x0 + w):
                out[y * W + x] = min(255, out[y * W + x] + add)
    return out


def test_several_left_items_are_all_found_largest_first():
    ref = textured()
    cur = with_patches(ref, [(8, 8, 12, 12), (W - 36, H - 20, 16, 12)])
    boxes = B.changed_boxes(ref, cur, W, H)
    assert len(boxes) == 2
    assert boxes[0][2] * boxes[0][3] >= boxes[1][2] * boxes[1][3]
    assert B.changed_box(ref, cur, W, H) == boxes[0]
    assert B.changed_boxes(ref, ref, W, H) == []

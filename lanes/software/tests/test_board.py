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

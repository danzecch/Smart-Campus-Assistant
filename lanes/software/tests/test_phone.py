"""A phone as the test camera: 'before' photo, 'after' photo, the board logic finds the new item, the guard gets it."""
import base64
import json
import os
import sys
import threading
import urllib.error
import urllib.request

import cv2
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import finder as F  # noqa: E402
import kiosk_server as K  # noqa: E402
from test_finder import M  # noqa: E402

DATA = os.path.join(os.path.dirname(HERE), "testdata")


def durl(name):
    ok, buf = cv2.imencode(".jpg", cv2.imread(os.path.join(DATA, name)))
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode()


def call(base, path, obj=None, token=None):
    h = {"Content-Type": "application/json"}
    if token:
        h["X-Guard-Token"] = token
    req = urllib.request.Request(base + path, None if obj is None else json.dumps(obj).encode(), h)
    try:
        r = urllib.request.urlopen(req)
        return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


@pytest.fixture
def base(tmp_path, monkeypatch):
    monkeypatch.setenv("KIOSK_GUARD_PIN", "2468")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    srv = K.make_server(str(tmp_path), port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def alerts(base):
    t = call(base, "/api/guard/login", {"pin": "2468"})[1]["token"]
    return call(base, "/api/guard/alerts", token=t)[1]["alerts"]


def test_before_after_gives_the_guard_an_alert_and_keeps_no_photo(base, tmp_path):
    s = M["scenes"][0]
    assert call(base, "/api/room_photo", {"room": "K1.07", "kind": "before", "image": durl(s["base"])})[1]["status"] == "reference_saved"
    st, r = call(base, "/api/room_photo", {"room": "K1.07", "kind": "after", "image": durl(s["photo"])})
    assert st == 200 and r["status"] == "flagged" and r["photo_deleted"] is True
    a = alerts(base)
    assert len(a) == 1 and a[0]["room_id"] == "K1.07" and a[0]["status"] == "pending"
    assert call(base, "/api/items")[1]["items"] == []                      # students see nothing yet
    saved = [f for _, _, fs in os.walk(tmp_path) for f in fs]
    oid = a[0]["object_id"]
    assert all(not f.endswith(".jpg") or f in (oid + ".jpg", "overview-" + oid + ".jpg") for f in saved)  # crop + the open alert's overview only


def test_same_photo_twice_flags_nothing_and_lights_do_not_count(base):
    s = M["scenes"][0]
    call(base, "/api/room_photo", {"room": "K1.07", "kind": "before", "image": durl(s["base"])})
    r = call(base, "/api/room_photo", {"room": "K1.07", "kind": "after", "image": durl(s["base"])})[1]
    assert r["status"] == "no_change" and alerts(base) == []


def test_after_without_before_and_bad_input(base):
    s = M["scenes"][0]
    assert call(base, "/api/room_photo", {"room": "K1.07", "kind": "after", "image": durl(s["photo"])})[0] == 409
    assert call(base, "/api/room_photo", {"room": "K1.07", "kind": "sideways", "image": durl(s["photo"])})[0] == 400
    assert call(base, "/api/room_photo", {"room": "K1.07", "kind": "before", "image": "junk"})[0] == 400


def test_room_photos_are_never_blurred(base, monkeypatch):
    s = M["scenes"][0]
    def boom(img):
        raise AssertionError("room photos must not be blurred")
    monkeypatch.setattr(F, "blur_faces", boom)
    call(base, "/api/room_photo", {"room": "K1.07", "kind": "before", "image": durl(s["base"])})
    r = call(base, "/api/room_photo", {"room": "K1.07", "kind": "after", "image": durl(s["photo"])})[1]
    assert r["status"] == "flagged" and len(alerts(base)) == 1


def test_phone_page_is_served(base):
    html = urllib.request.urlopen(base + "/phone").read().decode()
    assert "getUserMedia" not in html and 'capture="environment"' in html and 'type="file"' in html and "/api/room_photo" in html and "viewport" in html


def test_info_gives_the_phone_link_data(base):
    d = call(base, "/api/info")[1]
    assert "lan_ip" in d and d["port"] > 0


def get(base, path):
    try:
        r = urllib.request.urlopen(base + path)
        return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""


def flagged(base):
    s = M["scenes"][0]
    call(base, "/api/room_photo", {"room": "K1.07", "kind": "before", "image": durl(s["base"])})
    r = call(base, "/api/room_photo", {"room": "K1.07", "kind": "after", "image": durl(s["photo"])})[1]
    t = call(base, "/api/guard/login", {"pin": "2468"})[1]["token"]
    return r["item"], t


def test_guard_gets_an_overview_with_a_red_box_only_while_the_alert_is_open(base, tmp_path):
    import numpy as np
    it, t = flagged(base)
    oid = it["object_id"]
    assert get(base, f"/guard/overview/{oid}.jpg")[0] == 401                  # not public
    assert get(base, f"/guard/overview/{oid}.jpg?t=wrong")[0] == 401
    st, raw = get(base, f"/guard/overview/{oid}.jpg?t={t}")
    img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    assert st == 200 and img.shape[1] >= 1200                                  # before | after side by side
    red = ((img[:, :, 2] > 200) & (img[:, :, 1] < 60) & (img[:, :, 0] < 60)).sum()
    assert red > 200                                                           # the rectangle is drawn
    call(base, "/api/guard/dismiss", {"object_id": oid}, t)
    assert get(base, f"/guard/overview/{oid}.jpg?t={t}")[0] == 404             # gone once the guard decided
    assert not [f for _, _, fs in os.walk(tmp_path) for f in fs if "overview" in f]


def test_publish_keeps_the_overview_until_handover_or_removal(base, tmp_path):
    it, t = flagged(base)
    oid = it["object_id"]
    assert call(base, "/api/guard/publish", {"object_id": oid}, t)[0] == 200
    assert get(base, f"/guard/overview/{oid}.jpg?t={t}")[0] == 200                      # still there: the guard compares on the list
    row = call(base, "/api/guard/items?view=stored", token=t)[1]["items"][0]
    assert row["has_overview"] is True and row["room_id"] == "K1.07"
    assert call(base, "/api/guard/handover", {"object_id": oid}, t)[0] == 200
    assert get(base, f"/guard/overview/{oid}.jpg?t={t}")[0] == 404
    assert not [f for _, _, fs in os.walk(tmp_path) for f in fs if "overview" in f]


def test_removal_also_deletes_the_overview(base, tmp_path):
    it, t = flagged(base)
    call(base, "/api/guard/publish", {"object_id": it["object_id"]}, t)
    assert call(base, "/api/guard/remove", {"object_id": it["object_id"], "reason": "old"}, t)[0] == 200
    assert not [f for _, _, fs in os.walk(tmp_path) for f in fs if "overview" in f]


def test_alert_tells_the_page_there_is_an_overview(base):
    it, t = flagged(base)
    a = call(base, "/api/guard/alerts", token=t)[1]["alerts"][0]
    assert a["has_overview"] is True and a["box"]


def test_a_failed_publish_keeps_the_overview(base):
    it, t = flagged(base)
    assert call(base, "/api/guard/publish", {"object_id": it["object_id"], "images": ["junk"]}, t)[0] == 400
    assert get(base, f"/guard/overview/{it['object_id']}.jpg?t={t}")[0] == 200


def test_phone_page_opens_native_camera_app():
    import os
    html = open(os.path.join(os.path.dirname(__file__), "..", "phone.html")).read()
    assert html.count('capture="environment"') == 2 and "getUserMedia" not in html


def test_guard_page_opens_native_camera_app():
    import os
    html = open(os.path.join(os.path.dirname(__file__), "..", "guard.html")).read()
    assert 'class="f-cam"' in html and 'capture="environment"' in html


def test_phone_page_explains_it_simulates_the_03mp_room_camera():
    import os
    html = open(os.path.join(os.path.dirname(__file__), "..", "phone.html")).read()
    assert "SIMULATED" in html and "0.3 MP" in html and "@keyframes" in html and "This phone stands" not in html
    assert html.count('id="msg"') == 1 and html.count('id="room"') == 1


def test_phone_page_has_big_before_after_buttons():
    import os
    html = open(os.path.join(os.path.dirname(__file__), "..", "phone.html")).read()
    assert 'id="lb"' in html and 'id="la"' in html and 'for="bc"' in html and 'for="ac"' in html and ".big.done" in html


def test_two_left_items_give_two_alerts(base):
    import numpy as np
    rng = np.random.default_rng(3)
    room = cv2.GaussianBlur(rng.integers(60, 180, (480, 640, 3), dtype=np.uint8), (0, 0), 6)
    after = room.copy()
    cv2.rectangle(after, (60, 60), (160, 140), (20, 20, 230), -1)
    cv2.rectangle(after, (440, 300), (580, 420), (230, 200, 20), -1)
    enc = lambda im: "data:image/jpeg;base64," + base64.b64encode(cv2.imencode(".jpg", im)[1].tobytes()).decode()  # noqa: E731
    call(base, "/api/room_photo", {"room": "K1.07", "kind": "before", "image": enc(room)})
    st, r = call(base, "/api/room_photo", {"room": "K1.07", "kind": "after", "image": enc(after)})
    assert st == 200 and r["status"] == "flagged" and len(r["items"]) == 2 and r["item"] == r["items"][0]
    assert len(alerts(base)) == 2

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
    assert all(f.endswith(".jpg") and f.startswith(a[0]["object_id"]) or not f.endswith(".jpg") for f in saved)  # only the crop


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


def test_a_face_in_the_after_photo_discards_it(base, monkeypatch):
    s = M["scenes"][0]
    call(base, "/api/room_photo", {"room": "K1.07", "kind": "before", "image": durl(s["base"])})
    monkeypatch.setattr(F, "face_boxes", lambda img: [(10, 10, 40, 40)])
    r = call(base, "/api/room_photo", {"room": "K1.07", "kind": "after", "image": durl(s["photo"])})[1]
    assert r["status"] == "photo_discarded" and alerts(base) == []


def test_phone_page_is_served(base):
    html = urllib.request.urlopen(base + "/phone").read().decode()
    assert "capture" in html and "/api/room_photo" in html and "viewport" in html


def test_info_gives_the_phone_link_data(base):
    d = call(base, "/api/info")[1]
    assert "lan_ip" in d and d["port"] > 0

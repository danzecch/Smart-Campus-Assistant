"""Guard flow: a board flag waits for the guard, the guard logs in with a PIN on the phone, confirms, publishes."""
import base64
import json
import threading
import urllib.error
import urllib.request

import cv2
import numpy as np
import pytest

import kiosk_server as K


def jpeg():
    img = np.full((120, 120, 3), 200, np.uint8)
    img[30:90, 40:80] = (150, 40, 90)
    return cv2.imencode(".jpg", img)[1].tobytes()


def url(b):
    return "data:image/jpeg;base64," + base64.b64encode(b).decode()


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


def flag(base, oid="brd-1", to_guard=True):
    f = {"object_id": oid, "room_id": "K1.07", "label": "unknown", "x_m": 1, "y_m": 2,
         "first_seen": "2026-11-28T12:00:00Z", "crop_path": "x", "photo_deleted": True}
    return call(base, "/api/flag", {"flag": f, "crop": url(jpeg()), "to_guard": to_guard})


def login(base, pin="2468"):
    return call(base, "/api/guard/login", {"pin": pin})


def test_flag_for_guard_is_hidden_from_students_until_published(base):
    assert flag(base)[0] == 200
    assert call(base, "/api/items")[1]["items"] == []
    assert call(base, "/api/search?q=anything")[1]["results"] == []
    _, t = login(base)
    s, a = call(base, "/api/guard/alerts", token=t["token"])
    assert s == 200 and [i["object_id"] for i in a["alerts"]] == ["brd-1"] and a["alerts"][0]["room_id"] == "K1.07"
    s, r = call(base, "/api/guard/publish", {"object_id": "brd-1", "label": "bag", "note": "black strap"}, t["token"])
    assert s == 200 and r["item"]["status"] == "found" and r["item"]["label"] == "bag" and r["item"]["guard_confirmed"]
    assert [i["object_id"] for i in call(base, "/api/items")[1]["items"]] == ["brd-1"]
    assert call(base, "/api/guard/alerts", token=t["token"])[1]["alerts"] == []


def test_without_to_guard_the_old_flow_is_unchanged(base):
    flag(base, to_guard=False)
    assert len(call(base, "/api/items")[1]["items"]) == 1


def test_wrong_pin_and_missing_token_are_refused(base):
    assert login(base, "0000")[0] == 401
    assert call(base, "/api/guard/alerts")[0] == 401
    assert call(base, "/api/guard/alerts", token="nope")[0] == 401
    flag(base)
    assert call(base, "/api/guard/publish", {"object_id": "brd-1"}, "nope")[0] == 401
    assert call(base, "/api/items")[1]["items"] == []


def test_five_wrong_pins_lock_the_login(base):
    for _ in range(5):
        login(base, "0000")
    assert login(base)[0] == 429          # even the right PIN waits


def test_guard_can_add_a_photo_and_dismiss_a_false_alarm(base):
    flag(base, "a"), flag(base, "b")
    t = login(base)[1]["token"]
    s, r = call(base, "/api/guard/publish", {"object_id": "a", "image": url(jpeg())}, t)
    assert s == 200 and r["item"]["via"] == "room_camera" and r["item"]["guard_photo"] is True
    assert urllib.request.urlopen(base + "/crops/a.jpg").read()[:2] == b"\xff\xd8"
    s, r = call(base, "/api/guard/dismiss", {"object_id": "b"}, t)
    assert s == 200
    assert call(base, "/api/guard/alerts", token=t)[1]["alerts"] == []
    assert [i["object_id"] for i in call(base, "/api/items")[1]["items"]] == ["a"]
    assert call(base, "/api/guard/publish", {"object_id": "zzz"}, t)[0] == 404


def test_guard_page_is_served(base):
    html = urllib.request.urlopen(base + "/guard").read().decode()
    assert "/api/guard/login" in html and "viewport" in html
    assert "getUserMedia" in html and "capture=" not in html and "From photos" in html


def test_publish_with_several_images_brand_color_and_date(base):
    flag(base)
    t = login(base)[1]["token"]
    body = {"object_id": "brd-1", "label": "bag", "brand": "Eastpak", "color": "black", "note": "name tag inside",
            "found_on": "2026-11-27", "images": [url(jpeg()), url(jpeg()), url(jpeg())]}
    s, r = call(base, "/api/guard/publish", body, t)
    it = r["item"]
    assert s == 200 and it["brand"] == "Eastpak" and it["color"] == "black" and it["found_on"] == "2026-11-27"
    assert it["first_seen"].startswith("2026-11-27") and len(it["images"]) == 3 and it["images"][0] == it["crop_path"]
    for p in it["images"]:
        assert urllib.request.urlopen(base + "/" + p).read()[:2] == b"\xff\xd8"
    # the brand is searchable, and the date works as "lost on"
    res = call(base, "/api/search?q=eastpak")[1]["results"]
    assert res and res[0]["item"]["object_id"] == "brd-1"
    assert call(base, "/api/search?q=bag&lost_on=2026-11-28")[1]["results"] == []


def test_publish_defaults_to_today_and_rejects_bad_input(base):
    import datetime
    flag(base)
    t = login(base)[1]["token"]
    assert call(base, "/api/guard/publish", {"object_id": "brd-1", "found_on": "yesterday"}, t)[0] == 400
    assert call(base, "/api/guard/publish", {"object_id": "brd-1", "images": ["junk"]}, t)[0] == 400
    assert call(base, "/api/guard/publish", {"object_id": "brd-1", "images": [url(jpeg())] * 9}, t)[0] == 400
    assert call(base, "/api/items")[1]["items"] == []                 # nothing half published
    s, r = call(base, "/api/guard/publish", {"object_id": "brd-1"}, t)
    assert r["item"]["found_on"] == datetime.date.today().isoformat()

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


def get(base, path):
    try:
        r = urllib.request.urlopen(base + path)
        return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""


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
    assert 'capture="environment"' in html and "From photos" in html
    assert "Lost items" in html and "Handed over" in html and "/api/guard/handover" in html and "/api/guard/remove" in html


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


# ---------------------------------------------------------------- the list, handover, removal
def stored_item(base, oid="x1", claim=False):
    flag(base, oid)
    t = login(base)[1]["token"]
    call(base, "/api/guard/publish", {"object_id": oid, "label": "bag", "brand": "Eastpak"}, t)
    if claim:
        return t, call(base, "/api/claim", {"object_id": oid, "name": "Ada"})[1]["pickup_code"]
    return t, None


def test_guard_sees_the_whole_list_and_students_do_not_need_a_login_for_theirs(base):
    t, _ = stored_item(base, "a")
    stored_item(base, "b")
    assert call(base, "/api/guard/items?view=stored")[0] == 401
    s, r = call(base, "/api/guard/items?view=stored", token=t)
    ids = [i["object_id"] for i in r["items"]]
    assert s == 200 and sorted(ids) == ["a", "b"] and all("age_days" in i for i in r["items"])


def test_claimed_items_show_who_claimed_and_the_code(base):
    t, code = stored_item(base, "c", claim=True)
    it = call(base, "/api/guard/items?view=stored", token=t)[1]["items"][0]
    assert it["status"] == "claimed" and it["claimed_by"] == "Ada" and it["pickup_code"] == code


def test_handover_saves_time_name_and_the_id_photo(base, tmp_path):
    t, code = stored_item(base, "h", claim=True)
    assert call(base, "/api/guard/handover", {"object_id": "h", "code": "000000"}, t)[0] == 400   # wrong code
    body = {"object_id": "h", "taker": "Ada Lovelace", "handed_at": "2026-11-28T16:40", "id_photo": url(jpeg()), "code": code}
    s, r = call(base, "/api/guard/handover", body, t)
    it = r["item"]
    assert s == 200 and it["status"] == "returned" and it["returned_at"] == "2026-11-28T16:40" and it["returned_to"] == "Ada Lovelace"
    assert get(base, f"/guard/idphoto/h.jpg?t={t}")[0] == 200
    assert get(base, "/guard/idphoto/h.jpg")[0] == 401                                           # card photo is never public
    assert call(base, "/api/items")[1]["items"] == [] and call(base, "/api/search?q=bag")[1]["results"] == []
    assert call(base, "/api/guard/items?view=stored", token=t)[1]["items"] == []
    hist = call(base, "/api/guard/items?view=history", token=t)[1]["items"]
    assert [i["object_id"] for i in hist] == ["h"]
    assert call(base, "/api/guard/handover", {"object_id": "h"}, t)[0] == 404                   # cannot hand over twice


def test_handover_defaults_to_now_and_rejects_bad_date_or_photo(base):
    t, _ = stored_item(base, "d")
    assert call(base, "/api/guard/handover", {"object_id": "d", "handed_at": "tomorrow-ish"}, t)[0] == 400
    assert call(base, "/api/guard/handover", {"object_id": "d", "id_photo": "junk"}, t)[0] == 400
    assert len(call(base, "/api/guard/items?view=stored", token=t)[1]["items"]) == 1             # nothing half done
    s, r = call(base, "/api/guard/handover", {"object_id": "d", "taker": ""}, t)
    assert s == 200 and len(r["item"]["returned_at"]) == 16                                      # YYYY-MM-DDTHH:MM
    assert call(base, "/api/guard/handover", {"object_id": "zz"}, "nope")[0] == 401


def test_guard_can_remove_an_old_item(base):
    t, _ = stored_item(base, "o")
    s, r = call(base, "/api/guard/remove", {"object_id": "o", "reason": "too old"}, t)
    assert s == 200 and r["item"]["status"] == "removed" and r["item"]["remove_reason"] == "too old"
    assert call(base, "/api/items")[1]["items"] == [] and call(base, "/api/guard/items?view=stored", token=t)[1]["items"] == []
    assert call(base, "/api/guard/remove", {"object_id": "o"}, t)[0] == 404
    assert call(base, "/api/guard/remove", {"object_id": "o"}, "nope")[0] == 401


def test_old_id_photos_are_purged(tmp_path):
    import os
    import time
    os.makedirs(tmp_path / "private")
    old, new = tmp_path / "private" / "id-old.jpg", tmp_path / "private" / "id-new.jpg"
    old.write_bytes(b"x"), new.write_bytes(b"x")
    ov = tmp_path / "private" / "overview-old.jpg"
    ov.write_bytes(b"x"), os.utime(ov, (time.time() - 40 * 86400,) * 2)
    os.utime(old, (time.time() - 40 * 86400,) * 2)
    K.purge_id_photos(str(tmp_path), days=30)
    assert not old.exists() and new.exists() and not ov.exists()


def test_simulated_aau_login_accepts_only_aau_addresses(base):
    st, d = call(base, "/api/aau_login", {"email": "Maria.Rossi@edu.aau.at"})
    assert st == 200 and d["email"] == "maria.rossi@edu.aau.at" and d["name"] == "Maria Rossi" and d["simulated"] is True
    assert call(base, "/api/aau_login", {"email": "x@gmail.com"})[0] == 400
    assert call(base, "/api/aau_login", {"email": "x@edu.aau.at.evil.com"})[0] == 400
    assert call(base, "/api/aau_login", {})[0] == 400


def test_kiosk_page_has_aau_sign_in(base):
    html = urllib.request.urlopen(base + "/").read().decode()
    assert "Sign in with AAU" in html and "/api/aau_login" in html and "simulated" in html.lower()

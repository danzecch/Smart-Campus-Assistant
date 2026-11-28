"""Room empty -> the SIMULATED room camera scans by itself -> booker emailed (campus_app) -> guard alerted only at end of day
if nobody claimed the item. The board logic is real, the camera photos are simulated test scenes (source: sim_camera)."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import kiosk_server as K
from test_guard import call, login


@pytest.fixture
def campus():
    st = {"posts": [], "lost": {}, "last_id": 3,
          "events": [{"id": 3, "room_id": "z-1-09", "kind": "ghost", "message": "old release from before the kiosk started"}]}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            st["posts"].append(self.path)
            cid = len(st["posts"])
            st["lost"][cid] = "found"
            self.send_response(200); self.end_headers(); self.wfile.write(json.dumps({"ok": True, "id": cid}).encode())

        def do_GET(self):
            if self.path.startswith("/api/events/recent"):
                body = json.dumps({"last_id": st["last_id"], "events": st["events"][::-1][:10]}).encode()
                self.send_response(200); self.end_headers(); self.wfile.write(body)
                return
            body = json.dumps([{"id": i, "status": s} for i, s in st["lost"].items()]).encode()
            self.send_response(200); self.end_headers(); self.wfile.write(body)

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", st
    srv.shutdown()


@pytest.fixture
def kiosk(tmp_path, monkeypatch, campus):
    monkeypatch.setenv("KIOSK_GUARD_PIN", "2468")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("CAMPUS_URL", campus[0])
    monkeypatch.setenv("CAMPUS_ROOM_MAP", "K1.07=z-1-09")
    monkeypatch.setenv("KIOSK_POLL_S", "0.2")
    srv = K.make_server(str(tmp_path), port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def state(kiosk, st, camera, room="K1.07", mins=10):
    return call(kiosk, "/api/room_state", {"room_id": room, "state": st, "empty_minutes": mins, "camera": camera, "source": "sim"})


def wait(cond, s=5.0):
    end = time.time() + s
    while not cond() and time.time() < end:
        time.sleep(0.05)
    return cond()


def alerts(kiosk):
    return call(kiosk, "/api/guard/alerts", None, login(kiosk)[1]["token"])[1]["alerts"]


def test_occupied_or_locked_camera_never_scans(kiosk, campus):
    state(kiosk, "occupied", "locked", mins=0)
    state(kiosk, "empty", "locked", mins=5)
    time.sleep(0.5)
    assert campus[1]["posts"] == []


def test_room_empty_scans_once_and_emails_booker_but_does_not_alert_guard(kiosk, campus):
    state(kiosk, "empty", "open")
    assert wait(lambda: len(campus[1]["posts"]) >= 1)
    state(kiosk, "empty", "open", mins=11)      # next minute: same empty period, no second scan
    time.sleep(0.5)
    n = len(campus[1]["posts"])
    assert campus[1]["posts"] == ["/api/lost-items"] * n
    assert alerts(kiosk) == []                  # guard only hears at end of day
    assert call(kiosk, "/api/items")[1]["items"] == []   # and the public list does not show it yet
    state(kiosk, "empty", "open", mins=12)
    time.sleep(0.3)
    assert len(campus[1]["posts"]) == n


def test_after_people_return_the_next_empty_period_scans_again(kiosk, campus):
    state(kiosk, "empty", "open")
    assert wait(lambda: len(campus[1]["posts"]) >= 1)
    n = len(campus[1]["posts"])
    state(kiosk, "occupied", "locked", mins=0)
    state(kiosk, "empty", "open")
    assert wait(lambda: len(campus[1]["posts"]) > n)


def test_end_of_day_alerts_guard_when_nobody_claimed(kiosk, campus):
    state(kiosk, "empty", "open")
    assert wait(lambda: len(campus[1]["posts"]) >= 1)
    time.sleep(0.3)
    assert alerts(kiosk) == []
    st, r = call(kiosk, "/api/end_of_day", {})
    assert st == 200 and r["to_guard"] >= 1
    a = alerts(kiosk)
    assert len(a) == r["to_guard"] and a[0]["via"] == "room_camera" and "nobody" in a[0]["alert_reason"].lower()
    assert a[0]["has_overview"] and a[0]["source"] == "sim_camera"


def test_end_of_day_skips_items_the_booker_already_claimed(kiosk, campus):
    state(kiosk, "empty", "open")
    assert wait(lambda: len(campus[1]["posts"]) >= 1)
    time.sleep(0.3)
    for cid in campus[1]["lost"]:
        campus[1]["lost"][cid] = "claimed"
    st, r = call(kiosk, "/api/end_of_day", {})
    assert r["to_guard"] == 0 and r["claimed"] >= 1
    assert alerts(kiosk) == []


def test_guard_publishing_an_end_of_day_alert_does_not_email_again(kiosk, campus):
    state(kiosk, "empty", "open")
    assert wait(lambda: len(campus[1]["posts"]) >= 1)
    time.sleep(0.3)
    call(kiosk, "/api/end_of_day", {})
    n = len(campus[1]["posts"])
    t = login(kiosk)[1]["token"]
    a = alerts(kiosk)[0]
    assert call(kiosk, "/api/guard/publish", {"object_id": a["object_id"], "label": a["label"]}, t)[0] == 200
    time.sleep(0.5)
    assert len(campus[1]["posts"]) == n


def test_works_without_campus_website(tmp_path, monkeypatch):
    monkeypatch.setenv("KIOSK_GUARD_PIN", "2468")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("CAMPUS_URL", "http://127.0.0.1:9")   # nothing listens
    srv = K.make_server(str(tmp_path), port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        st, r = call(base, "/api/auto_scan", {"room": "K1.07"})
        assert st == 200 and r["status"] == "flagged" and r["items"]
        st, r = call(base, "/api/end_of_day", {})
        assert r["to_guard"] >= 1   # campus down -> the guard is told (safe side)
    finally:
        srv.shutdown()


def test_auto_scan_endpoint_labels_everything_as_simulated(kiosk):
    st, r = call(kiosk, "/api/auto_scan", {"room": "K1.07", "scene": "bag_1"})
    assert st == 200 and r["status"] == "flagged"
    it = r["items"][0]
    assert it["source"] == "sim_camera" and it["photo_deleted"] and it["status"] == "waiting"
    assert call(kiosk, "/api/auto_scan", {"room": "K1.07", "scene": "nope"})[0] == 400


def test_guard_page_shows_why_the_alert_came():
    import os
    html = open(os.path.join(os.path.dirname(K.__file__), "guard.html")).read()
    assert "alert_reason" in html


def test_device_camera_takes_over_from_the_kiosk_simulation(kiosk, campus):
    """The ESP32 (Velxio) is the camera: its heartbeat switches the kiosk's own simulated scan off for that room."""
    assert call(kiosk, "/api/device_camera", {"room": "K1.07"})[0] == 200
    state(kiosk, "empty", "open")
    time.sleep(0.6)
    assert campus[1]["posts"] == []


def test_esp_photos_before_and_after_confirmation_become_waiting_items(kiosk, campus):
    from test_phone import durl
    call(kiosk, "/api/device_camera", {"room": "K1.07"})
    assert call(kiosk, "/api/room_photo", {"room": "K1.07", "kind": "before", "image": durl("base_cup_0.jpg"), "auto": True})[1]["status"] == "reference_saved"
    st, r = call(kiosk, "/api/room_photo", {"room": "K1.07", "kind": "after", "image": durl("scene_cup_0.jpg"), "auto": True, "source": "esp_sim"})
    assert st == 200 and r["status"] == "flagged"
    assert all(i["status"] == "waiting" and i["source"] == "esp_sim" for i in r["items"])
    assert wait(lambda: len(campus[1]["posts"]) >= len(r["items"]))     # booker emailed
    assert alerts(kiosk) == []                                         # guard waits for end of day
    assert call(kiosk, "/api/end_of_day", {})[1]["to_guard"] == len(r["items"])


def test_photo_without_auto_flag_still_alerts_guard_at_once(kiosk, campus):
    from test_phone import durl
    call(kiosk, "/api/room_photo", {"room": "K1.07", "kind": "before", "image": durl("base_cup_0.jpg")})
    call(kiosk, "/api/room_photo", {"room": "K1.07", "kind": "after", "image": durl("scene_cup_0.jpg")})
    assert len(alerts(kiosk)) >= 1 and campus[1]["posts"] == []


def release(campus, room="z-1-09"):
    campus["last_id"] += 1
    campus["events"].append({"id": campus["last_id"], "room_id": room, "kind": "ghost", "message": "Ghost booking released"})


def test_booking_released_takes_the_picture_and_sends_it(kiosk, campus):
    time.sleep(1.2)                                  # the old release from before startup was ignored
    assert campus[1]["posts"] == []
    release(campus[1])
    assert wait(lambda: len(campus[1]["posts"]) >= 1)  # no board connected: the kiosk's simulated camera scans


def test_booking_released_tells_the_esp_to_take_the_picture(kiosk, campus):
    call(kiosk, "/api/device_camera", {"room": "K1.07"})
    time.sleep(1.2)                                  # let the kiosk look at the feed once
    n0 = call(kiosk, "/api/room_states")[1]["rooms"].get("K1.07", {}).get("confirm_id", 0)
    release(campus[1])
    assert wait(lambda: call(kiosk, "/api/room_states")[1]["rooms"].get("K1.07", {}).get("confirm_id", 0) > n0)
    st = call(kiosk, "/api/room_states")[1]["rooms"]["K1.07"]
    assert st["state"] == "empty" and st["camera"] == "open"
    assert campus[1]["posts"] == []                  # the board does the scan, not the kiosk simulation
    release(campus[1])                               # next release: new confirmation
    assert wait(lambda: call(kiosk, "/api/room_states")[1]["rooms"]["K1.07"]["confirm_id"] > n0 + 1)

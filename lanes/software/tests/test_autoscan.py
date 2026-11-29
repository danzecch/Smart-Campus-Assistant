"""Room freed -> ONE photo from the (simulated) room camera -> object detection for watched objects (laptop, bag, phone...) ->
booker emailed (campus_app) -> guard alerted only at end of day if nobody claimed it. Detector is replaced by a fake here
(the real YOLO is tested in test_lostitems); the photos in the demo come from the ESP32 simulator."""
import base64
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import cv2
import pytest

import kiosk_server as K
from lostitems import Detection
from test_guard import call, login

PHOTO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "testdata", "office", "A_empty.jpg")


class FakeDet:
    def __init__(self, dets):
        self.dets = dets

    def detect(self, img, conf=0.25, iou=0.5):
        return self.dets


LAPTOP = [Detection("laptop", 0.8, (100, 100, 300, 250))]


def photo():
    ok, buf = cv2.imencode(".jpg", cv2.imread(PHOTO))
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode()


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
            elif self.path.startswith("/api/admin/overview") and st.get("mail"):
                body = json.dumps({"emails": [st["mail"]]}).encode()
            else:
                body = json.dumps([{"id": i, "status": s} for i, s in st["lost"].items()]).encode()
            self.send_response(200); self.end_headers(); self.wfile.write(body)

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", st
    srv.shutdown()


def make(tmp_path, monkeypatch, campus_url, dets):
    monkeypatch.setenv("KIOSK_GUARD_PIN", "2468")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("CAMPUS_URL", campus_url)
    monkeypatch.setenv("CAMPUS_ROOM_MAP", "K1.07=z-1-09")
    monkeypatch.setenv("KIOSK_POLL_S", "0.2")
    srv = K.make_server(str(tmp_path), port=0, detector=FakeDet(dets))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


@pytest.fixture
def kiosk(tmp_path, monkeypatch, campus):
    srv, base = make(tmp_path, monkeypatch, campus[0], LAPTOP)
    yield base
    srv.shutdown()


def state(kiosk, st, camera, room="K1.07", mins=10):
    return call(kiosk, "/api/room_state", {"room_id": room, "state": st, "empty_minutes": mins, "camera": camera, "source": "sim"})


def confirm_id(kiosk):
    return call(kiosk, "/api/room_states")[1]["rooms"].get("K1.07", {}).get("confirm_id", 0)


def wait(cond, s=5.0):
    end = time.time() + s
    while not cond() and time.time() < end:
        time.sleep(0.05)
    return cond()


def alerts(kiosk):
    return call(kiosk, "/api/guard/alerts", None, login(kiosk)[1]["token"])[1]["alerts"]


def scan(kiosk, **kw):
    return call(kiosk, "/api/auto_scan", dict({"room": "K1.07", "image": photo()}, **kw))


def release(campus, room="z-1-09"):
    campus["last_id"] += 1
    campus["events"].append({"id": campus["last_id"], "room_id": room, "kind": "ghost", "message": "Ghost booking released"})


def test_one_photo_finds_the_watched_object_and_emails_booker_but_not_guard(kiosk, campus):
    st, r = scan(kiosk, source="sim_camera")
    assert st == 200 and r["status"] == "flagged" and r["photo_deleted"]
    it = r["items"][0]
    assert it["label"] == "laptop" and it["source"] == "sim_camera" and it["status"] == "waiting" and it["confidence"] == 0.8
    assert wait(lambda: campus[1]["posts"] == ["/api/lost-items"])
    assert alerts(kiosk) == []                                           # guard only hears at end of day
    assert call(kiosk, "/api/items")[1]["items"] == []                   # and the public list does not show it yet


def test_objects_that_are_not_watched_are_ignored(tmp_path, monkeypatch, campus):
    srv, base = make(tmp_path, monkeypatch, campus[0], [Detection("chair", 0.9, (0, 0, 50, 50)), Detection("laptop", 0.2, (5, 5, 60, 60))])
    try:
        st, r = scan(base)
        assert r["status"] == "no_item" and r["items"] == []
        time.sleep(0.4)
        assert campus[1]["posts"] == []
    finally:
        srv.shutdown()


def test_backpack_phone_and_laptop_are_each_one_item(tmp_path, monkeypatch, campus):
    srv, base = make(tmp_path, monkeypatch, campus[0], [Detection("backpack", 0.7, (0, 0, 80, 90)), Detection("cell_phone", 0.5, (200, 200, 230, 260)),
                                                        Detection("laptop", 0.9, (300, 100, 500, 220))])
    try:
        st, r = scan(base)
        assert [i["label"] for i in r["items"]] == ["laptop", "bag", "phone"]    # strongest first
    finally:
        srv.shutdown()


def test_a_person_in_the_photo_throws_the_photo_away(tmp_path, monkeypatch, campus):
    srv, base = make(tmp_path, monkeypatch, campus[0], LAPTOP + [Detection("person", 0.6, (0, 0, 40, 120))])
    try:
        st, r = scan(base)
        assert r["status"] == "person_in_photo" and r["items"] == []
        time.sleep(0.4)
        assert campus[1]["posts"] == []
    finally:
        srv.shutdown()


def test_bad_image_is_refused(kiosk):
    assert call(kiosk, "/api/auto_scan", {"room": "K1.07", "image": "nope"})[0] == 400


def test_occupied_or_locked_camera_never_asks_for_a_picture(kiosk):
    state(kiosk, "occupied", "locked", mins=0)
    state(kiosk, "empty", "locked", mins=5)
    assert confirm_id(kiosk) == 0


def test_camera_gate_open_asks_for_one_picture_per_empty_period(kiosk):
    state(kiosk, "empty", "open")
    assert confirm_id(kiosk) == 1
    state(kiosk, "empty", "open", mins=11)
    assert confirm_id(kiosk) == 1
    state(kiosk, "occupied", "locked", mins=0)
    state(kiosk, "empty", "open")
    assert confirm_id(kiosk) == 2


def test_booking_released_asks_the_board_for_the_picture(kiosk, campus):
    time.sleep(1.2)                                  # the old release from before startup is ignored
    assert confirm_id(kiosk) == 0
    release(campus[1])
    assert wait(lambda: confirm_id(kiosk) == 1)
    st = call(kiosk, "/api/room_states")[1]["rooms"]["K1.07"]
    assert st["state"] == "empty" and st["camera"] == "open"
    release(campus[1])
    assert wait(lambda: confirm_id(kiosk) == 2)
    release(campus[1], room="z-9-99")                # another room: not ours
    time.sleep(0.6)
    assert confirm_id(kiosk) == 2


def test_esp_photo_after_confirmation_is_detected(kiosk, campus):
    """What the Velxio bridge sends: ONE photo with auto=true. A 'before' photo is not needed any more."""
    assert call(kiosk, "/api/room_photo", {"room": "K1.07", "kind": "before", "image": photo(), "auto": True})[1]["status"] == "not_needed"
    st, r = call(kiosk, "/api/room_photo", {"room": "K1.07", "kind": "after", "image": photo(), "auto": True, "source": "esp_sim"})
    assert st == 200 and r["status"] == "flagged" and r["items"][0]["source"] == "esp_sim" and r["items"][0]["label"] == "laptop"
    assert wait(lambda: len(campus[1]["posts"]) == 1)


def test_device_camera_heartbeat_is_accepted(kiosk):
    assert call(kiosk, "/api/device_camera", {"room": "K1.07"})[0] == 200


def test_end_of_day_alerts_guard_when_nobody_claimed(kiosk, campus):
    scan(kiosk)
    assert wait(lambda: len(campus[1]["posts"]) >= 1)
    time.sleep(0.3)
    assert alerts(kiosk) == []
    st, r = call(kiosk, "/api/end_of_day", {})
    assert st == 200 and r["to_guard"] == 1
    a = alerts(kiosk)
    assert len(a) == 1 and a[0]["via"] == "room_camera" and "nobody" in a[0]["alert_reason"].lower()
    assert a[0]["has_overview"] and a[0]["label"] == "laptop"


def test_end_of_day_skips_items_the_booker_already_claimed(kiosk, campus):
    scan(kiosk)
    assert wait(lambda: len(campus[1]["posts"]) >= 1)
    time.sleep(0.3)
    for cid in campus[1]["lost"]:
        campus[1]["lost"][cid] = "claimed"
    r = call(kiosk, "/api/end_of_day", {})[1]
    assert r["to_guard"] == 0 and r["claimed"] == 1
    assert alerts(kiosk) == []


def test_guard_publishing_an_end_of_day_alert_does_not_email_again(kiosk, campus):
    scan(kiosk)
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
    srv, base = make(tmp_path, monkeypatch, "http://127.0.0.1:9", LAPTOP)    # nothing listens
    try:
        assert scan(base)[1]["status"] == "flagged"
        assert call(base, "/api/end_of_day", {})[1]["to_guard"] == 1         # campus down -> the guard is told (safe side)
    finally:
        srv.shutdown()


def test_guard_page_shows_why_the_alert_came():
    html = open(os.path.join(os.path.dirname(K.__file__), "guard.html")).read()
    assert "alert_reason" in html


def test_test_photos_kept_only_when_flag_set(tmp_path, monkeypatch, campus):
    monkeypatch.setenv("KIOSK_KEEP_TEST_PHOTOS", "1")
    srv, base = make(tmp_path, monkeypatch, campus[0], LAPTOP)
    try:
        scan(base, source="webcam_sim")
        files = sorted(os.listdir(tmp_path / "test_photos"))
        assert any(f.endswith(".jpg") for f in files) and any(f.endswith(".json") for f in files)
        raw = json.load(open(tmp_path / "test_photos" / [f for f in files if f.endswith(".json")][0]))
        assert raw == [{"name": "laptop", "conf": 0.8}]
    finally:
        srv.shutdown()


def test_no_test_photos_by_default(kiosk, tmp_path):
    monkeypatch_free = os.environ.pop("KIOSK_KEEP_TEST_PHOTOS", None)
    scan(kiosk)
    assert not any(tmp_path.rglob("test_photos"))


def test_flag_file_in_data_folder_also_keeps_photos(tmp_path, monkeypatch, campus):
    monkeypatch.delenv("KIOSK_KEEP_TEST_PHOTOS", raising=False)
    (tmp_path / "KEEP_TEST_PHOTOS").write_text("")
    srv, base = make(tmp_path, monkeypatch, campus[0], LAPTOP)
    try:
        scan(base)
        assert os.listdir(tmp_path / "test_photos")
    finally:
        srv.shutdown()


def test_umbrella_is_a_watched_item(tmp_path, monkeypatch, campus):
    srv, base = make(tmp_path, monkeypatch, campus[0], [Detection("umbrella", 0.7, (50, 50, 200, 300))])
    try:
        st, r = scan(base)
        assert r["status"] == "flagged" and r["items"][0]["label"] == "umbrella"
    finally:
        srv.shutdown()


def test_two_boxes_on_one_object_are_one_item(tmp_path, monkeypatch, campus):
    dets = [Detection("umbrella", 0.62, (100, 100, 300, 300)), Detection("umbrella", 0.58, (120, 110, 280, 290)),
            Detection("umbrella", 0.60, (400, 100, 500, 200))]
    srv, base = make(tmp_path, monkeypatch, campus[0], dets)
    try:
        st, r = scan(base)
        assert [i["confidence"] for i in r["items"]] == [0.62, 0.6]   # the inner box is dropped, the far one stays
    finally:
        srv.shutdown()


def test_scan_status_lists_scans_and_allows_the_admin_page(kiosk):
    assert call(kiosk, "/api/scan_status")[1]["scans"] == []
    scan(kiosk, source="webcam_sim")
    sc = call(kiosk, "/api/scan_status")[1]["scans"]
    assert len(sc) == 1 and sc[0]["status"] == "flagged" and sc[0]["items"] == ["laptop 0.8"] and "image" not in sc[0]
    assert sc[0]["n"] == 1
    import urllib.request
    rq = urllib.request.Request(kiosk + "/api/scan_status", headers={"Origin": "http://127.0.0.1:8000"})
    assert urllib.request.urlopen(rq).headers["Access-Control-Allow-Origin"] == "http://127.0.0.1:8000"


def test_admin_toasts_script_is_served(kiosk):
    import urllib.request
    body = urllib.request.urlopen(kiosk + "/admin_toasts.js").read().decode()
    assert "Room released" in body and "Photo sent to server" in body


def test_release_only_mode_ignores_the_empty_minutes_gate(tmp_path, monkeypatch, campus):
    (tmp_path / "PHOTO_ON_RELEASE_ONLY").write_text("")
    srv, base = make(tmp_path, monkeypatch, campus[0], LAPTOP)
    try:
        time.sleep(1.2)
        state(base, "empty", "open")
        assert confirm_id(base) == 0                       # room empty long enough: no picture in this mode
        release(campus[1])
        assert wait(lambda: confirm_id(base) == 1)         # booking released: picture
    finally:
        srv.shutdown()


def test_more_everyday_items_are_watched(tmp_path, monkeypatch, campus):
    names = ["bottle", "cup", "keyboard", "mouse", "remote", "scissors", "teddy_bear", "tie", "sports_ball"]
    dets = [Detection(n, 0.6, (i * 60, 10, i * 60 + 50, 80)) for i, n in enumerate(names)]
    srv, base = make(tmp_path, monkeypatch, campus[0], dets)
    try:
        st, r = scan(base)
        assert sorted(i["detector"] for i in r["items"]) == sorted(names)[:len(r["items"])] or len(r["items"]) == min(len(names), K.BL.MAX_ITEMS)
        assert all(i["label"] for i in r["items"])
    finally:
        srv.shutdown()


def test_real_detector_finds_the_ball_on_the_chair_with_the_bigger_model(tmp_path, monkeypatch, campus):
    """Real YOLOv8s, no fake: a real webcam photo (basketball on an office chair, no person). YOLOv8n finds nothing in it."""
    import numpy as np
    monkeypatch.setenv("KIOSK_GUARD_PIN", "2468"); monkeypatch.setenv("CAMPUS_URL", campus[0]); monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    srv = K.make_server(str(tmp_path), port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "testdata", "live", "ball_on_chair.jpg")
        ok, buf = cv2.imencode(".jpg", cv2.imread(p))
        st, r = call(base, "/api/auto_scan", {"room": "K1.07", "image": "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode(), "source": "webcam_sim"})
        assert r["status"] == "flagged" and r["items"][0]["detector"] == "sports_ball" and r["items"][0]["confidence"] >= 0.9
    finally:
        srv.shutdown()


def test_real_detector_finds_the_ball_on_the_chair_with_the_bigger_model_large_close(tmp_path, monkeypatch, campus):
    """Real YOLOv8s, no fake: a real webcam photo (basketball on an office chair, no person). YOLOv8n finds nothing in it."""
    import numpy as np
    monkeypatch.setenv("KIOSK_GUARD_PIN", "2468"); monkeypatch.setenv("CAMPUS_URL", campus[0]); monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    srv = K.make_server(str(tmp_path), port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "testdata", "live", "ball_large_close.jpg")
        ok, buf = cv2.imencode(".jpg", cv2.imread(p))
        st, r = call(base, "/api/auto_scan", {"room": "K1.07", "image": "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode(), "source": "webcam_sim"})
        assert r["status"] == "flagged" and r["items"][0]["detector"] == "sports_ball" and r["items"][0]["confidence"] >= 0.9
    finally:
        srv.shutdown()


def test_room_states_has_a_boot_id_so_a_bridge_notices_a_restart(kiosk):
    a = call(kiosk, "/api/room_states")[1]
    assert a["boot"] and a["boot"] == call(kiosk, "/api/room_states")[1]["boot"]


def test_bridge_script_is_served(kiosk):
    import urllib.request
    assert "boot" in urllib.request.urlopen(kiosk + "/velxio_bridge.js").read().decode()


def test_picture_waits_until_the_released_mail_is_sent(kiosk, campus):
    import datetime
    time.sleep(1.2)
    campus[1]["mail"] = {"subject": "Your booking of Z.1.09 was released", "status": "sending",
                         "ts": datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")}
    release(campus[1])
    time.sleep(1.5)
    assert confirm_id(kiosk) == 0                      # mail still going out: no picture yet
    campus[1]["mail"]["status"] = "sent"
    assert wait(lambda: confirm_id(kiosk) == 1)        # mail sent: picture now


def test_weak_bag_guess_is_ignored_but_a_sure_one_counts(tmp_path, monkeypatch, campus):
    srv, base = make(tmp_path, monkeypatch, campus[0], [Detection("handbag", 0.48, (10, 10, 200, 200))])
    srv2, base2 = make(tmp_path / "b", monkeypatch, campus[0], [Detection("backpack", 0.72, (10, 10, 200, 200))]) if (tmp_path / "b").mkdir() is None else (None, None)
    try:
        assert scan(base)[1]["status"] == "no_item"
        assert scan(base2)[1]["items"][0]["label"] == "bag"
    finally:
        srv.shutdown(); srv2.shutdown()


def test_reset_demo_clears_items_crops_and_scan_log_but_only_from_this_machine(tmp_path, monkeypatch, campus):
    srv, base = make(tmp_path, monkeypatch, campus[0], LAPTOP)
    try:
        assert scan(base)[1]["status"] == "flagged"
        assert os.listdir(tmp_path / "crops") and (tmp_path / "items.jsonl").read_text().strip()
        os.makedirs(tmp_path / "test_photos", exist_ok=True); (tmp_path / "test_photos" / "x.jpg").write_bytes(b"x")
        st, r = call(base, "/api/reset_demo", {"confirm": True})
        assert st == 200 and r["ok"]
        assert os.listdir(tmp_path / "crops") == [] and os.listdir(tmp_path / "test_photos") == []
        assert (tmp_path / "items.jsonl").read_text().strip() == ""
        assert call(base, "/api/scan_status")[1]["scans"] == []
        assert call(base, "/api/reset_demo", {})[0] == 400      # needs confirm
    finally:
        srv.shutdown()

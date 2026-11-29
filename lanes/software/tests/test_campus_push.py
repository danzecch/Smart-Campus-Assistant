"""Hook D2: an item the guard publishes is sent to the booking website (campus_app POST /api/lost-items),
so the person who booked the room last gets an email. Dismissed alerts are never sent. Off without CAMPUS_URL."""
import email.parser
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import kiosk_server as K
from test_guard import call, flag, login, jpeg, url


@pytest.fixture
def campus():
    got = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            msg = email.parser.BytesParser().parsebytes(
                b"Content-Type: " + self.headers["Content-Type"].encode() + b"\r\n\r\n" + body)
            parts = {p.get_param("name", header="content-disposition"): p for p in msg.get_payload()}
            got.append((self.path, parts))
            self.send_response(200); self.end_headers(); self.wfile.write(b"{}")

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", got
    srv.shutdown()


@pytest.fixture
def kiosk(tmp_path, monkeypatch, campus):
    monkeypatch.setenv("KIOSK_GUARD_PIN", "2468")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("CAMPUS_URL", campus[0])
    monkeypatch.setenv("CAMPUS_ROOM_MAP", "K1.07=z-1-09")
    srv = K.make_server(str(tmp_path), port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def wait(got, n, s=3.0):
    end = time.time() + s
    while len(got) < n and time.time() < end:
        time.sleep(0.05)
    return got


def test_published_item_goes_to_campus_with_mapped_room(kiosk, campus):
    flag(kiosk, "brd-9")
    t = login(kiosk)[1]["token"]
    assert call(kiosk, "/api/guard/publish", {"object_id": "brd-9", "label": "bag"}, t)[0] == 200
    path, parts = wait(campus[1], 1)[0]
    assert path == "/api/lost-items"
    assert parts["room"].get_payload() == "z-1-09" and parts["label"].get_payload() == "bag"
    assert parts["image"].get_payload(decode=True)[:2] == b"\xff\xd8"


def test_dismissed_and_pending_items_are_not_sent(kiosk, campus):
    flag(kiosk, "a"), flag(kiosk, "b")
    t = login(kiosk)[1]["token"]
    call(kiosk, "/api/guard/dismiss", {"object_id": "a"}, t)
    time.sleep(0.5)
    assert campus[1] == []


def test_guard_photo_is_sent_instead_of_the_crop(kiosk, campus):
    flag(kiosk, "c")
    t = login(kiosk)[1]["token"]
    call(kiosk, "/api/guard/publish", {"object_id": "c", "image": url(jpeg())}, t)
    assert wait(campus[1], 1)[0][1]["image"].get_payload(decode=True)[:2] == b"\xff\xd8"


def test_off_without_campus_url(tmp_path, monkeypatch, campus):
    monkeypatch.setenv("KIOSK_GUARD_PIN", "2468")
    monkeypatch.delenv("CAMPUS_URL", raising=False)
    srv = K.make_server(str(tmp_path), port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    flag(base, "d")
    t = login(base)[1]["token"]
    call(base, "/api/guard/publish", {"object_id": "d"}, t)
    time.sleep(0.5)
    srv.shutdown()
    assert campus[1] == []


def test_campus_url_can_come_from_the_tools_file(tmp_path, monkeypatch, campus):
    """No terminal needed on the Mac: use_campus_site.command writes .tools/campus_url, the kiosk reads it."""
    (tmp_path / ".tools").mkdir()
    (tmp_path / ".tools" / "campus_url").write_text(campus[0] + "\n")
    monkeypatch.setattr(K, "CAMPUS_URL_FILE", str(tmp_path / ".tools" / "campus_url"))
    monkeypatch.setenv("KIOSK_GUARD_PIN", "2468")
    monkeypatch.delenv("CAMPUS_URL", raising=False)
    monkeypatch.delenv("CAMPUS_ROOM_MAP", raising=False)
    srv = K.make_server(str(tmp_path / "data"), port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    flag(base, "f1")
    t = login(base)[1]["token"]
    call(base, "/api/guard/publish", {"object_id": "f1", "label": "bag"}, t)
    got = wait(campus[1], 1)
    srv.shutdown()
    assert got[0][1]["room"].get_payload() == "z-1-09"      # default demo map K1.07 -> z-1-09

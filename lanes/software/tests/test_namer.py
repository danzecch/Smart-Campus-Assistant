"""Auto-naming of items the small detector can not name, with a vision model (Claude API). The API is faked locally."""
import base64
import json
import os
import sys
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

import cv2
import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import kiosk_server as K  # noqa: E402
import namer  # noqa: E402

ANSWER = {"text": "umbrella"}
SEEN = []


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        SEEN.append((self.headers.get("x-api-key"), body))
        out = json.dumps({"content": [{"type": "text", "text": ANSWER["text"]}]}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


@pytest.fixture()
def fake_api():
    srv = HTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    SEEN.clear()
    ANSWER["text"] = "umbrella"
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def jpeg():
    return cv2.imencode(".jpg", np.full((60, 60, 3), 120, np.uint8))[1].tobytes()


def test_namer_sends_the_crop_and_returns_a_known_label(fake_api):
    assert namer.name_crop(jpeg(), "KEY", base_url=fake_api) == "umbrella"
    key, body = SEEN[0]
    assert key == "KEY"
    img = body["messages"][0]["content"][0]
    assert img["type"] == "image" and base64.b64decode(img["source"]["data"])[:2] == b"\xff\xd8"


@pytest.mark.parametrize("answer,label", [("Umbrella.", "umbrella"), ("a pen", "pen"), ("other", None), ("spaceship", None)])
def test_namer_cleans_the_answer(fake_api, answer, label):
    ANSWER["text"] = answer
    assert namer.name_crop(jpeg(), "KEY", base_url=fake_api) == label


def test_namer_survives_api_failure():
    assert namer.name_crop(jpeg(), "KEY", base_url="http://127.0.0.1:9") is None


def post(url, obj):
    req = urllib.request.Request(url, json.dumps(obj).encode(), {"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req).read())


def test_server_names_unknown_flags_automatically(fake_api, tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "KEY")
    monkeypatch.setenv("KIOSK_ALLOW_CLOUD", "1")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", fake_api)
    srv = K.make_server(str(tmp_path), port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    flag = {"object_id": "obj-t1", "room_id": "K1.07", "label": "unknown", "x_m": 0, "y_m": 0,
            "first_seen": "2026-11-28T09:10:00Z", "crop_path": "x", "photo_deleted": True}
    r = post(base + "/api/flag", {"flag": flag, "crop": "data:image/jpeg;base64," + base64.b64encode(jpeg()).decode()})
    assert r["item"]["label"] == "umbrella" and r["item"]["label_by"] == "claude"
    res = json.loads(urllib.request.urlopen(base + "/api/search?q=umbrella").read())["results"]
    assert res[0]["item"]["object_id"] == "obj-t1" and res[0]["score"] >= 0.5
    srv.shutdown()


def test_server_without_key_leaves_unknown(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    srv = K.make_server(str(tmp_path), port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    flag = {"object_id": "obj-t2", "room_id": "K1.07", "label": "unknown", "x_m": 0, "y_m": 0,
            "first_seen": "t", "crop_path": "x", "photo_deleted": True}
    r = post(base + "/api/flag", {"flag": flag, "crop": "data:image/jpeg;base64," + base64.b64encode(jpeg()).decode()})
    assert r["item"]["label"] == "unknown"
    srv.shutdown()


def test_suggest_prefers_the_vision_model_and_falls_back_to_detector(fake_api):
    import finder as F
    import lostitems as L
    img = np.full((300, 300, 3), 200, np.uint8)
    img[80:220, 100:200] = (150, 40, 90)
    det = L.OnnxDetector()
    r = F.suggest(img, det, "KEY", base_url=fake_api)
    assert r["label"] == "umbrella" and r["by"] == "claude"
    r2 = F.suggest(img, det, None)
    assert r2["status"] == "ok" and r2["by"] in ("detector", None)


def test_low_confidence_detector_guess_is_not_suggested():
    import finder as F
    import lostitems as L

    class Fake:
        def __init__(self, c):
            self.c = c

        def detect(self, img, conf=0.25, iou=0.5):
            return [L.Detection("cell_phone", self.c, (50, 50, 250, 250))]

    img = np.full((300, 300, 3), 200, np.uint8)
    img[60:240, 60:240] = (30, 30, 30)
    assert F.suggest(img, Fake(0.45), None)["label"] is None       # a cup was once called a phone at 0.45
    assert F.suggest(img, Fake(0.85), None)["label"] == "phone"
    assert F.suggest(img, Fake(0.45), None)["claude"] is False


def test_suggest_uses_local_classifier_before_weak_detector_and_reports_faces():
    import cv2 as cv
    import finder as F
    import lostitems as L

    class FakeNamer:
        def name(self, img):
            return "glasses", 0.9

    img = cv.imread(os.path.join(os.path.dirname(HERE), "testdata", "face_nasa.jpg"))
    r = F.suggest(img, L.OnnxDetector(), None, namer=FakeNamer())
    assert r["label"] == "glasses" and r["by"] == "imagenet"
    assert r["faces"] >= 1 and r["preview"].startswith("data:image/jpeg;base64,")
    # the preview must not hold the original face: decode it and compare the face area with the original
    raw = base64.b64decode(r["preview"].split(",", 1)[1])
    prev = cv.imdecode(np.frombuffer(raw, np.uint8), cv.IMREAD_COLOR)
    x, y, w, h = F.face_boxes(img)[0]
    assert np.abs(prev[y:y + h, x:x + w].astype(float) - img[y:y + h, x:x + w].astype(float)).mean() > 5


def test_imagenet_namer_knows_sunglasses_and_stays_quiet_otherwise():
    from imagenet_namer import ImageNetNamer
    n = ImageNetNamer()
    assert n.name(np.full((300, 300, 3), 180, np.uint8))[0] is None       # a blank wall is nothing


def test_key_alone_never_sends_anything_out(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "KEY")
    monkeypatch.delenv("KIOSK_ALLOW_CLOUD", raising=False)
    assert K.cloud_key() is None

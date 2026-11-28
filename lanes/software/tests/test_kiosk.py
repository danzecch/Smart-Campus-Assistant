"""Kiosk server: real HTTP calls against a seeded catalog."""
import base64
import json
import os
import sys
import threading
import urllib.request

import cv2
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import kiosk_server as K  # noqa: E402
import seed  # noqa: E402
from test_finder import M, DATA, kiosk_photo  # noqa: E402


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    root = str(tmp_path_factory.mktemp("kiosk"))
    seed.seed(root)
    srv = K.make_server(root, port=0)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def get(url):
    with urllib.request.urlopen(url) as r:
        return r.status, r.headers.get("Content-Type"), r.read()


def post(url, obj):
    req = urllib.request.Request(url, json.dumps(obj).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def data_url(img):
    ok, buf = cv2.imencode(".jpg", img)
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode()


def test_page_is_served(base):
    st, ct, body = get(base + "/")
    assert st == 200 and "text/html" in ct and b"I lost something" in body


def test_seeded_catalog_is_only_the_office_photos(base):
    _, _, body = get(base + "/api/items")
    items = json.loads(body)["items"]
    assert len(items) >= 2 and all(i["color"] and i["status"] == "found" and i["via"] == "room_camera" for i in items)
    assert not any(i["object_id"].startswith("fnd-seed") for i in items)


def test_search_umbrella_finds_the_unnamed_umbrella(base):
    res = json.loads(get(base + "/api/search?q=umbrella")[2])["results"]
    assert res, "an item the camera could not name must still be listed"
    top = res[0]["item"]
    assert top["label"] == "unknown"
    st, r = post(base + "/api/label", {"object_id": top["object_id"], "label": "umbrella"})
    assert st == 200
    res = json.loads(get(base + "/api/search?q=purple+umbrella")[2])["results"]
    assert res[0]["item"]["object_id"] == top["object_id"] and res[0]["score"] >= 0.55
    assert post(base + "/api/label", {"object_id": top["object_id"], "label": "spaceship"})[0] == 400


def test_search_by_description(base):
    res = json.loads(get(base + "/api/search?q=black+cup")[2])["results"]
    assert res and res[0]["item"]["label"] == "cup"


def test_crop_image_is_served(base):
    _, _, body = get(base + "/api/items")
    crop = json.loads(body)["items"][0]["crop_path"]
    st, ct, img = get(base + "/" + crop)
    assert st == 200 and ct == "image/jpeg" and img[:2] == b"\xff\xd8"


def test_found_flow_then_search_then_claim(base):
    s = next(s for s in M["scenes"] if s["tag"] == "bottle_1")  # the intake path is tested with test photos
    st, r = post(base + "/api/found", {"image": data_url(kiosk_photo(s)), "category": "bottle",
                                       "note": "has a sticker", "room": "K2.11"})
    assert st == 200 and r["status"] == "stored"
    oid = r["item"]["object_id"]
    _, _, body = get(base + "/api/search?q=" + urllib.request.quote("bottle sticker"))
    assert json.loads(body)["results"][0]["item"]["object_id"] == oid
    st, c = post(base + "/api/claim", {"object_id": oid, "name": "Anna"})
    assert st == 200 and len(c["pickup_code"]) == 6
    st, c2 = post(base + "/api/claim", {"object_id": oid, "name": "Bob"})
    assert st == 409
    _, _, body = get(base + "/api/search?q=bottle+sticker")
    assert oid not in [x["item"]["object_id"] for x in json.loads(body)["results"]]


def test_found_with_face_in_view_saves_crop_without_face(base):
    img = cv2.imread(os.path.join(DATA, "face_nasa.jpg"))
    st, r = post(base + "/api/found", {"image": data_url(img), "category": "glasses", "room": "K1.03"})
    assert st == 200 and r["status"] == "stored"
    import finder as F
    _, ct, raw = get(base + "/" + r["item"]["crop_path"])
    import numpy as np
    crop = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    from test_finder import flat_share
    assert all(flat_share(crop, b) > 0.8 for b in F.face_boxes(crop))


def test_bad_requests(base):
    assert post(base + "/api/found", {"image": "nope"})[0] == 400
    assert post(base + "/api/claim", {"object_id": "zzz", "name": "A"})[0] == 404
    with pytest.raises(urllib.error.HTTPError):
        get(base + "/crops/../../etc/passwd")


def test_suggest_names_item_and_saves_nothing(base):
    s = next(s for s in M["scenes"] if s["tag"] == "bottle_1")
    before = len(json.loads(get(base + "/api/items")[2])["items"])
    st, r = post(base + "/api/suggest", {"image": data_url(kiosk_photo(s))})
    assert st == 200 and r["status"] == "ok" and "label" in r
    assert len(json.loads(get(base + "/api/items")[2])["items"]) == before


def test_suggest_works_with_a_face_in_view(base):
    st, r = post(base + "/api/suggest", {"image": data_url(cv2.imread(os.path.join(DATA, "face_nasa.jpg")))})
    assert st == 200 and r["status"] == "ok"


def test_kiosk_page_has_camera_flip():
    html = open(os.path.join(os.path.dirname(__file__), "..", "kiosk.html")).read()
    assert 'id="flip"' in html and "facingMode" in html and '"user"' in html

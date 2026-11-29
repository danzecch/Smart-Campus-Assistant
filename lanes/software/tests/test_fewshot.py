"""The kiosk learns from every item a person saves: same item next time -> suggested by nearest neighbour."""
import base64
import json
import os
import sys
import threading
import urllib.request

import cv2
import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import finder as F  # noqa: E402
import fewshot as FS  # noqa: E402
import kiosk_server as K  # noqa: E402
import lostitems as L  # noqa: E402
from imagenet_namer import ImageNetNamer  # noqa: E402
from test_finder import M, kiosk_photo  # noqa: E402


def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def test_store_predicts_nearest_label(tmp_path):
    st = FS.ExampleStore(str(tmp_path))
    st.add("cup", unit([1, 0, 0]))
    st.add("bag", unit([0, 1, 0]))
    assert st.predict(unit([0.9, 0.1, 0]))[0] == "cup"
    assert st.predict(unit([0.1, 0.9, 0]))[0] == "bag"


def test_store_says_nothing_when_nothing_is_close(tmp_path):
    st = FS.ExampleStore(str(tmp_path))
    st.add("cup", unit([1, 0, 0]))
    assert st.predict(unit([0, 0, 1])) == (None, pytest.approx(0.0, abs=1e-6))
    assert FS.ExampleStore(str(tmp_path / "empty")).predict(unit([1, 0, 0]))[0] is None


def test_store_survives_restart_and_ignores_junk(tmp_path):
    FS.ExampleStore(str(tmp_path)).add("cup", unit([1, 0, 0]))
    with open(os.path.join(str(tmp_path), "examples.jsonl"), "a") as f:
        f.write("not json\n")
    assert FS.ExampleStore(str(tmp_path)).predict(unit([1, 0, 0]))[0] == "cup"


def test_ambiguous_neighbours_do_not_win(tmp_path):
    st = FS.ExampleStore(str(tmp_path))
    st.add("cup", unit([1, 0.2, 0]))
    st.add("bottle", unit([1, -0.2, 0]))
    assert st.predict(unit([1, 0, 0]))[0] is None     # equally close to two labels: ask the person


@pytest.fixture(scope="module")
def nm():
    return ImageNetNamer()


def test_embedding_is_stable_for_same_item(nm):
    s = next(s for s in M["scenes"] if s["tag"] == "bottle_1")
    a = nm.embed(kiosk_photo(s))
    b = nm.embed(cv2.convertScaleAbs(kiosk_photo(s), alpha=1.1, beta=8))   # a bit brighter
    assert a.shape == (1280,) and float(a @ b) > 0.9


def test_taught_item_is_suggested_next_time(nm, tmp_path):
    det = L.OnnxDetector()
    st = FS.ExampleStore(str(tmp_path))
    s = next(s for s in M["scenes"] if s["tag"] == "cup_0")
    before = F.suggest(kiosk_photo(s), det, None, namer=nm, examples=st)
    assert before["by"] != "taught"
    st.add("cup", nm.embed(F.blur_faces(kiosk_photo(s))))                    # a person saved it as "cup"
    shifted = cv2.warpAffine(kiosk_photo(s), np.float32([[1, 0, 9], [0, 1, 5]]), (640, 480), borderMode=cv2.BORDER_REPLICATE)
    after = F.suggest(shifted, det, None, namer=nm, examples=st)
    assert after["label"] == "cup" and after["by"] == "taught"


def test_server_learns_from_saved_items(tmp_path):
    srv = K.make_server(str(tmp_path), port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"

    def post(path, obj):
        req = urllib.request.Request(base + path, json.dumps(obj).encode(), {"Content-Type": "application/json"})
        return json.loads(urllib.request.urlopen(req).read())

    s = next(s for s in M["scenes"] if s["tag"] == "cup_1")
    ok, buf = cv2.imencode(".jpg", kiosk_photo(s))
    url = "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode()
    assert post("/api/suggest", {"image": url})["by"] != "taught"
    assert post("/api/found", {"image": url, "category": "cup", "room": "K1.03"})["status"] == "stored"
    r = post("/api/suggest", {"image": url})
    assert r["label"] == "cup" and r["by"] == "taught"
    srv.shutdown()
    # and it remembers after a restart
    srv2 = K.make_server(str(tmp_path), port=0)
    threading.Thread(target=srv2.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv2.server_address[1]}"
    assert post("/api/suggest", {"image": url})["by"] == "taught"
    srv2.shutdown()


def test_teach_cli_reads_class_folders(nm, tmp_path):
    import teach
    d = tmp_path / "photos" / "umbrella"
    d.mkdir(parents=True)
    s = next(s for s in M["scenes"] if s["tag"] == "umbrella_0")
    cv2.imwrite(str(d / "a.jpg"), kiosk_photo(s))
    n = teach.teach(str(tmp_path / "photos"), str(tmp_path / "data"), namer=nm)
    assert n == 1 and FS.ExampleStore(str(tmp_path / "data")).count() == 1

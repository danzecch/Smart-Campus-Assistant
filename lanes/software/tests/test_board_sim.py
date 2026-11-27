"""Board logic -> real site: items appear only after the 10 minute gate, person photos leave nothing."""
import json
import os
import sys
import threading
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "board"))
sys.path.insert(0, HERE)
import board_sim as S  # noqa: E402
import kiosk_server as K  # noqa: E402
from test_finder import M  # noqa: E402


def test_board_finds_new_item_in_most_fixed_camera_scenes(tmp_path):
    srv = K.make_server(str(tmp_path), port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    flagged, person_kept = 0, 0
    for s in M["scenes"] + M["person"]:
        sent = S.run_scene(url, s)
        first_flag = [t for t, k in sent if k == "object_flag"]
        assert all(t >= 600 for t in first_flag)          # never before the gate
        if s["tag"].startswith("person"):
            person_kept += len(first_flag)
        else:
            flagged += bool(first_flag)
    items = json.loads(urllib.request.urlopen(url + "/api/items").read())["items"]
    srv.shutdown()
    assert person_kept == 0
    assert flagged >= 7 and len(items) == flagged
    assert all(i["via"] == "room_camera" and i["photo_deleted"] for i in items)


def test_crops_from_the_board_are_named_locally(tmp_path):
    srv = K.make_server(str(tmp_path), port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    for s in M["scenes"]:
        S.run_scene(url, s)
    items = json.loads(urllib.request.urlopen(url + "/api/items").read())["items"]
    srv.shutdown()
    named = [i for i in items if i["label"] != "unknown"]       # named with no key, no network
    assert named and all(i["object_id"].startswith(i["label"]) for i in named)   # and never wrongly


def test_door_flow_stores_found_item_only_after_the_gate(tmp_path):
    srv = K.make_server(str(tmp_path), port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    cup = next(s for s in M["scenes"] if s["tag"] == "cup_0")
    person = M["person"][0]
    early = S.run_door(url, cup, press_at=300)
    assert early == "photo_refused"
    assert S.run_door(url, person, press_at=700) == "photo_discarded"
    assert S.run_door(url, cup, press_at=700) == "stored"
    items = json.loads(urllib.request.urlopen(url + "/api/items").read())["items"]
    srv.shutdown()
    assert len(items) == 1 and items[0]["room_id"] == "K1.07" and items[0]["photo_deleted"]

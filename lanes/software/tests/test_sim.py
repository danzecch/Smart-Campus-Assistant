"""Room simulator -> kiosk site: the camera only fires after 10 empty minutes, items then appear on the site."""
import json
import os
import sys
import threading
import urllib.request

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import kiosk_server as K  # noqa: E402
import room_sim as R  # noqa: E402


@pytest.fixture()
def base(tmp_path):
    srv = K.make_server(str(tmp_path), port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def get(u):
    return json.loads(urllib.request.urlopen(u).read())


def test_nothing_before_ten_empty_minutes(base):
    log = R.run(base, until_minute=9)          # people leave at minute 0, camera needs 10 empty minutes
    assert not any(e["event"] == "scan" for e in log)
    assert get(base + "/api/items")["items"] == []
    st = get(base + "/api/room_states")["rooms"]["K1.07"]
    assert st["state"] == "empty" and st["empty_minutes"] == 9 and st["camera"] == "locked"


def test_items_appear_after_ten_minutes(base):
    R.run(base)
    items = get(base + "/api/items")["items"]
    assert {i["label"] for i in items} >= {"cup", "unknown"}
    assert all(i["via"] == "room_camera" and i["photo_deleted"] and i["room_id"] == "K1.07" for i in items)
    st = get(base + "/api/room_states")["rooms"]["K1.07"]
    assert st["camera"] == "open"


def test_site_can_search_what_the_sim_found(base):
    R.run(base)
    res = get(base + "/api/search?q=black+bottle")["results"]
    assert res and res[0]["item"]["via"] == "room_camera"


def test_person_in_room_blocks_camera(base):
    log = R.run(base, person_returns_at=12)
    assert any(e["event"] == "locked" for e in log)       # person came back: camera shut again
    assert get(base + "/api/room_states")["rooms"]["K1.07"]["camera"] == "locked"


def test_flag_endpoint_rejects_garbage(base):
    req = urllib.request.Request(base + "/api/flag", b'{"flag":{}}', {"Content-Type": "application/json"})
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(req)
    assert e.value.code == 400


def test_second_run_does_not_duplicate_items(base):
    R.run(base)
    n = len(get(base + "/api/items")["items"])
    R.run(base)
    assert len(get(base + "/api/items")["items"]) == n

"""Hook D1: the CSI board's room decision is forwarded to the kiosk as a SPEC room_state.
Run: cd campus_app && ../.venv/bin/python -m pytest -q tests"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ["CAMPUS_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")

import pytest  # noqa: E402

import kiosk_link as K  # noqa: E402


@pytest.fixture
def sent(monkeypatch):
    out = []
    monkeypatch.setenv("KIOSK_URL", "http://kiosk.test:8080")
    monkeypatch.setenv("KIOSK_ROOM_MAP", "z-1-09=K1.07")
    monkeypatch.setattr(K, "_post", lambda url, msg: out.append((url, msg)))
    K.reset()
    return out


def test_off_without_kiosk_url(monkeypatch):
    out = []
    monkeypatch.delenv("KIOSK_URL", raising=False)
    monkeypatch.setattr(K, "_post", lambda url, msg: out.append(msg))
    K.reset()
    assert K.update("z-1-09", 0, 0.1, now=0) is None and out == []


def test_room_empties_then_camera_opens_after_10_minutes(sent):
    K.update("z-1-09", 1, 0.9, now=0)
    m = K.update("z-1-09", 0, 0.1, now=10)
    assert m["room_id"] == "K1.07" and m["state"] == "empty" and m["empty_minutes"] == 0
    assert m["camera"] == "locked" and m["wifi_vote"] == "empty" and m["radar_vote"] == "unavailable"
    assert m["source"] == "sim" and 0 <= m["confidence"] <= 1
    assert K.update("z-1-09", 0, 0.1, now=12) is None             # same state, same minute: nothing sent
    m = K.update("z-1-09", 0, 0.1, now=10 + 10 * 60)
    assert m["empty_minutes"] == 10 and m["camera"] == "open"
    assert sent[0][0] == "http://kiosk.test:8080/api/room_state"


def test_presence_locks_the_camera_and_resets_the_clock(sent):
    K.update("z-1-09", 0, 0.1, now=0)
    K.update("z-1-09", 0, 0.1, now=11 * 60)
    m = K.update("z-1-09", 1, 0.8, now=11 * 60 + 2)
    assert m["state"] == "occupied" and m["camera"] == "locked" and m["empty_minutes"] == 0
    assert K.update("z-1-09", 0, 0.1, now=12 * 60)["empty_minutes"] == 0


def test_unknown_board_state_sends_nothing(sent):
    assert K.update("z-1-09", None, None, now=0) is None and sent == []


def test_unmapped_room_keeps_its_id(sent):
    assert K.update("smartbox-1", 0, 0.2, now=0)["room_id"] == "smartbox-1"


def test_board_result_forwards_to_kiosk(sent):
    import db
    import logic
    db.init()
    logic.board_result("Z.1.09", {"occupied": 0, "p30": 0.1})
    assert sent and sent[-1][1]["room_id"] == "K1.07" and sent[-1][1]["state"] == "empty"

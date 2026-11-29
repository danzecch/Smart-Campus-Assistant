"""Reset demo: wipes bookings, lost items, emails, events and uploaded pictures, then seeds the calendar again."""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ["CAMPUS_DB"] = os.path.join(tempfile.mkdtemp(), "test_reset.db")

import db  # noqa: E402
import logic  # noqa: E402


def test_reset_clears_everything_and_reseeds(tmp_path):
    db.init(seed_demo=True)
    up = tmp_path / "uploads"; up.mkdir(); (up / "a.jpg").write_bytes(b"x"); (up / "b.jpg").write_bytes(b"y")
    db.x("INSERT INTO lost_items (room_id, ts, label, image) VALUES (?,?,?,?)", ("z-1-09", "2026-11-29T01:00:00", "ball", "a.jpg"))
    db.x("INSERT INTO emails (ts, to_addr, subject, body, kind, status) VALUES (?,?,?,?,?,?)", ("2026-11-29T01:00:00", "a@b.c", "s", "b", "lost", "sent"))
    db.log_event("z-1-09", "lost", "x")
    db.x("INSERT INTO bookings (room_id, title, name, email, start, end, source, token, created) VALUES (?,?,?,?,?,?,?,?,?)",
         ("z-1-09", "my test", "T", "t@t.t", "2026-11-29T05:00", "2026-11-29T06:00", "web", "tok", "2026-11-29T01:00:00"))
    out = logic.reset_demo(str(up))
    assert os.listdir(up) == []
    assert db.q("SELECT COUNT(*) c FROM lost_items", one=True)["c"] == 0
    assert db.q("SELECT COUNT(*) c FROM emails", one=True)["c"] == 0
    assert db.q("SELECT COUNT(*) c FROM events WHERE kind='lost'", one=True)["c"] == 0
    assert not db.q("SELECT 1 FROM bookings WHERE title='my test'")
    assert db.q("SELECT COUNT(*) c FROM bookings WHERE source='demo'", one=True)["c"] >= 9    # the pre-booked calendar is back
    assert out["uploads_removed"] == 2

"""The lost-item mail must not name the detected item (detection is not reliable enough to say it)."""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ["CAMPUS_DB"] = os.path.join(tempfile.mkdtemp(), "test_lost.db")

import logic  # noqa: E402


def test_mail_does_not_name_the_item(monkeypatch):
    sent = []
    monkeypatch.setattr(logic.mailer, "send", lambda to, subj, body, **kw: sent.append((to, subj, body, kw)))
    monkeypatch.setattr(logic, "last_booking_before", lambda r, ts: {"id": 1, "email": "a@b.test", "name": "Ann",
                                                                   "title": "Study", "start": "2026-11-29T10:00",
                                                                   "end": "2026-11-29T10:30"})
    monkeypatch.setattr(logic, "fmt_range", lambda b: "10:00-10:30")
    monkeypatch.setattr(logic, "room", lambda r: {"name": "Room 1"})
    logic.add_lost_item("z-1-09", "x.jpg", label="umbrella", confidence=0.9)
    assert len(sent) == 1
    to, subj, body, kw = sent[0]
    assert "umbrella" not in body and "umbrella" not in subj
    assert "photo is attached" in body and kw["attachment"] == "x.jpg"

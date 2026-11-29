"""Admin page is trimmed for the demo: no language switch, no test-email box, no small explainer texts."""
import os

S = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "static")
read = lambda n: open(os.path.join(S, n), encoding="utf-8").read()


def test_no_language_button():
    assert "langBtn" not in read("common.js")


def test_admin_has_no_test_email_or_explainers():
    a = read("admin.html")
    for gone in ("Send a test email", "mailForm", "CSI replay:", "The board's readings", "magnitude"):
        assert gone not in a, gone


def test_scenario_buttons_are_short():
    a = read("admin.html")
    assert "1 person</button>" in a and "Empty room</button>" in a

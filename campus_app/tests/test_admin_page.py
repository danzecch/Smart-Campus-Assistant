"""Admin page is trimmed for the demo: no language switch, no test-email box, no small explainer texts."""
import os

S = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "static")
read = lambda n: open(os.path.join(S, n), encoding="utf-8").read()


def test_no_language_button():
    assert "langBtn" not in read("common.js")


def test_admin_has_no_test_email_or_explainers():
    a = read("admin.html")
    for gone in ("Send a test email", "mailForm", "streamed to the board", "The board's readings", "magnitude"):
        assert gone not in a, gone


def test_scenario_control_is_the_3d_room_simulator():
    a = read("admin.html")
    assert '<iframe id="sim"' in a and "/static/sim.html?embed=1" in a
    assert 'class="roomsketch"' not in a
    assert 'sim: "set"' in a and 'm.sim !== "people"' in a and "scen(k +" in a   # simulator <-> replay scenario


def test_simulator_page_is_served_and_reports_people():
    s = read("sim.html")
    assert "requestAnimationFrame" in s and 'sim: "people"' in s and 'd.sim !== "set"' in s
    assert "<script src=" not in s


def test_admin_has_reset_button_with_confirmation():
    a = read("admin.html")
    assert 'id="resetBtn"' in a and "/api/admin/reset" in a and "confirm(" in a


def test_door_display_lists_only_the_last_three_changes():
    d = read("display.html")
    assert ".slice(0, 3)" in d and "Latest changes" in d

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


def test_scenario_buttons_are_room_sketches_not_text():
    a = read("admin.html")
    assert a.count('class="roomsketch"') == 2 and 'aria-label="1 person"' in a and 'aria-label="Empty room"' in a
    assert 'class="person"' in a and a.count('class="person"') == 1   # only the occupied sketch has a person


def test_sketches_have_captions():
    a = read("admin.html")
    assert "CSI replay: 1 person" in a and "CSI replay: no person" in a


def test_sketches_show_wifi_waves_and_a_reflection_only_with_a_person():
    a = read("admin.html")
    assert a.count('class="wifi"') == 2 and a.count('class="reflect"') == 1


def test_waves_are_animated():
    a = read("admin.html")
    assert "@keyframes" in a and ".wifi path" in a and ".reflect path" in a


def test_admin_has_reset_button_with_confirmation():
    a = read("admin.html")
    assert 'id="resetBtn"' in a and "/api/admin/reset" in a and "confirm(" in a


def test_door_display_lists_only_the_last_three_changes():
    d = read("display.html")
    assert ".slice(0, 3)" in d and "Latest changes" in d

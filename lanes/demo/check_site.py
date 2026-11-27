"""Demo lane checks. 1) data follows the SPEC contracts. 2) the page runs the three demo beats in a real browser.
Exit 0 = pass. The browser part is skipped (with a warning) if playwright or Chrome is missing."""
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_site  # noqa: E402

fails = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


# ---------- 1. contracts (SPEC.md)
LABELS = {"bag", "bottle", "laptop", "cup", "phone", "book", "umbrella", "jacket", "unknown"}
for r in build_site.ROOMS:
    s = r["state"]
    check(set(s) == {"room_id", "state", "wifi_vote", "radar_vote", "confidence", "empty_minutes"}, f"room_state fields {r['id']}")
    check(s["state"] in ("occupied", "empty") and s["wifi_vote"] in ("occupied", "empty", "unavailable") and 0 <= s["confidence"] <= 1, f"room_state values {r['id']}")
    # the SPEC rule: empty only when every available sensor agrees
    votes = {s["wifi_vote"], s["radar_vote"]} - {"unavailable"}
    check((s["state"] == "empty") == (votes == {"empty"}), f"two-sensor rule {r['id']}")
for b in build_site.BOOKINGS:
    check(set(b) == {"room_id", "start", "end", "booked_by"} and re.fullmatch(r"[0-9a-f]{4}", b["booked_by"]), f"booking {b['room_id']} {b['start']} anonymous")
fl = build_site.flags()
check(len(fl) >= 3, "at least 3 object_flags")
for f in fl:
    want = {"object_id", "room_id", "label", "x_m", "y_m", "first_seen", "crop_path", "photo_deleted", "crop_data"}
    check(set(f) == want and f["label"] in LABELS and f["photo_deleted"] is True, f"object_flag {f['object_id']} follows contract and photo deleted")
ghost = [r for r in build_site.ROOMS if r["state"]["state"] == "empty" and r["state"]["empty_minutes"] >= 15 and any(b["room_id"] == r["id"] for b in build_site.BOOKINGS)]
check(any(r["id"] == "K1.07" for r in ghost), "demo has the K1.07 ghost booking")

# ---------- 2. browser
build_site.main()
try:
    from playwright.sync_api import sync_playwright
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    assert chrome
except Exception:
    print("WARN browser checks skipped (playwright or Chrome missing)")
    sys.exit(1 if fails else 0)

URL = "file://" + os.path.join(HERE, "dist", "index.html")
with sync_playwright() as p:
    br = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
    ctx = br.new_context(viewport={"width": 1280, "height": 900})
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.goto(URL)
    pg.wait_for_timeout(400)
    check(pg.inner_text("#clock").endswith("14:22"), "demo clock shows 14:22")
    check(pg.locator("#v-rooms .card[data-room]").count() == 6, "six rooms listed")
    check("Ghost booking" in pg.inner_text("[data-room='K1.07']"), "K1.07 shows Ghost booking")
    # beat 1
    pg.click("nav button[data-v=assistant]"); pg.click("#b1"); pg.wait_for_timeout(500)
    t = pg.inner_text("#log")
    check("Free to use" in t and "22 min" in t and "no movement" in t and "nobody breathing" in t, "beat 1 answers: booked but empty, free to use")
    # beat 2
    pg.click("#b2"); pg.wait_for_timeout(400)
    sc = pg.locator("#log .scene")
    check(sc.count() == 3, "beat 2 shows three scenes")
    txt = [sc.nth(i).inner_text() for i in range(3)]
    check("Wi-Fi: empty" in txt[1] and "Radar: occupied" in txt[1] and "Occupied" in txt[1], "still person: Wi-Fi empty, radar occupied, room occupied")
    check("Empty" in txt[2] and "Radar: empty" in txt[2], "empty room: both empty")
    # beat 3
    pg.click("#b3"); pg.wait_for_timeout(500)
    t = pg.inner_text("#log")
    check("room K1.07" in t and "unrecognised" in t.lower(), "beat 3 finds the K1.07 object and admits it is unrecognised")
    # release ghost booking via assistant action then rooms view
    pg.click("nav button[data-v=rooms]"); pg.click("[data-room='K1.07'] [data-a=release]"); pg.wait_for_timeout(200)
    check("Free" in pg.inner_text("[data-room='K1.07'] .pill"), "released ghost booking turns K1.07 free")
    # booking conflict and success
    pg.click("#newbook"); pg.select_option("#b-room", "K1.03"); pg.fill("#b-name", "Mia"); pg.click("#b-ok")
    check("already booked" in pg.inner_text("#b-err"), "booking clash is refused")
    pg.select_option("#b-room", "K1.05"); pg.click("#b-ok"); pg.wait_for_timeout(300)
    check(pg.locator("[data-room='K1.05'] .tl i").count() == 2, "new booking appears on K1.05 timeline")
    # lost and found
    pg.click("nav button[data-v=lost]"); pg.fill("#q", "yellow bag"); pg.click("#qgo"); pg.wait_for_timeout(400)
    cards = pg.locator("#v-lost .item.match")
    check(cards.count() >= 1 and "K1.07" in cards.first.inner_text(), "search 'yellow bag' matches the K1.07 item first")
    pg.fill("#q", "bottle"); pg.click("#qgo"); pg.wait_for_timeout(200)
    check("K1.03" in pg.locator("#v-lost .item.match").first.inner_text(), "search 'bottle' matches K1.03")
    pg.locator("#v-lost .item.match [data-a=mine]").first.click()
    check(re.search(r"Pick-up code \d{4}", pg.inner_text("#dlg")) is not None, "claiming gives a 4-digit pick-up code")
    pg.click("#c-ok"); pg.wait_for_timeout(200)
    check(pg.locator("#v-lost .item").filter(has_text="K1.03").count() == 0, "claimed item disappears")
    # map
    pg.click("nav button[data-v=map]"); pg.wait_for_timeout(900)
    px = pg.evaluate("""() => { const c = document.getElementById('map'); const g = c.getContext('2d'); const d = g.getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 0; i < d.length; i += 4 * 97) if (d[i] > 60 || d[i+2] > 60) n++; return n; }""")
    check(px > 200, "3D map canvas is drawn")
    check(pg.locator("#mapcard .item").count() == 1, "map shows the selected item card")
    check(errs == [], "no console or page errors " + str(errs[:2]))
    # phone width
    pg2 = br.new_context(viewport={"width": 390, "height": 800}).new_page(); pg2.goto(URL); pg2.wait_for_timeout(300)
    check(pg2.evaluate("document.documentElement.scrollWidth <= 392"), "no sideways scroll on a phone")
    br.close()
sys.exit(1 if fails else 0)

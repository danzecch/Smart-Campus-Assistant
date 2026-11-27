"""Real-browser check of the kiosk (Playwright + system Chrome). Run: python3 check_kiosk.py"""
import json, os, sys, tempfile, threading
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "tests"))
import cv2, kiosk_server as K, seed
from test_finder import M, kiosk_photo

root = tempfile.mkdtemp(); seed.seed(root)
srv = K.make_server(root, 0); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_address[1]}/"
s = next(x for x in M["scenes"] if x["tag"] == "umbrella_1"); cv2.imwrite(os.path.join(root, "up.jpg"), kiosk_photo(s))
ok = []
def chk(name, cond): ok.append(bool(cond)); print(("PASS " if cond else "FAIL ") + name)
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"]); pg = b.new_page(viewport={"width": 1100, "height": 900})
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("dialog", lambda d: d.accept("Anna"))
    pg.goto(url); pg.fill("#q", "umbrella"); pg.click("#go"); pg.wait_for_selector("#res .it")
    chk("umbrella search lists the unnamed office umbrella", pg.locator("#res .it").count() >= 1)
    chk("shows why it matched", "could not name" in pg.inner_text("#res"))
    pg.fill("#q", "schwarze Tasse"); pg.click("#go"); pg.wait_for_timeout(300)
    chk("German query works", "cup" in pg.inner_text("#res"))
    pg.screenshot(path="/tmp/kiosk_lost.png")
    pg.click("#res .claim"); pg.wait_for_selector(".code")
    chk("claim shows 6 digit code", len(pg.inner_text(".code").strip()) == 6)
    pg.click("#tf"); pg.set_input_files("#file", os.path.join(root, "up.jpg")); pg.wait_for_selector("#save:not(.hide)")
    pg.wait_for_function("!document.getElementById('fmsg').innerText.includes('Looking')")
    chk("photo gets an automatic suggestion message", any(t in pg.inner_text("#fmsg") for t in ("Looks like", "Not sure")))
    pg.click("#fcat button:text('umbrella')"); pg.fill("#note", "red handle"); pg.click("#save"); pg.wait_for_selector("#fmsg .ok")
    chk("found item saved", "Saved" in pg.inner_text("#fmsg"))
    pg.screenshot(path="/tmp/kiosk_found.png")
    pg.click("#retake") if pg.locator("#retake:not(.hide)").count() else None
    pg.set_input_files("#file", os.path.join(HERE, "testdata", "face_nasa.jpg"))
    pg.wait_for_function("document.getElementById('fmsg').innerText.includes('found and hidden')", timeout=15000)
    chk("page says a face was found and hidden", "found and hidden" in pg.inner_text("#fmsg"))
    pg.click("#tl"); pg.fill("#q", "umbrella red handle"); pg.click("#go")
    try: pg.wait_for_function("document.getElementById('res').innerText.includes('red handle')", timeout=5000)
    except Exception: pass
    chk("new item findable by its note", "red handle" in pg.inner_text("#res"))
    chk("no page errors", not errs)
    b.close()
print(f"{sum(ok)} of {len(ok)} checks pass"); sys.exit(0 if all(ok) else 1)

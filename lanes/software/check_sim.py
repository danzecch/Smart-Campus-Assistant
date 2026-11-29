"""Real-browser end to end: open the kiosk, run the room simulator, watch the site fill. Run: python3 check_sim.py"""
import os, sys, tempfile, threading
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import kiosk_server as K, room_sim as R
srv = K.make_server(tempfile.mkdtemp(), 0); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_address[1]}"; ok = []
def chk(n, c): ok.append(bool(c)); print(("PASS " if c else "FAIL ") + n)
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"]); pg = b.new_page(viewport={"width": 1100, "height": 1000})
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(url)
    t = threading.Thread(target=R.run, args=(url,), kwargs={"speed": 0.4}); t.start()
    pg.wait_for_selector("#rs b.warn", timeout=20000); chk("camera shown locked while room is occupied/early", True)
    pg.screenshot(path="/tmp/sim_locked.png")
    pg.wait_for_selector("#rs b.ok", timeout=30000); chk("camera shown open after 10 empty minutes", True)
    pg.wait_for_selector("#feed .it", timeout=30000); chk("found item appears on the site", pg.locator("#feed .it").count() >= 1)
    t.join(); pg.wait_for_timeout(2500); pg.screenshot(path="/tmp/sim_done.png")
    chk("two or more items from room cameras", pg.locator("#feed .it").count() >= 2)
    chk("shows NEW badge or room camera tag", "room camera" in pg.inner_text("#feed"))
    chk("no page errors", not errs); b.close()
print(f"{sum(ok)} of {len(ok)} pass"); sys.exit(0 if all(ok) else 1)

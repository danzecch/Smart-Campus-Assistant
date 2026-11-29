"""Kiosk server: one small stdlib HTTP server, no extra dependencies.

  GET  /                 the kiosk page (kiosk.html)
  GET  /api/items        all found items (not claimed)
  GET  /api/search?q=..  "I lost something": ranked list for a description (&room=, &lost_on=)
  GET  /crops/<id>.jpg   item crop
  POST /api/found        {image: dataURL, category?, note?, room}  "I found something" (camera photo)
  GET  /phone            a phone as test camera: before photo, after photo
  GET  /api/guard/items  (guard) stored list or ?view=history; POST /api/guard/handover, /api/guard/remove
  GET  /guard            phone page for the guard (PIN login, alerts, confirm, publish)
  POST /api/claim        {object_id, name} -> {pickup_code}

Run:  python3 kiosk_server.py [port]      then open http://localhost:8080
"""
import base64
import datetime as dt
import secrets
import time
import json
import re
import os
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import finder as F  # noqa: E402
import namer  # noqa: E402
from imagenet_namer import ImageNetNamer  # noqa: E402
from fewshot import ExampleStore  # noqa: E402
import lostitems as L  # noqa: E402
sys.path.insert(0, os.path.join(HERE, "board"))
import board_logic as BL  # noqa: E402

# Objects the room camera looks for (ONE photo, no before photo). Detector class -> label. COCO has no "tablet": tablets show up
# as laptop, cell_phone or book, so those are watched too. Everything else in the photo is ignored.
WATCH = {"laptop": "laptop", "backpack": "bag", "handbag": "bag", "suitcase": "bag", "cell_phone": "phone", "book": "book", "umbrella": "umbrella",
         "bottle": "bottle", "cup": "cup", "wine_glass": "cup", "keyboard": "keyboard", "mouse": "mouse", "remote": "remote",
         "scissors": "scissors", "teddy_bear": "teddy bear", "tie": "tie", "sports_ball": "ball"}
WATCH_MIN_CONF = 0.45   # 0.35 let a desk "keyboard 0.35" through next to a real basketball (0.92)
MIN_CONF = {"handbag": 0.60, "backpack": 0.60, "suitcase": 0.60}   # bags are the detector's favourite wrong guess (a ball cut by the frame edge = handbag 0.48)
BOOT = secrets.token_hex(4)   # new on every kiosk start: a bridge that sees it change knows confirm_id counting started over


def _inside(a, b):
    """share of box a that lies inside box b (>= 0.6 -> same object)"""
    w = min(a[2], b[2]) - max(a[0], b[0]); h = min(a[3], b[3]) - max(a[1], b[1])
    area = max(1.0, (a[2] - a[0]) * (a[3] - a[1]))
    return w > 0 and h > 0 and w * h / area >= 0.6
BW, BH = 160, 120   # grayscale size the board logic works on (same as board_sim)


ALLOWED_ORIGINS = [o.strip() for o in os.environ.get("KIOSK_CORS_ORIGINS", "https://velxio.dev,http://127.0.0.1:8000,http://localhost:8000").split(",") if o.strip()]


def cloud_key():
    """Cloud naming sends the item crop out of the device. Off unless KIOSK_ALLOW_CLOUD=1 is set on purpose."""
    return os.environ.get("ANTHROPIC_API_KEY") if os.environ.get("KIOSK_ALLOW_CLOUD") == "1" else None


TUNNEL = {"url": None}   # public https link while a Cloudflare quick tunnel runs
TUNNEL_BIN = os.path.join(HERE, ".tools", "cloudflared")


def parse_tunnel_url(line: str):
    import re
    m = re.search(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com", line)
    return m.group(0) if m else None


def start_tunnel(port: int, binary: str = TUNNEL_BIN, restart_s: float = 5.0):
    """Optional: only when .tools/cloudflared exists (install_tunnel.command puts it there). Free, no account.
    Everything still runs on this computer; the tunnel only forwards web requests to it."""
    import atexit
    import signal
    import subprocess
    import threading
    if not os.path.isfile(binary):
        return None
    pidf = binary + ".pid"
    try:  # a tunnel left over from the last start
        os.kill(int(open(pidf).read()), signal.SIGTERM)
    except (OSError, ValueError):
        pass
    cur = {}

    def spawn():
        tok_f, url_f = os.path.join(os.path.dirname(binary), "tunnel_token"), os.path.join(os.path.dirname(binary), "public_url")
        env = dict(os.environ)
        if os.path.isfile(tok_f):   # a named tunnel on our own domain: fixed address, the token never appears in argv
            env["TUNNEL_TOKEN"] = open(tok_f).read().strip()
            cmd = [binary, "tunnel", "--no-autoupdate", "run"]
        else:
            cmd = [binary, "tunnel", "--no-autoupdate", "--url", f"http://localhost:{port}"]
        p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, env=env)
        cur["p"] = p
        open(pidf, "w").write(str(p.pid))
        TUNNEL["url"] = open(url_f).read().strip() if "TUNNEL_TOKEN" in env and os.path.isfile(url_f) else None

        def read():
            for line in p.stderr:
                u = parse_tunnel_url(line)
                if u and "TUNNEL_TOKEN" not in env:
                    TUNNEL["url"] = u
                    print("public link:", u, flush=True)
        threading.Thread(target=read, daemon=True).start()
        return p

    def watch():  # the Mac slept or the network changed: the tunnel dies, start a new one (new link)
        while True:
            cur["p"].wait()
            TUNNEL["url"] = None
            time.sleep(restart_s)
            spawn()

    first = spawn()
    atexit.register(lambda: cur["p"].terminate())
    signal.signal(signal.SIGTERM, lambda *a: (cur["p"].terminate(), os._exit(0)))
    threading.Thread(target=watch, daemon=True).start()
    return first


def purge_id_photos(root: str, days: int = 30):
    """AAU card photos and room pictures are personal data: they live in private/ only and are deleted after `days`."""
    d = os.path.join(root, "private")
    if not os.path.isdir(d):
        return
    for f in os.listdir(d):
        p = os.path.join(d, f)
        if f.startswith(("id-", "overview-")) and os.path.isfile(p) and time.time() - os.path.getmtime(p) > days * 86400:
            os.remove(p)


CAMPUS_URL_FILE = os.path.join(HERE, ".tools", "campus_url")


def campus_base() -> str:
    """Address of the booking website (campus_app) or "" when it is off. Env CAMPUS_URL, else the git-ignored .tools/campus_url
    that use_campus_site.command writes (no terminal needed on the demo Mac)."""
    base = os.environ.get("CAMPUS_URL", "").strip()
    if not base:
        try:
            base = open(CAMPUS_URL_FILE).read().strip()
        except OSError:
            base = ""
    return base.rstrip("/")


def push_to_campus(rec: dict, jpeg: bytes, done=None):
    """Guard published a room-camera item: tell the booking website (campus_app POST /api/lost-items), which emails
    the person who booked the room last. Off unless CAMPUS_URL is set. CAMPUS_ROOM_MAP: "K1.07=z-1-09,...".
    Runs in a thread: the guard page never waits for it, and a dead website changes nothing here."""
    base = campus_base()
    if not base:
        return
    import urllib.request
    rmap = dict(p.strip().split("=", 1) for p in os.environ.get("CAMPUS_ROOM_MAP", "K1.07=z-1-09").split(",") if "=" in p)
    fields = {"room": rmap.get(rec.get("room_id", ""), rec.get("room_id", "")), "label": rec.get("label", "")}
    bnd = "----kiosk" + secrets.token_hex(8)
    body = b"".join(f'--{bnd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items())
    body += (f'--{bnd}\r\nContent-Disposition: form-data; name="image"; filename="{os.path.basename(rec["object_id"])}.jpg"\r\n'
             "Content-Type: image/jpeg\r\n\r\n").encode() + jpeg + f"\r\n--{bnd}--\r\n".encode()

    def go():
        try:
            req = urllib.request.Request(base + "/api/lost-items", body, {"Content-Type": f"multipart/form-data; boundary={bnd}"})
            out = urllib.request.urlopen(req, timeout=5).read()
            if done:
                done(json.loads(out or b"{}").get("id"))
        except Exception as e:  # noqa: BLE001
            print("campus push failed:", e, file=sys.stderr)
    threading.Thread(target=go, daemon=True).start()


def make_server(root: str, port: int = 8080, detector=None, host: str = "127.0.0.1"):
    cat = F.Catalog(root)
    # the bigger YOLOv8s finds what YOLOv8n misses (a basketball on a chair: s 0.97, n nothing); n stays the fallback
    s_model = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "yolov8s.onnx")
    det = detector or (L.OnnxDetector(s_model) if os.path.exists(s_model) and os.environ.get("KIOSK_DETECTOR") != "n" else L.OnnxDetector())
    local_namer = ImageNetNamer()
    examples = ExampleStore(root)
    rooms = {}  # latest simulated or real room_state per room
    page = open(os.path.join(HERE, "kiosk.html"), "rb").read()
    phone_page = open(os.path.join(HERE, "phone.html"), "rb").read()
    guard_page = open(os.path.join(HERE, "guard.html"), "rb").read()
    guard_pin = os.environ.get("KIOSK_GUARD_PIN", "1234")  # demo default, set KIOSK_GUARD_PIN for a real one
    tokens, fails = set(), {"n": 0, "until": 0.0}

    def guard_ok(h) -> bool:
        return h.headers.get("X-Guard-Token", "") in tokens and bool(tokens)

    def pending():
        return sorted((i for i in cat.items() if i.get("status") == "pending"), key=lambda i: i.get("first_seen", ""))

    def auto_name(rec: dict, jpeg: bytes) -> dict:
        """Unknown item + API key set -> ask a vision model. The kiosk works without it."""
        key = cloud_key()
        if rec.get("label") == "unknown" and key:
            lab = namer.name_crop(jpeg, key, base_url=os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com"))
            if lab:
                rec = cat.relabel(rec["object_id"], lab)
                rec["label_by"] = "claude"
                cat._write(rec)
        if rec.get("label") == "unknown":  # no key (the default): name it on this machine
            img = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
            lab = None
            if img is not None:
                lab = examples.predict(local_namer.embed(img))[0] if examples.count() else None
                lab = lab or local_namer.name(img, min_p=0.5)[0]  # strict: unknown beats a wrong name
            if lab:
                rec = cat.relabel(rec["object_id"], lab)
                rec["label_by"] = "local"
                cat._write(rec)
        return rec

    def add_flag(f: dict, raw: bytes, to_guard: bool, status=None) -> dict:
        rel = "crops/" + os.path.basename(f["object_id"]) + ".jpg"
        open(os.path.join(root, rel), "wb").write(raw)
        crop = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        rec = cat.add(dict(f, crop_path=rel, photo_deleted=True, color=F.dominant_color(crop), note="", via="room_camera",
                           status=status or ("pending" if to_guard else "found")))
        return auto_name(rec, raw)

    os.makedirs(os.path.join(root, "private"), exist_ok=True)
    purge_id_photos(root)
    id_path = lambda oid: os.path.join(root, "private", "id-" + os.path.basename(oid) + ".jpg")  # noqa: E731
    ov_path = lambda oid: os.path.join(root, "private", "overview-" + os.path.basename(oid) + ".jpg")  # noqa: E731

    def overview(before, after, box, oid):
        """Side by side picture for the guard: before | after, a red box where the new item is. No blurring.
        Kept only while the alert is open; deleted when the guard publishes or dismisses."""
        a = after.copy()
        sc = 800 / a.shape[1]
        a = cv2.resize(a, None, fx=sc, fy=sc)
        b = cv2.resize(before, (a.shape[1], a.shape[0]))
        x, y, w, h = box
        px, py = int(a.shape[1] / BW), int(a.shape[0] / BH)
        p1 = (max(0, x * px - 12), max(0, y * py - 12))
        p2 = (min(a.shape[1] - 1, (x + w) * px + 12), min(a.shape[0] - 1, (y + h) * py + 12))
        cv2.rectangle(a, p1, p2, (0, 0, 255), 3)
        cv2.rectangle(b, p1, p2, (0, 0, 255), 1)
        for im, t in ((b, "BEFORE"), (a, "AFTER")):
            cv2.putText(im, t, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 4)
            cv2.putText(im, t, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 2)
        cv2.imwrite(ov_path(oid), np.hstack([b, a]), [cv2.IMWRITE_JPEG_QUALITY, 85])

    def drop_overview(oid):
        if os.path.isfile(ov_path(oid)):
            os.remove(ov_path(oid))

    def flag_boxes(room, boxes, before_img, img, source, prefix, status=None):
        """Changed boxes -> one alert each (crop + before|after overview, the photos themselves are not stored)."""
        sx, sy = img.shape[1] / BW, img.shape[0] / BH
        items = []
        for box in boxes:      # several things can be left: one alert each
            x, y, w, h = box
            crop = img[int(y * sy):int((y + h) * sy), int(x * sx):int((x + w) * sx)]
            phone_n[0] += 1
            f = {"object_id": f"{prefix}-{int(time.time())}-{phone_n[0]}", "room_id": room, "label": "unknown",
                 "x_m": round((x + w / 2) / BW * BL.ROOM_W_M, 2), "y_m": round((y + h / 2) / BH * BL.ROOM_D_M, 2),
                 "first_seen": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "source": source}
            it = add_flag(f, cv2.imencode(".jpg", crop)[1].tobytes(), True, status)
            overview(before_img, img, box, f["object_id"])
            it = dict(it, has_overview=True, box=list(box))
            cat._write(it)
            items.append(it)
        return items

    phone_ref, phone_n = {}, [0]
    phone_img = {}   # room -> small colour "before" photo, memory only   # room -> grayscale "before" photo, in memory only, never on disk

    def release_only():   # demo: the picture is taken ONLY when the booking is released (env or empty file PHOTO_ON_RELEASE_ONLY in the data folder)
        return os.environ.get("KIOSK_PHOTO_ON_RELEASE_ONLY") == "1" or os.path.exists(os.path.join(root, "PHOTO_ON_RELEASE_ONLY"))

    scanned = set()   # rooms whose current empty period already got its picture

    def mark_emailed(oid):
        def done(campus_id):
            rec = next((i for i in cat.items() if i["object_id"] == oid), None)
            if rec:
                cat._write(dict(rec, emailed=True, campus_id=campus_id))
        return done

    def email_booker(items):
        for it in items:
            push_to_campus(it, open(os.path.join(root, it["crop_path"]), "rb").read(), mark_emailed(it["object_id"]))

    device_cam = {}   # room -> last time a real or simulated board (ESP32) said it is the camera there

    def overview_single(img, box, oid):
        """One photo with a red box for the guard. Kept only while the alert is open; no blurring."""
        a = img.copy()
        sc = 800 / a.shape[1]
        a = cv2.resize(a, None, fx=sc, fy=sc)
        x1, y1, x2, y2 = (int(v * sc) for v in box)
        cv2.rectangle(a, (x1, y1), (x2, y2), (0, 0, 255), 3)
        cv2.putText(a, "ROOM PHOTO", (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 4)
        cv2.putText(a, "ROOM PHOTO", (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 2)
        cv2.imwrite(ov_path(oid), a, [cv2.IMWRITE_JPEG_QUALITY, 85])

    scan_log = []   # last scans (no pictures): the admin page shows them as pop-ups

    def scan_photo(room, img, source):
        res = _scan_photo(room, img, source)
        scan_log.append({"n": len(scan_log) and scan_log[-1]["n"] + 1 or 1, "t": time.time(), "room": room, "source": source,
                         "status": res["status"], "items": [f'{i["label"]} {i["confidence"]}' for i in res["items"]]})
        del scan_log[:-20]
        return res

    def _scan_photo(room, img, source):
        """ONE photo of the freed room -> object detection for the watched objects (laptop, bag, phone...) -> alert per object.
        A photo with a person is thrown away. The booker is emailed now (campus_app), the guard only hears at end of day if
        nobody claimed it. Status 'waiting' = known, not yet shown to the guard or the public. The photo is never stored."""
        dets = getattr(det, "detect_wide", det.detect)(img)   # real detector: also looks at a zoomed-out copy (big close objects)
        if os.environ.get("KIOSK_KEEP_TEST_PHOTOS") == "1" or os.path.exists(os.path.join(root, "KEEP_TEST_PHOTOS")):  # TEST ONLY, off by default (env or an empty file KEEP_TEST_PHOTOS in the data folder): keep the photo + raw detections for tuning
            tp = os.path.join(root, "test_photos"); os.makedirs(tp, exist_ok=True)
            stamp = f"{int(time.time())}-{source}"
            cv2.imwrite(os.path.join(tp, stamp + ".jpg"), img)
            with open(os.path.join(tp, stamp + ".json"), "w") as fh:
                json.dump([{"name": d.name, "conf": round(float(d.conf), 2)} for d in dets], fh)
        if any(d.name == "person" and d.conf >= 0.30 for d in dets):
            return {"status": "person_in_photo", "photo_deleted": True, "items": []}
        found = []
        for d in sorted((d for d in dets if d.name in WATCH and d.conf >= MIN_CONF.get(d.name, WATCH_MIN_CONF)), key=lambda d: -d.conf):
            # one object can come as 2 boxes (open umbrella): drop a box when it mostly sits inside a stronger box of the same kind
            if any(WATCH[d.name] == WATCH[k.name] and _inside(d.box, k.box) for k in found):
                continue
            found.append(d)
        found = found[:BL.MAX_ITEMS]
        items = []
        for d in found:
            x1, y1, x2, y2 = (max(0, int(v)) for v in d.box)
            crop = img[y1:y2, x1:x2]
            if crop.size == 0:
                continue
            phone_n[0] += 1
            f = {"object_id": f"auto-{int(time.time())}-{phone_n[0]}", "room_id": room, "label": WATCH[d.name], "detector": d.name,
                 "confidence": round(float(d.conf), 2), "x_m": round((x1 + x2) / 2 / img.shape[1] * BL.ROOM_W_M, 2),
                 "y_m": round((y1 + y2) / 2 / img.shape[0] * BL.ROOM_D_M, 2),
                 "first_seen": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "source": source}
            it = add_flag(f, cv2.imencode(".jpg", crop)[1].tobytes(), True, "waiting")
            overview_single(img, (x1, y1, x2, y2), f["object_id"])
            it = dict(it, has_overview=True)
            cat._write(it)
            items.append(it)
        email_booker(items)
        return {"status": "flagged" if items else "no_item", "photo_deleted": True, "items": items}

    def end_of_day():
        """Unclaimed waiting items become guard alerts. Claimed in campus_app (asked best effort) -> closed."""
        done = {}
        base = campus_base()
        if base:
            import urllib.request
            try:
                done = {r["id"]: r.get("status") for r in json.loads(urllib.request.urlopen(base + "/api/lost", timeout=3).read())}
            except Exception as e:  # noqa: BLE001 - website down: the guard is told, that is the safe side
                print("campus check failed:", e, file=sys.stderr)
        to_guard = claimed = 0
        for rec in [i for i in cat.items() if i.get("status") == "waiting"]:
            if rec.get("campus_id") is not None and done.get(rec["campus_id"]) == "claimed":
                drop_overview(rec["object_id"])
                cat._write(dict(rec, status="claimed_by_booker", has_overview=False))
                claimed += 1
            else:
                cat._write(dict(rec, status="pending", alert_reason="Nobody picked it up by end of day. Please collect it from the room."))
                to_guard += 1
        return {"to_guard": to_guard, "claimed": claimed}

    confirm = {}   # room -> counter that goes up each time the server confirms "empty, take the picture" (the board waits for it)

    def device_recent(room):
        return time.time() - device_cam.get(room, 0) <= 60

    def room_freed(room):
        """A booking was released (nobody there): the room is free again, take the picture now and send it."""
        confirm[room] = confirm.get(room, 0) + 1
        scanned.add(room)
        rooms[room] = dict(rooms.get(room, {}), room_id=room, state="empty", camera="open", freed=True, source="sim")

    def wait_release_mail(base, limit_s=None):
        """Wait until campus has finished sending the newest 'booking released' mail (status no longer 'sending'). Mail not
        sendable (not configured / demo address) counts as finished. Gives up after the limit so a stuck mail never blocks the camera."""
        import urllib.request
        end = time.time() + float(limit_s if limit_s is not None else os.environ.get("KIOSK_MAIL_WAIT_S", "30"))
        while time.time() < end:
            try:
                o = json.loads(urllib.request.urlopen(base + "/api/admin/overview", timeout=3).read())
                mails = [m for m in (o.get("emails") or o.get("outbox") or []) if "was released" in (m.get("subject") or "")] if isinstance(o, dict) else None
            except Exception:  # noqa: BLE001 - cannot look: do not block the camera
                return
            if mails is None:
                return
            if mails:
                m = mails[0]   # newest first
                try:
                    age = (dt.datetime.now() - dt.datetime.strptime(m["ts"], "%Y-%m-%dT%H:%M:%S")).total_seconds()
                except Exception:  # noqa: BLE001
                    age = 0
                if age <= 120 and m.get("status") != "sending":
                    return
            time.sleep(0.5)

    def watch_campus():
        """Ask the booking website what happened (server side, so no browser CORS problem): a 'ghost' event = booking released."""
        last, rmap_inv = None, {}
        while True:
            time.sleep(float(os.environ.get("KIOSK_POLL_S", "3")))
            base = campus_base()
            if not base:
                continue
            try:
                import urllib.request
                d = json.loads(urllib.request.urlopen(f"{base}/api/events/recent?after={last or 0}", timeout=3).read())
                rmap_inv = {v: k for k, v in (p.strip().split("=", 1) for p in os.environ.get("CAMPUS_ROOM_MAP", "K1.07=z-1-09").split(",") if "=" in p)}
                if last is not None:      # the first look only remembers where the feed is: old events are not replayed
                    for ev in sorted(d.get("events", []), key=lambda e: e["id"]):
                        if ev.get("kind") == "ghost" and ev.get("room_id") in rmap_inv and ev["id"] > last:
                            wait_release_mail(base)   # the picture comes only after the "booking released" mail is out
                            room_freed(rmap_inv[ev["room_id"]])
                last = d.get("last_id", last or 0)
            except Exception:  # noqa: BLE001 - website down: try again
                pass

    threading.Thread(target=watch_campus, daemon=True).start()

    if port:   # daily end-of-day check (KIOSK_END_OF_DAY=HH:MM, default 18:00)
        def daily():
            last = None
            while True:
                time.sleep(30)
                now = dt.datetime.now()
                if now.strftime("%H:%M") >= os.environ.get("KIOSK_END_OF_DAY", "18:00") and last != now.date():
                    last = now.date()
                    end_of_day()
        threading.Thread(target=daily, daemon=True).start()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json"):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self._cors()
            self.end_headers()
            self.wfile.write(body)

        def _cors(self):
            """Only the simulator tab may call us from another website (KIOSK_CORS_ORIGINS, comma separated)."""
            o = self.headers.get("Origin")
            if o and o in ALLOWED_ORIGINS:
                self.send_header("Access-Control-Allow-Origin", o)
                self.send_header("Vary", "Origin")

        def do_OPTIONS(self):
            o = self.headers.get("Origin")
            self.send_response(204)
            if o and o in ALLOWED_ORIGINS:
                self._cors()
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.send_header("Access-Control-Allow-Private-Network", "true")
                self.send_header("Access-Control-Max-Age", "600")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(u.query)
            one = lambda k: (q.get(k) or [None])[0]  # noqa: E731
            if u.path == "/":
                return self._send(200, page, "text/html; charset=utf-8")
            if u.path == "/api/guard/items":
                if not guard_ok(self):
                    return self._send(401, {"error": "login first"})
                now = dt.datetime.now()
                if one("view") == "history":
                    rows = sorted((i for i in cat.items() if i.get("status") == "returned"),
                                  key=lambda i: i.get("returned_at", ""), reverse=True)
                else:
                    rows = sorted((i for i in cat.items() if i.get("status") in ("found", "claimed")),
                                  key=lambda i: i.get("first_seen", ""))     # oldest first: those are the ones to clear out
                out = []
                for i in rows:
                    try:
                        age = (now - dt.datetime.fromisoformat((i.get("first_seen") or "")[:10])).days
                    except ValueError:
                        age = 0
                    out.append(dict(i, age_days=max(age, 0)))
                return self._send(200, {"items": out})
            if u.path.startswith("/guard/idphoto/"):
                if one("t") not in tokens:
                    return self._send(401, {"error": "login first"})
                p = id_path(u.path.rsplit("/", 1)[-1].removesuffix(".jpg"))
                if not os.path.isfile(p):
                    return self._send(404, {"error": "gone"})
                return self._send(200, open(p, "rb").read(), "image/jpeg")
            if u.path.startswith("/guard/overview/"):
                if one("t") not in tokens:
                    return self._send(401, {"error": "login first"})
                p = ov_path(u.path.rsplit("/", 1)[-1].removesuffix(".jpg"))
                if not os.path.isfile(p):
                    return self._send(404, {"error": "gone"})
                return self._send(200, open(p, "rb").read(), "image/jpeg")
            if u.path == "/api/info":
                import socket
                try:
                    c = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); c.connect(("10.255.255.255", 1)); ip = c.getsockname()[0]; c.close()
                except OSError:
                    ip = None
                dns_ip = None
                if TUNNEL["url"]:   # can THIS computer find the public address? (its DNS may still remember "not found")
                    try:
                        dns_ip = socket.gethostbyname(TUNNEL["url"].split("//", 1)[-1].split("/")[0])
                    except OSError:
                        pass
                return self._send(200, {"lan_ip": ip, "port": self.server.server_address[1], "tunnel_url": TUNNEL["url"],
                                        "tunnel_dns": dns_ip})
            if u.path == "/phone":
                return self._send(200, phone_page, "text/html; charset=utf-8")
            if u.path == "/guard":
                return self._send(200, guard_page, "text/html; charset=utf-8")
            if u.path == "/api/guard/alerts":
                if not guard_ok(self):
                    return self._send(401, {"error": "login first"})
                return self._send(200, {"alerts": pending()})
            if u.path == "/api/items":
                items = [i for i in cat.items() if i.get("status") == "found"]
                items.sort(key=lambda i: i.get("first_seen", ""), reverse=True)
                return self._send(200, {"items": items})
            if u.path == "/api/search":
                res = F.search(cat.items(), one("q") or "", room=one("room"), lost_on=one("lost_on"))
                return self._send(200, {"results": res})
            if u.path == "/velxio_bridge.js":   # load into the Velxio tab with one <script> tag (always the current version)
                return self._send(200, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "board", "velxio_bridge.js"), "rb").read(), "application/javascript")
            if u.path == "/admin_toasts.js":   # one <script> line in the campus admin page shows the pop-ups
                return self._send(200, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "board", "admin_toasts.js"), "rb").read(), "application/javascript")
            if u.path == "/api/scan_status":
                return self._send(200, {"scans": scan_log[-10:]})
            if u.path == "/api/room_states":
                return self._send(200, {"boot": BOOT, "rooms": {r: dict(v, confirm_id=confirm.get(r, 0)) for r, v in rooms.items()}})
            if u.path.startswith("/crops/"):
                name = os.path.basename(u.path)
                p = os.path.join(root, "crops", name)
                if name.endswith(".jpg") and os.path.isfile(p):
                    return self._send(200, open(p, "rb").read(), "image/jpeg")
            return self._send(404, {"error": "not found"})

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            try:
                return json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return None

        def do_POST(self):
            b = self._body()
            if not isinstance(b, dict):
                return self._send(400, {"error": "bad json"})
            if self.path == "/api/reset_demo":  # demo only: forget found items and all pictures. This machine only, confirm needed.
                if self.client_address[0] not in ("127.0.0.1", "::1") or b.get("confirm") is not True:
                    return self._send(400 if b.get("confirm") is not True else 403, {"error": "needs confirm from this machine"})
                for sub in ("crops", "private", "test_photos"):
                    d = os.path.join(root, sub)
                    for fn in os.listdir(d) if os.path.isdir(d) else []:
                        fp = os.path.join(d, fn)
                        if os.path.isfile(fp):
                            os.remove(fp)
                open(cat.path, "w").close()
                scan_log.clear()
                return self._send(200, {"ok": True})
            if self.path == "/api/suggest":  # name the item in a fresh photo, saves nothing
                try:
                    raw = base64.b64decode(b["image"].split(",", 1)[1])
                    img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
                    assert img is not None
                except Exception:
                    return self._send(400, {"error": "bad image"})
                return self._send(200, F.suggest(img, det, cloud_key(),
                                                 os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com"),
                                                 namer=local_namer, examples=examples))
            if self.path == "/api/found":
                try:
                    raw = base64.b64decode(b["image"].split(",", 1)[1])
                    img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
                    assert img is not None
                except Exception:
                    return self._send(400, {"error": "bad image"})
                ts = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                r = F.intake(img, det, cat, room_id=str(b.get("room") or "K1.03"), ts=ts,
                             category=b.get("category") or None, note=str(b.get("note") or "")[:200])
                if r["status"] == "stored":
                    # learn: this picture, as a person named it, helps naming the next one
                    examples.add(r["item"]["label"], local_namer.embed(F.blur_faces(img)))
                    p = os.path.join(root, r["item"]["crop_path"])
                    r["item"] = auto_name(r["item"], open(p, "rb").read())
                code = {"stored": 200, "no_item": 422}[r["status"]]
                return self._send(code, r)
            if self.path == "/api/room_state":  # room_state contract + camera: locked|open
                if not b.get("room_id"):
                    return self._send(400, {"error": "room_id missing"})
                rooms[b["room_id"]] = b
                rid = b["room_id"]
                if b.get("state") == "occupied":
                    scanned.discard(rid)
                elif b.get("state") == "empty" and b.get("camera") == "open" and rid not in scanned and not release_only():
                    scanned.add(rid)   # camera gate open (room empty long enough): ask the board for ONE picture, once per period
                    confirm[rid] = confirm.get(rid, 0) + 1
                return self._send(200, {"ok": True})
            if self.path == "/api/flag":  # object_flag from the room camera + its crop
                try:
                    f, raw = b["flag"], base64.b64decode(b["crop"].split(",", 1)[1])
                    assert f["object_id"] and f["room_id"] and f["label"] and raw[:2] == b"\xff\xd8"
                except Exception:
                    return self._send(400, {"error": "bad flag"})
                return self._send(200, {"item": add_flag(f, raw, bool(b.get("to_guard")))})
            if self.path == "/api/device_camera":  # heartbeat of the board (ESP32) that takes the room photos
                device_cam[str(b.get("room") or "K1.07")] = time.time()
                return self._send(200, {"ok": True})
            if self.path == "/api/auto_scan":  # demo/test: hand the kiosk ONE photo of the freed room (what the board sends)
                try:
                    img = cv2.imdecode(np.frombuffer(base64.b64decode(b["image"].split(",", 1)[1]), np.uint8), cv2.IMREAD_COLOR)
                    assert img is not None
                except Exception:
                    return self._send(400, {"error": "bad image"})
                return self._send(200, scan_photo(str(b.get("room") or "K1.07"), img, str(b.get("source") or "sim_camera")[:20]))
            if self.path == "/api/end_of_day":  # demo: it is end of day now (also runs by itself at KIOSK_END_OF_DAY)
                return self._send(200, end_of_day())
            if self.path == "/api/room_photo":  # a phone as test camera. SIMULATED camera, REAL board logic
                room, kind = str(b.get("room") or "K1.07"), b.get("kind")
                if kind not in ("before", "after"):
                    return self._send(400, {"error": "kind must be before or after"})
                try:
                    img = cv2.imdecode(np.frombuffer(base64.b64decode(b["image"].split(",", 1)[1]), np.uint8), cv2.IMREAD_COLOR)
                    assert img is not None
                except Exception:
                    return self._send(400, {"error": "bad image"})
                if b.get("auto"):   # the room board after "room is free": ONE photo, object detection, no before photo needed
                    device_cam[room] = time.time()
                    if kind == "before":
                        return self._send(200, {"status": "not_needed"})
                    return self._send(200, scan_photo(room, img, str(b.get("source") or "esp_sim")[:20]))
                g = cv2.GaussianBlur(cv2.cvtColor(cv2.resize(img, (BW, BH), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY), (3, 3), 0).tobytes()
                if kind == "before":
                    phone_ref[room] = g
                    phone_img[room] = cv2.resize(img, None, fx=800 / img.shape[1], fy=800 / img.shape[1])
                    return self._send(200, {"status": "reference_saved"})
                if room not in phone_ref:
                    return self._send(409, {"error": "take the before photo first"})
                boxes = BL.changed_boxes(phone_ref[room], g, BW, BH)
                if not boxes:
                    return self._send(200, {"status": "no_change", "photo_deleted": True})
                items = flag_boxes(room, boxes, phone_img[room], img, "phone", "ph")
                return self._send(200, {"status": "flagged", "photo_deleted": True, "box": boxes[0], "item": items[0], "items": items})
            if self.path == "/api/guard/login":
                if time.time() < fails["until"]:
                    return self._send(429, {"error": "too many tries, wait 30 s"})
                if secrets.compare_digest(str(b.get("pin", "")), guard_pin):
                    fails["n"] = 0
                    t = secrets.token_urlsafe(16)
                    tokens.add(t)
                    return self._send(200, {"token": t})
                fails["n"] += 1
                if fails["n"] >= 5:
                    fails["n"], fails["until"] = 0, time.time() + 30
                return self._send(401, {"error": "wrong pin"})
            if self.path in ("/api/guard/handover", "/api/guard/remove"):
                if not guard_ok(self):
                    return self._send(401, {"error": "login first"})
                rec = next((i for i in cat.items() if i["object_id"] == str(b.get("object_id"))
                            and i.get("status") in ("found", "claimed")), None)
                if rec is None:
                    return self._send(404, {"error": "no such item"})
                now = dt.datetime.now().isoformat(timespec="minutes")
                if self.path.endswith("remove"):
                    drop_overview(rec["object_id"])
                    rec = dict(rec, status="removed", has_overview=False, removed_at=now, remove_reason=str(b.get("reason") or "")[:80])
                    cat._write(rec)
                    return self._send(200, {"item": rec})
                if str(b.get("code") or "") and rec.get("pickup_code") and str(b["code"]) != rec["pickup_code"]:
                    return self._send(400, {"error": "wrong pickup code"})
                when = str(b.get("handed_at") or now)
                try:
                    when = dt.datetime.fromisoformat(when).isoformat(timespec="minutes")
                except ValueError:
                    return self._send(400, {"error": "bad date"})
                card = None
                if b.get("id_photo"):
                    try:
                        card = cv2.imdecode(np.frombuffer(base64.b64decode(b["id_photo"].split(",", 1)[1]), np.uint8), cv2.IMREAD_COLOR)
                        assert card is not None
                    except Exception:
                        return self._send(400, {"error": "bad image"})
                    sc = 1280 / max(card.shape[:2])
                    if sc < 1:
                        card = cv2.resize(card, None, fx=sc, fy=sc)
                drop_overview(rec["object_id"])
                rec = dict(rec, status="returned", has_overview=False, returned_at=when, returned_to=str(b.get("taker") or "").strip()[:60],
                           id_photo=card is not None)
                if card is not None:
                    cv2.imwrite(id_path(rec["object_id"]), card, [cv2.IMWRITE_JPEG_QUALITY, 88])   # NOT blurred: it is the proof
                cat._write(rec)
                return self._send(200, {"item": rec})
            if self.path in ("/api/guard/publish", "/api/guard/dismiss"):
                if not guard_ok(self):
                    return self._send(401, {"error": "login first"})
                rec = next((i for i in pending() if i["object_id"] == str(b.get("object_id"))), None)
                if rec is None:
                    return self._send(404, {"error": "no such alert"})
                if self.path.endswith("dismiss"):
                    drop_overview(rec["object_id"])
                    cat._write(dict(rec, status="dismissed", has_overview=False))
                    return self._send(200, {"ok": True})
                rec = dict(rec, status="found", guard_confirmed=True, note=str(b.get("note") or rec.get("note", ""))[:200])
                if b.get("label") in namer.LABELS:
                    rec.update(label=b["label"], label_by="person")
                for k in ("brand", "color"):
                    if str(b.get(k) or "").strip():
                        rec[k] = str(b[k]).strip().lower()[:40] if k == "color" else str(b[k]).strip()[:40]
                day = str(b.get("found_on") or dt.date.today().isoformat())
                try:
                    dt.date.fromisoformat(day)
                except ValueError:
                    return self._send(400, {"error": "bad date"})
                rec["found_on"] = day
                rec["first_seen"] = day + "T" + (rec.get("first_seen") or "T00:00:00Z").split("T")[-1]
                shots = list(b.get("images") or ([b["image"]] if b.get("image") else []))
                if len(shots) > 6:
                    return self._send(400, {"error": "at most 6 images"})
                files = []
                for n, d in enumerate(shots):  # the guard holds the item and takes pictures: 480 px, not blurred
                    try:
                        img = cv2.imdecode(np.frombuffer(base64.b64decode(d.split(",", 1)[1]), np.uint8), cv2.IMREAD_COLOR)
                        assert img is not None
                    except Exception:
                        return self._send(400, {"error": "bad image"})
                    sc = 480 / max(img.shape[:2])
                    if sc < 1:
                        img = cv2.resize(img, None, fx=sc, fy=sc)
                    files.append(img)
                if files:  # write only after every image was accepted
                    oid = os.path.basename(rec["object_id"])
                    rels = [rec["crop_path"]] + [f"crops/{oid}-{n + 1}.jpg" for n in range(1, len(files))]
                    for rel, img in zip(rels, files):
                        cv2.imwrite(os.path.join(root, rel), img)
                    rec.update(guard_photo=True, images=rels)
                    if "color" not in b or not str(b.get("color") or "").strip():
                        rec["color"] = F.dominant_color(files[0])
                else:
                    rec["images"] = [rec["crop_path"]]
                cat._write(rec)           # the room picture stays while the item is stored (guard-only, not blurred)
                if not rec.get("emailed"):   # the booker was already emailed when the camera found it
                    push_to_campus(rec, open(os.path.join(root, rec["crop_path"]), "rb").read())
                return self._send(200, {"item": rec})
            if self.path == "/api/label":  # a person names an item the camera could not name
                if b.get("label") not in namer.LABELS:
                    return self._send(400, {"error": "bad label"})
                try:
                    return self._send(200, {"item": cat.relabel(str(b.get("object_id")), b["label"])})
                except KeyError:
                    return self._send(404, {"error": "unknown item"})
            if self.path == "/api/aau_login":  # SIMULATED single sign-on: only checks the AAU address, no password, nothing stored
                m = re.fullmatch(r"([a-z0-9._-]{1,40})@(edu\.)?aau\.at", str(b.get("email") or "").strip().lower())
                if not m:
                    return self._send(400, {"error": "Use your AAU address (name@edu.aau.at)"})
                name = " ".join(w.capitalize() for w in re.split(r"[._-]+", m.group(1)) if w)
                return self._send(200, {"email": m.group(0), "name": name, "simulated": True})
            if self.path == "/api/claim":
                try:
                    code = cat.claim(str(b.get("object_id")), str(b.get("name") or "")[:60])
                except KeyError:
                    return self._send(404, {"error": "unknown item"})
                except ValueError:
                    return self._send(409, {"error": "already claimed"})
                return self._send(200, {"pickup_code": code})
            return self._send(404, {"error": "not found"})

    return ThreadingHTTPServer((host, port), H)


if __name__ == "__main__":
    root = os.path.join(HERE, "kiosk_data")
    if "--seed" in sys.argv:  # optional: start with the office items already found
        sys.argv.remove("--seed")
        import seed
        seed.seed(root)
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    start_tunnel(port)
    srv = make_server(root, port, host=os.environ.get("KIOSK_HOST", "127.0.0.1"))  # KIOSK_HOST=0.0.0.0 lets a phone in
    print(f"kiosk on http://localhost:{port}  guard page /guard  (data in {root})")
    srv.serve_forever()

"""Kiosk server: one small stdlib HTTP server, no extra dependencies.

  GET  /                 the kiosk page (kiosk.html)
  GET  /api/items        all found items (not claimed)
  GET  /api/search?q=..  "I lost something": ranked list for a description (&room=, &lost_on=)
  GET  /crops/<id>.jpg   item crop
  POST /api/found        {image: dataURL, category?, note?, room}  "I found something" (camera photo)
  POST /api/claim        {object_id, name} -> {pickup_code}

Run:  python3 kiosk_server.py [port]      then open http://localhost:8080
"""
import base64
import datetime as dt
import json
import os
import sys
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


ALLOWED_ORIGINS = [o.strip() for o in os.environ.get("KIOSK_CORS_ORIGINS", "https://velxio.dev").split(",") if o.strip()]


def cloud_key():
    """Cloud naming sends the item crop out of the device. Off unless KIOSK_ALLOW_CLOUD=1 is set on purpose."""
    return os.environ.get("ANTHROPIC_API_KEY") if os.environ.get("KIOSK_ALLOW_CLOUD") == "1" else None


def make_server(root: str, port: int = 8080, detector=None, host: str = "127.0.0.1"):
    cat = F.Catalog(root)
    det = detector or L.OnnxDetector()
    local_namer = ImageNetNamer()
    examples = ExampleStore(root)
    rooms = {}  # latest simulated or real room_state per room
    page = open(os.path.join(HERE, "kiosk.html"), "rb").read()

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
            if u.path == "/api/items":
                items = [i for i in cat.items() if i.get("status") == "found"]
                items.sort(key=lambda i: i.get("first_seen", ""), reverse=True)
                return self._send(200, {"items": items})
            if u.path == "/api/search":
                res = F.search(cat.items(), one("q") or "", room=one("room"), lost_on=one("lost_on"))
                return self._send(200, {"results": res})
            if u.path == "/api/room_states":
                return self._send(200, {"rooms": rooms})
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
                return self._send(200, {"ok": True})
            if self.path == "/api/flag":  # object_flag from the room camera + its crop
                try:
                    f, raw = b["flag"], base64.b64decode(b["crop"].split(",", 1)[1])
                    assert f["object_id"] and f["room_id"] and f["label"] and raw[:2] == b"\xff\xd8"
                except Exception:
                    return self._send(400, {"error": "bad flag"})
                rel = "crops/" + os.path.basename(f["object_id"]) + ".jpg"
                open(os.path.join(root, rel), "wb").write(raw)
                crop = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
                rec = cat.add(dict(f, crop_path=rel, photo_deleted=True, color=F.dominant_color(crop),
                                   note="", via="room_camera"))
                return self._send(200, {"item": auto_name(rec, raw)})
            if self.path == "/api/label":  # a person names an item the camera could not name
                if b.get("label") not in namer.LABELS:
                    return self._send(400, {"error": "bad label"})
                try:
                    return self._send(200, {"item": cat.relabel(str(b.get("object_id")), b["label"])})
                except KeyError:
                    return self._send(404, {"error": "unknown item"})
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
    srv = make_server(root, port)
    print(f"kiosk on http://localhost:{port}  (data in {root})")
    srv.serve_forever()

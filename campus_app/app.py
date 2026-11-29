"""
Smart Campus Room Assistant – web server.

Pages:   /            all rooms: day calendar + live status (like the AAU library booking system)
         /display/ID  door display for one room (status, today's bookings, QR code for booking on the spot)
         /book/ID     mobile booking page (QR code target)
         /lost        lost & found
         /admin       backend: sensor, bookings, email outbox, lost items, demo controls
Board:   GET /window, POST /result, POST /snapshot   (same protocol as csi_ml/velxio_test/replay_server.py)
         POST /api/lost-items                         (crop photo of a left item, from the board later)

Run:  ../.venv/bin/python -m uvicorn app:app --port 8000      (from this folder)
"""
import os, time, json, threading, secrets
from datetime import datetime, timedelta
import numpy as np
from dotenv import load_dotenv

HERE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(HERE, ".env"))

import segno
from fastapi import FastAPI, Request, HTTPException, UploadFile, File, Form, Depends
from fastapi.responses import FileResponse, HTMLResponse, Response, JSONResponse
from fastapi.staticfiles import StaticFiles
import db, logic, mailer

app = FastAPI(title="Smart Campus Room Assistant")
STATIC, UPLOADS = os.path.join(HERE, "static"), os.path.join(HERE, "data", "uploads")
os.makedirs(UPLOADS, exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC), name="static")
app.mount("/uploads", StaticFiles(directory=UPLOADS), name="uploads")
db.init()


# ------------------------------------------------------------------ CSI replay for the board
REPLAY_DIR = os.path.join(HERE, "..", "csi_ml", "velxio_test", "replay_data")
WIN, SUBC = 40, 980
replay = {n[:-4]: np.fromfile(os.path.join(REPLAY_DIR, n), dtype="<i2").reshape(-1, SUBC)
          for n in sorted(os.listdir(REPLAY_DIR)) if n.endswith(".i16")} if os.path.isdir(REPLAY_DIR) else {}
rlock = threading.Lock()
rstate = {"scenario": "empty_b" if "empty_b" in replay else next(iter(replay), None),
          "pos": {k: 0 for k in replay}, "seq": 0, "sent": {}}


def next_window(fmt="g49"):
    """Next 2-s window of the current scenario: (seq, scenario, bytes). g49 = 40 x 49 int16 group means."""
    with rlock:
        sc = rstate["scenario"]; a = replay[sc]; i = rstate["pos"][sc]
        if i + WIN > len(a): i = 0
        block = np.ascontiguousarray(a[i:i + WIN]); rstate["pos"][sc] = i + WIN
        rstate["seq"] += 1; seq = rstate["seq"]; rstate["sent"][seq] = sc
        if len(rstate["sent"]) > 500: rstate["sent"].pop(min(rstate["sent"]))
    if fmt == "g49":
        return seq, sc, np.round(block.reshape(WIN, 49, 20).astype(np.float64).mean(-1)).astype("<i2").tobytes()
    return seq, sc, block.tobytes()


from collections import deque
history = deque(maxlen=240)          # last ~8 min of board results, for the live chart


def handle_result(r):
    """A board result (from HTTP or MQTT) -> ghost-booking logic."""
    with rlock:
        r["scenario"] = rstate["sent"].get(r.get("seq"))
    released = logic.board_result(r.get("room", ""), r)
    history.append({"t": time.time(), "p": r.get("p"), "p30": r.get("p30"), "occupied": r.get("occupied"),
                    "scenario": r.get("scenario"), "released": bool(released)})
    return released


@app.get("/window")
def window(room: str = "", format: str = "raw"):
    if not replay:
        raise HTTPException(503, "no replay data")
    seq, sc, data = next_window(format)
    return Response(data, media_type="application/octet-stream", headers={"X-Seq": str(seq), "X-Scenario": sc})


@app.post("/result")
async def result(request: Request):
    return {"ok": True, "released_booking": handle_result(json.loads(await request.body()))}


# MQTT link: the website streams CSI to the board and receives its results via a public broker
import mqtt_link
mqtt_link.start(next_window, handle_result, enabled=bool(replay))


@app.post("/snapshot")
async def snapshot(request: Request, room: str = "", reason: str = "photo"):
    body = await request.body()
    fn = f"snap_{datetime.now():%Y%m%d-%H%M%S}_{secrets.token_hex(3)}.jpg"
    with open(os.path.join(UPLOADS, fn), "wb") as f:
        f.write(body)
    rm = logic.lookup_room(room)
    db.log_event(rm["id"] if rm else None, "snapshot", f"Room photo from board ({reason}): /uploads/{fn}")
    return {"ok": True, "file": fn}


# ------------------------------------------------------------------ public API
@app.get("/api/now")
def api_now():
    return {"now": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), "base_url": logic.base_url(),
            "rules": {"max_hours": logic.MAX_HOURS, "days_ahead": logic.DAYS_AHEAD,
                      "open": logic.OPEN_H, "close": logic.CLOSE_H,
                      "release_after_min": logic.EMPTY_WINDOWS_TO_RELEASE * logic.WINDOW_S / 60,
                      "windows_to_release": logic.EMPTY_WINDOWS_TO_RELEASE, "window_s": logic.WINDOW_S}}


@app.get("/api/sensor/history")
def api_history():
    rm = logic.board_room()
    return {"room": rm["name"] if rm else None, "room_id": rm["id"] if rm else None,
            "threshold": 0.5, "windows_to_release": logic.EMPTY_WINDOWS_TO_RELEASE, "now": time.time(),
            "points": list(history)}


@app.get("/api/stats")
def api_stats():
    return logic.stats()


@app.get("/api/events/recent")
def api_events(after: int = 0):
    """Public feed for toasts: releases, lost items, 'still here'."""
    rows = db.q("SELECT id, ts, room_id, kind, message FROM events WHERE id>? AND kind IN ('ghost','lost','still') "
                "ORDER BY id DESC LIMIT 10", (after,))
    last = db.q("SELECT max(id) m FROM events", one=True)["m"] or 0
    return {"last_id": last, "events": rows}


@app.post("/api/rooms/{room_id}/still-here")
def api_still_here(room_id: str):
    if not logic.room(room_id):
        raise HTTPException(404, "unknown room")
    return {"ok": True, "hold_until": logic.still_here(room_id)}


@app.get("/api/rooms")
def api_rooms():
    return [logic.room_status(r["id"]) for r in db.q("SELECT id FROM rooms ORDER BY rowid")]


@app.get("/api/rooms/{room_id}")
def api_room(room_id: str):
    if not logic.room(room_id):
        raise HTTPException(404, "unknown room")
    return logic.room_status(room_id)


@app.get("/api/bookings")
def api_bookings(date: str = "", room: str = "", start: str = "", end: str = ""):
    if date:
        start, end = date + "T00:00", (datetime.strptime(date, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%dT00:00")
    if not (start and end):
        raise HTTPException(400, "give date=YYYY-MM-DD or start/end")
    sql = "SELECT * FROM bookings WHERE status IN ('active','released') AND start<? AND end>?"
    args = [end, start]
    if room:
        sql += " AND room_id=?"; args.append(room)
    return [logic.public_booking(b) for b in db.q(sql + " ORDER BY start", args)]


@app.post("/api/bookings")
async def api_book(request: Request):
    d = await request.json()
    try:
        b = logic.validate_and_create(d.get("room_id", ""), d.get("title", ""), d.get("name", ""),
                                      d.get("email", ""), d.get("start", ""), d.get("end", ""),
                                      "qr" if d.get("source") == "qr" else "web")
    except (logic.BookingError, ValueError) as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
    return {"ok": True, "booking": logic.public_booking(b), "email_configured": mailer.configured()}


@app.get("/api/qr/{room_id}.svg")
def api_qr(room_id: str):
    if not logic.room(room_id):
        raise HTTPException(404, "unknown room")
    import io
    buf = io.BytesIO()
    segno.make(f"{logic.base_url()}/book/{room_id}", error="m").save(buf, kind="svg", scale=8, border=2,
                                                                   dark="#0f2a3a", xmldecl=False)
    return Response(buf.getvalue(), media_type="image/svg+xml")


@app.get("/api/lost")
def api_lost():
    rows = db.q("SELECT l.*, r.name AS room_name FROM lost_items l JOIN rooms r ON r.id=l.room_id "
                "ORDER BY l.ts DESC")
    return [{k: v for k, v in row.items() if k not in ("claimed_by", "booking_id")} for row in rows]


@app.post("/api/lost/{item_id}/claim")
async def api_claim(item_id: int, request: Request):
    d = await request.json()
    item = db.q("SELECT l.*, r.name AS room_name FROM lost_items l JOIN rooms r ON r.id=l.room_id WHERE l.id=?",
                (item_id,), one=True)
    if not item:
        raise HTTPException(404, "unknown item")
    name, email = d.get("name", "").strip()[:60], d.get("email", "").strip()[:120]
    if not name or "@" not in email:
        return JSONResponse({"ok": False, "error": "Please enter your name and email."}, status_code=400)
    if item["status"] != "found":
        return JSONResponse({"ok": False, "error": "This item was already claimed."}, status_code=400)
    db.x("UPDATE lost_items SET status='claimed', claimed_by=?, claimed_at=? WHERE id=?",
         (f"{name} <{email}>", datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), item_id))
    db.log_event(item["room_id"], "claim", f"{name} claimed lost item #{item_id} ({item['label']})")
    mailer.send(email, f"Lost item claimed: {item['label']} from {item['room_name']}",
                f"Hi {name},\n\nyou marked the {item['label']} found in {item['room_name']} as yours.\n"
                f"Please pick it up at the info desk.\n\nSmart Campus Room Assistant", kind="claim")
    if os.getenv("ADMIN_EMAIL"):
        mailer.send(os.getenv("ADMIN_EMAIL"), f"Lost item #{item_id} claimed",
                    f"{name} <{email}> claimed '{item['label']}' from {item['room_name']}.", kind="admin")
    return {"ok": True}


@app.post("/api/lost-items")
async def api_lost_add(room: str = Form(...), image: UploadFile = File(...), label: str = Form(""),
                       confidence: float = Form(None), notify: bool = Form(True)):
    """Board (later) or admin: upload a photo crop of an item left in a room."""
    rm = logic.lookup_room(room)
    if not rm:
        raise HTTPException(404, "unknown room")
    ext = os.path.splitext(image.filename or "")[1].lower() or ".jpg"
    if ext not in (".jpg", ".jpeg", ".png"):
        raise HTTPException(400, "jpg or png only")
    fn = f"lost_{datetime.now():%Y%m%d-%H%M%S}_{secrets.token_hex(3)}{ext}"
    with open(os.path.join(UPLOADS, fn), "wb") as f:
        f.write(await image.read())
    iid = logic.add_lost_item(rm["id"], fn, label or None, confidence, notify)
    return {"ok": True, "id": iid}


# ------------------------------------------------------------------ cancel link (from emails)
@app.get("/cancel/{token}", response_class=HTMLResponse)
def cancel_page(token: str):
    b = db.q("SELECT b.*, r.name AS room_name FROM bookings b JOIN rooms r ON r.id=b.room_id WHERE token=?",
             (token,), one=True)
    if not b:
        return page_msg("Booking not found", "This cancel link is not valid.")
    if b["status"] != "active":
        return page_msg("Nothing to cancel", f"This booking is already {b['status']}.")
    return page_msg("Cancel booking?", f"{b['room_name']} · {logic.fmt_range(b)} · {b['title']}",
                    f'<form method="post"><button class="btn danger">Yes, cancel it</button></form>')


@app.post("/cancel/{token}", response_class=HTMLResponse)
def cancel_do(token: str):
    b, ok = logic.cancel(token)
    return page_msg("Booking cancelled" if ok else "Nothing to cancel",
                    "The room is free again for others. Thank you!" if ok else "This booking was not active.")


def page_msg(title, text, extra=""):
    return HTMLResponse(f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport"
    content="width=device-width,initial-scale=1"><title>{title}</title><link rel="stylesheet" href="/static/style.css">
    </head><body><main class="narrow"><div class="card pad"><h2>{title}</h2><p>{text}</p>{extra}
    <p><a href="/">Back to all rooms</a></p></div></main></body></html>""")


# ------------------------------------------------------------------ admin API
def admin_ok(request: Request):
    key = os.getenv("ADMIN_KEY")
    if key and request.headers.get("X-Admin-Key") != key and request.query_params.get("key") != key:
        raise HTTPException(401, "admin key required")
    return True


@app.get("/api/admin/overview")
def admin_overview(_: bool = Depends(admin_ok)):
    today = db.iso(db.now().replace(hour=0, minute=0))
    return {
        "smtp": mailer.configured(), "base_url": logic.base_url(), "mqtt": mqtt_link.status(),
        "scenario": rstate["scenario"], "scenarios": list(replay),
        "board_room": (logic.board_room() or {}).get("id"),
        "rooms": db.q("SELECT id, name FROM rooms ORDER BY rowid"),
        "sensor_rooms": [logic.room_status(r["id"]) for r in db.q("SELECT id FROM rooms WHERE sensor IS NOT NULL")],
        "bookings": db.q("SELECT b.*, r.name AS room_name FROM bookings b JOIN rooms r ON r.id=b.room_id "
                         "WHERE b.end>=? ORDER BY b.start", (today,)),
        "emails": db.q("SELECT * FROM emails ORDER BY id DESC LIMIT 50"),
        "events": db.q("SELECT * FROM events ORDER BY id DESC LIMIT 60"),
        "lost": db.q("SELECT l.*, r.name AS room_name FROM lost_items l JOIN rooms r ON r.id=l.room_id "
                     "ORDER BY l.ts DESC"),
    }


SCEN_NAMES = {"occupied_a": "1 person (10-min session)",
              "occupied_b": "1 person (3-min session)",
              "empty_a": "Empty room (10-min session)",
              "empty_b": "Empty room (3-min session)"}


@app.post("/api/admin/scenario")
async def admin_scenario(request: Request, _: bool = Depends(admin_ok)):
    name = (await request.json()).get("name")
    if name not in replay:
        raise HTTPException(400, f"use one of {list(replay)}")
    with rlock:
        rstate["scenario"] = name
    db.log_event((logic.board_room() or {}).get("id"), "scenario", f"Scenario: {SCEN_NAMES.get(name, name)}")
    return {"ok": True}


@app.post("/api/admin/reset")
async def admin_reset(_: bool = Depends(admin_ok)):
    out = logic.reset_demo(UPLOADS)
    base = os.getenv("KIOSK_URL", "").rstrip("/")
    if base:                       # the kiosk forgets its found items and pictures too (same Mac, loopback only)
        try:
            import json as _j, urllib.request as _u
            _u.urlopen(_u.Request(base + "/api/reset_demo", _j.dumps({"confirm": True}).encode(), {"Content-Type": "application/json"}), timeout=3).read()
            out["kiosk"] = "reset"
        except Exception:  # noqa: BLE001 – kiosk down: the campus side is still reset
            out["kiosk"] = "not reached"
    return out


@app.post("/api/admin/public-link")
async def admin_public_link(request: Request, _: bool = Depends(admin_ok)):
    url = (await request.json()).get("url", "").strip().rstrip("/")
    if not url.startswith(("http://", "https://")):
        raise HTTPException(400, "link must start with http:// or https://")
    if url != logic.base_url():
        db.set_setting("public_url", url)
        db.log_event(None, "scenario", f"Public link changed to {url}")
    return {"ok": True, "url": url}


@app.post("/api/admin/board-room")
async def admin_board_room(request: Request, _: bool = Depends(admin_ok)):
    rid = (await request.json()).get("room_id")
    if not logic.room(rid):
        raise HTTPException(400, "unknown room")
    logic.set_board_room(rid)
    return {"ok": True}


@app.post("/api/admin/bookings/{bid}/cancel")
def admin_cancel(bid: int, _: bool = Depends(admin_ok)):
    b = db.q("SELECT token FROM bookings WHERE id=?", (bid,), one=True)
    if not b:
        raise HTTPException(404)
    logic.cancel(b["token"])
    return {"ok": True}


@app.post("/api/admin/lost/{iid}/status")
async def admin_lost_status(iid: int, request: Request, _: bool = Depends(admin_ok)):
    s = (await request.json()).get("status")
    if s not in ("found", "claimed", "returned"):
        raise HTTPException(400)
    db.x("UPDATE lost_items SET status=? WHERE id=?", (s, iid))
    return {"ok": True}


@app.post("/api/admin/test-email")
async def admin_test_email(request: Request, _: bool = Depends(admin_ok)):
    to = (await request.json()).get("to", "")
    if "@" not in to:
        raise HTTPException(400, "email?")
    mid = mailer.send(to, "Test email – Smart Campus Room Assistant",
                      "If you can read this, email sending works.", kind="test")
    return {"ok": True, "id": mid}


# ------------------------------------------------------------------ pages
def page(name):
    return FileResponse(os.path.join(STATIC, name))


@app.get("/")
def p_index(): return page("index.html")


@app.get("/display/{room_id}")
def p_display(room_id: str): return page("display.html")


@app.get("/book/{room_id}")
def p_book(room_id: str): return page("book.html")


@app.get("/lost")
def p_lost(): return page("lost.html")


@app.get("/map")
def p_map(): return page("map.html")


@app.get("/admin")
def p_admin(): return page("admin.html")

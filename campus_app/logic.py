"""Booking rules, room status, the ghost-booking rule and lost-item handling."""
import os
from datetime import datetime, timedelta
import db, mailer, kiosk_link

MAX_HOURS = 4            # AAU library rule: max 4 consecutive hours
DAYS_AHEAD = 5           # bookable up to 5 days in advance
OPEN_H, CLOSE_H = 0, 24  # bookable 24/7, 30-min slots
WINDOW_S = 2              # each board result covers 2 s of CSI
EMPTY_WINDOWS_TO_RELEASE = 5    # 5 EMPTY windows in a row (10 s) during a booking -> release


def release_minutes():
    """Human text for the release time, e.g. '1 min 40 s' or '2 min'."""
    secs = EMPTY_WINDOWS_TO_RELEASE * WINDOW_S
    m, sec = divmod(secs, 60)
    return f"{sec} s" if not m else (f"{m} min {sec} s" if sec else f"{m} min")


def base_url():
    """Public link for QR codes and emails: set live (admin page / tunnel helper), else .env."""
    return (db.get_setting("public_url") or os.getenv("PUBLIC_BASE_URL") or "http://127.0.0.1:8000").rstrip("/")


def parse(s):
    return datetime.strptime(s[:16], "%Y-%m-%dT%H:%M")


def room(room_id):
    return db.q("SELECT * FROM rooms WHERE id=?", (room_id,), one=True)


def current_booking(room_id, at=None):
    at = db.iso(at or db.now())
    return db.q("SELECT * FROM bookings WHERE room_id=? AND status='active' AND start<=? AND end>? "
                "ORDER BY start LIMIT 1", (room_id, at, at), one=True)


def next_bookings(room_id, at=None, limit=4):
    at = at or db.now()
    end_of_day = db.iso(at.replace(hour=23, minute=59))
    return db.q("SELECT * FROM bookings WHERE room_id=? AND status='active' AND start>? AND start<=? "
                "ORDER BY start LIMIT ?", (room_id, db.iso(at), end_of_day, limit))


def public_booking(b):
    """Booking without email/token (for public pages)."""
    if not b:
        return None
    return {k: b.get(k) for k in ("id", "room_id", "title", "name", "start", "end", "status", "source", "released_at")}


def room_status(room_id):
    r = room(room_id)
    st = db.q("SELECT * FROM room_state WHERE room_id=?", (room_id,), one=True)
    cur = current_booking(room_id)
    has_sensor = bool(r["sensor"])
    fresh = bool(st and st["updated"] and datetime.now() - parse(st["updated"]) < timedelta(minutes=2))
    occ = st["occupied"] if (has_sensor and fresh) else None
    if cur and occ == 0:
        state, label = "ghost", f"Booked – nobody detected ({st['empty_stages']}/{EMPTY_WINDOWS_TO_RELEASE})"
    elif cur:
        state, label = "booked", "Booked" + (" – occupied" if occ == 1 else "")
    elif occ == 1:
        state, label = "walkin", "In use without booking"
    else:
        state, label = "free", "Free now"
    nxt = next_bookings(room_id)
    free_until = nxt[0]["start"] if (not cur and nxt) else None
    since = db.iso(db.now() - timedelta(seconds=120))
    recent = db.q("SELECT * FROM bookings WHERE room_id=? AND status='released' AND released_at>=? "
                  "ORDER BY released_at DESC, id DESC LIMIT 1", (room_id, since), one=True)
    hold = st["hold_until"] if st and st.get("hold_until") and st["hold_until"] > datetime.now().strftime("%Y-%m-%dT%H:%M:%S") else None
    return {
        "room": r, "state": state, "label": label, "current": public_booking(cur),
        "recent_release": public_booking(recent), "hold_until": hold,
        "next": [public_booking(b) for b in nxt], "free_until": free_until,
        "sensor": {"present": has_sensor, "online": fresh, "occupied": occ,
                   "p30": st["p30"] if st else None, "empty_windows": st["empty_stages"] if st else 0,
                   "updated": st["updated"] if st else None},
    }


# ---------------------------------------------------------------- booking rules
class BookingError(ValueError):
    pass


def validate_and_create(room_id, title, name, email, start, end, source="web"):
    if not room(room_id):
        raise BookingError("Unknown room.")
    title, name, email = title.strip()[:80], name.strip()[:60], email.strip()[:120]
    if not title or not name or "@" not in email:
        raise BookingError("Please enter a title, your name and a valid email.")
    s, e = parse(start), parse(end)
    n = db.now()
    if s.minute % 30 or e.minute % 30:
        raise BookingError("Bookings use 30-minute slots.")
    if e <= s:
        raise BookingError("The end must be after the start.")
    if (e - s) > timedelta(hours=MAX_HOURS):
        raise BookingError(f"Maximum {MAX_HOURS} hours per booking.")
    if e <= n:
        raise BookingError("That time is already over.")
    if s.date() > (n + timedelta(days=DAYS_AHEAD)).date():
        raise BookingError(f"You can book at most {DAYS_AHEAD} days ahead.")
    # bookable 24/7; a booking may run past midnight (still max MAX_HOURS)
    clash = db.q("SELECT title, start, end FROM bookings WHERE room_id=? AND status='active' "
                 "AND start<? AND end>?", (room_id, db.iso(e), db.iso(s)), one=True)
    if clash:
        raise BookingError(f"Already booked {clash['start'][11:]}–{clash['end'][11:]}.")
    bid = db.add_booking(room_id, title, name, email, s, e, source)
    b = db.q("SELECT * FROM bookings WHERE id=?", (bid,), one=True)
    r = room(room_id)
    db.log_event(room_id, "booking", f"{name} booked {r['name']} {b['start'][11:]}–{b['end'][11:]} ({source})")
    mailer.send(email, f"Booking confirmed: {r['name']}, {fmt_range(b)}",
                f"Hi {name},\n\nyour booking is confirmed.\n\nRoom: {r['name']} ({r['location']})\n"
                f"When: {fmt_range(b)}\nTitle: {title}\n\n"
                f"Please note: rooms are monitored by a privacy-friendly Wi-Fi sensor. If nobody is in the room for "
                f"{release_minutes()} during your booking, it is released "
                f"automatically so others can use it.\n\nCan't make it? Cancel here: "
                f"{base_url()}/cancel/{b['token']}\n\nSmart Campus Room Assistant", kind="confirmation")
    return b


def fmt_range(b):
    s, e = parse(b["start"]), parse(b["end"])
    return f"{s.strftime('%a %d.%m.%Y %H:%M')}–{e.strftime('%H:%M')}"


def cancel(token):
    b = db.q("SELECT * FROM bookings WHERE token=?", (token,), one=True)
    if not b or b["status"] != "active":
        return b, False
    db.x("UPDATE bookings SET status='cancelled' WHERE id=?", (b["id"],))
    db.log_event(b["room_id"], "cancel", f"{b['name']} cancelled {fmt_range(b)}")
    return b, True


# ---------------------------------------------------------------- board results -> ghost rule
def board_room():
    """The room the (single) board is installed in – chosen on the admin page."""
    return db.q("SELECT * FROM rooms WHERE sensor IS NOT NULL ORDER BY rowid LIMIT 1", one=True)


def lookup_room(code):
    """Room id from the request, or else the board's room (the board always sends its sketch ROOM)."""
    return db.q("SELECT * FROM rooms WHERE id=?", (code,), one=True) or board_room()


def set_board_room(room_id):
    old = board_room()
    db.x("UPDATE rooms SET sensor=NULL")
    db.x("UPDATE rooms SET sensor='board' WHERE id=?", (room_id,))
    for rid in {room_id, old["id"] if old else room_id}:
        db.x("UPDATE room_state SET occupied=NULL, p30=NULL, empty_stages=0, stage_windows=0, stage_psum=0, "
             "last_stage=NULL, tracked_booking=NULL, updated=NULL WHERE room_id=?", (rid,))
    new = room(room_id)
    db.log_event(room_id, "scenario", f"Board moved to {new['name']}" + (f" (was {old['name']})" if old else ""))


def board_result(room_code, r):
    """Called for every board result (one per 2-s window). Counts consecutive windows in which the board says
    EMPTY; after EMPTY_WINDOWS_TO_RELEASE in a row during an active booking, the booking is released and the
    booker is emailed. The readings go to the room chosen on the admin page (room_code is ignored)."""
    rm = board_room()
    if not rm:
        return None
    rid = rm["id"]
    st = db.q("SELECT * FROM room_state WHERE room_id=?", (rid,), one=True)
    ts = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    occ = r.get("occupied")
    occ = None if occ is None or occ < 0 else int(occ)
    empty_windows, last, tracked = st["empty_stages"], st["last_stage"], st["tracked_booking"]
    cur = current_booking(rid)
    if (cur["id"] if cur else None) != tracked:          # a new booking started: count from zero
        empty_windows, tracked = 0, (cur["id"] if cur else None)
    released = None
    if occ == 0:
        empty_windows += 1
        if last != "empty":
            db.log_event(rid, "empty", f"{rm['name']}: no presence detected")
        last = "empty"
    elif occ == 1:
        if last == "empty":
            db.log_event(rid, "occupied", f"{rm['name']}: presence detected again")
        empty_windows, last = 0, "occupied"
    if st.get("hold_until") and st["hold_until"] > ts:  # someone tapped "I'm still here": don't count
        empty_windows = 0
    if cur and empty_windows >= EMPTY_WINDOWS_TO_RELEASE:
        released = release_ghost(cur, rm)
        tracked, empty_windows = None, 0
    db.x("UPDATE room_state SET occupied=?, p30=?, feature=?, empty_stages=?, last_stage=?, tracked_booking=?, "
         "updated=?, scenario=? WHERE room_id=?",
         (occ, r.get("p30"), r.get("feature"), empty_windows, last, tracked, ts, r.get("scenario"), rid))
    kiosk_link.update(rid, occ, r.get("p30"))   # camera side: "room became empty" (off unless KIOSK_URL is set)
    return released


HOLD_MINUTES = 10


def still_here(room_id):
    """'I'm still here' on the door display: keep the booking, ignore 'empty' for HOLD_MINUTES."""
    until = (datetime.now() + timedelta(minutes=HOLD_MINUTES)).strftime("%Y-%m-%dT%H:%M:%S")
    db.x("UPDATE room_state SET hold_until=?, empty_stages=0 WHERE room_id=?", (until, room_id))
    db.log_event(room_id, "still", f"{room(room_id)['name']}: someone tapped 'I'm still here' – booking kept "
                                   f"for {HOLD_MINUTES} min")
    return until


def stats():
    """Impact numbers for today."""
    day = db.iso(db.now().replace(hour=0, minute=0))
    rel = db.q("SELECT * FROM bookings WHERE status='released' AND released_at>=?", (day,))
    freed = sum(max(0, (parse(b["end"]) - parse(b["released_at"])).total_seconds()) for b in rel) / 3600
    return {"ghosts_today": len(rel), "hours_freed": round(freed, 1),
            "bookings_today": db.q("SELECT count(*) n FROM bookings WHERE start>=? AND status!='cancelled'",
                                   (day,), one=True)["n"],
            "lost_open": db.q("SELECT count(*) n FROM lost_items WHERE status='found'", one=True)["n"]}


def release_ghost(b, rm):
    n = db.iso(db.now())
    db.x("UPDATE bookings SET status='released', released_at=? WHERE id=?", (n, b["id"]))
    mins = release_minutes()
    db.log_event(rm["id"], "ghost", f"Ghost booking released: {rm['name']} '{b['title']}' by {b['name']} "
                                    f"(nobody detected for {mins})")
    mailer.send(b["email"], f"Your booking of {rm['name']} was released",
                f"Hi {b['name']},\n\nyour booking '{b['title']}' in {rm['name']} ({fmt_range(b)}) was released "
                f"because the room sensor detected nobody for {mins} in a row.\n\n"
                f"The room is now shown as free so other students can use it.\n"
                f"If you still need a room, book again here: {base_url()}/book/{rm['id']}\n\n"
                f"Smart Campus Room Assistant", kind="ghost")
    return b["id"]


# ---------------------------------------------------------------- lost items
def last_booking_before(room_id, ts):
    return db.q("SELECT * FROM bookings WHERE room_id=? AND status IN ('active','released') AND start<=? "
                "ORDER BY start DESC LIMIT 1", (room_id, ts[:16]), one=True)


def add_lost_item(room_id, image, label=None, confidence=None, notify=True):
    ts = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    b = last_booking_before(room_id, ts)
    label = (label or "unidentified item").strip()[:60]
    iid = db.x("INSERT INTO lost_items (room_id, ts, label, confidence, image, booking_id) VALUES (?,?,?,?,?,?)",
               (room_id, ts, label, confidence, image, b["id"] if b else None))
    rm = room(room_id)
    db.log_event(room_id, "lost", f"Possible lost item in {rm['name']}: {label}")
    if notify and b:
        mailer.send(b["email"], f"Did you leave something in {rm['name']}?",
                    f"Hi {b['name']},\n\nafter your booking '{b['title']}' ({fmt_range(b)}) the room camera noticed "
                    f"something left behind in {rm['name']}.\nThe photo is attached, please check if it is yours.\n\n"
                    f"If it's yours, mark it here and pick it up: {base_url()}/lost#item-{iid}\n\n"
                    f"Smart Campus Room Assistant", kind="lost", attachment=image)
    return iid


def reset_demo(uploads_dir):
    """Fresh start for the demo: no bookings, lost items, emails, events or uploaded pictures, then the pre-booked calendar again."""
    removed = 0
    for fn in os.listdir(uploads_dir) if os.path.isdir(uploads_dir) else []:
        fp = os.path.join(uploads_dir, fn)
        if os.path.isfile(fp):
            os.remove(fp); removed += 1
    for table in ("lost_items", "emails", "events", "bookings"):
        db.x(f"DELETE FROM {table}")
    db.x("UPDATE room_state SET empty_stages=0, stage_windows=0, stage_psum=0, tracked_booking=NULL, hold_until=NULL")
    kiosk_link.reset()
    db.seed()
    db.log_event(None, "scenario", "Demo reset: fresh calendar")
    return {"ok": True, "uploads_removed": removed}

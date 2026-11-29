"""
Forwards the CSI board's room decision to the kiosk (lanes/software/kiosk_server.py, POST /api/room_state)
as a SPEC room_state. This server owns the MQTT link; the kiosk never talks to MQTT.

Off unless KIOSK_URL is set (e.g. http://127.0.0.1:8080). KIOSK_ROOM_MAP maps room ids: "z-1-09=K1.07,z-1-08=K1.03".
Sent when the state changes and once per new empty minute, so the kiosk sees `camera` turn "open"
after CAMERA_AFTER_MIN empty minutes (SPEC camera rule: 10). Sending runs in a thread and never blocks the ghost rule.
"""
import json, os, threading, time, urllib.request

CAMERA_AFTER_MIN = int(os.getenv("CAMERA_AFTER_MIN", "10"))
_since, _last = {}, {}          # room -> time it became empty, room -> (state, minutes) last sent


def reset():
    _since.clear(); _last.clear()


def room_map():
    pairs = (p.split("=", 1) for p in os.getenv("KIOSK_ROOM_MAP", "").split(",") if "=" in p)
    return {a.strip(): b.strip() for a, b in pairs}


def _post(url, msg):
    def go():
        try:
            req = urllib.request.Request(url, json.dumps(msg).encode(), {"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=3).read()
        except Exception:  # noqa: BLE001 – kiosk down: the website keeps working
            pass
    threading.Thread(target=go, daemon=True).start()


def update(room_id, occupied, p30, now=None):
    """Call for every board result. Returns the message sent, or None."""
    base = os.getenv("KIOSK_URL", "").rstrip("/")
    if not base or occupied is None:
        return None
    now = time.time() if now is None else now
    if occupied:
        _since.pop(room_id, None)
        state, mins = "occupied", 0
    else:
        mins = int((now - _since.setdefault(room_id, now)) // 60)
        state = "empty"
    if _last.get(room_id) == (state, mins):
        return None
    _last[room_id] = (state, mins)
    p = 0.5 if p30 is None else min(1.0, max(0.0, float(p30)))
    msg = {"room_id": room_map().get(room_id, room_id), "state": state, "wifi_vote": state,
           "radar_vote": "unavailable", "confidence": round(p if occupied else 1 - p, 2), "empty_minutes": mins,
           "camera": "open" if state == "empty" and mins >= CAMERA_AFTER_MIN else "locked",
           "source": "sim"}    # the CSI is replayed recordings, so always "sim"
    _post(base + "/api/room_state", msg)
    return msg

"""Run the board logic against the kiosk site, with fixed-camera test scenes.

SIMULATED: sensor votes (a script) and the person detector (uses the scene's known label).
REAL: the logic in board_logic.py, the picture difference, the crop, the HTTP calls to the site.

    python3 board/board_sim.py http://localhost:8080
"""
import base64
import json
import os
import sys
import urllib.request

import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import board_logic as B  # noqa: E402

W, H = 160, 120
DATA = os.path.join(os.path.dirname(HERE), "testdata")


def gray(im):
    return cv2.GaussianBlur(cv2.cvtColor(cv2.resize(im, (W, H), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY), (3, 3), 0).tobytes()


def post(url, obj):
    req = urllib.request.Request(url, json.dumps(obj).encode(), {"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req).read())


def run_scene(url, s, room="K1.07", to_guard=False):
    """One empty room for 12 minutes, camera opens at minute 10. Returns the events sent."""
    base = cv2.imread(os.path.join(DATA, s["base"]))
    scene = cv2.imread(os.path.join(DATA, s["photo"]))
    node = B.BoardNode(room, gray(base), W, H, grab=lambda: gray(scene), person_fn=lambda f: s["tag"].startswith("person"))
    sent = []
    for t in range(0, 721, 60):
        for e in node.step(t, "empty", "empty"):
            if e["type"] == "room_state":
                post(url + "/api/room_state", dict(e, source="sim"))
            elif e["type"] == "object_flag":
                x, y, w, h = e["box"]
                sx, sy = scene.shape[1] / W, scene.shape[0] / H
                crop = scene[int(y * sy):int((y + h) * sy), int(x * sx):int((x + w) * sx)]
                jpg = cv2.imencode(".jpg", crop)[1].tobytes()
                flag = {k: e[k] for k in ("room_id", "label", "x_m", "y_m", "photo_deleted")}
                flag.update(object_id=f"{s['tag']}-brd", first_seen="2026-11-28T09:20:00Z", source="sim")
                post(url + "/api/flag", {"flag": flag, "crop": "data:image/jpeg;base64," + base64.b64encode(jpg).decode(),
                                          "to_guard": to_guard})
            sent.append((t, e["type"]))
    return sent


def run_door(url, s, press_at, room="K1.07"):
    """Camera next to the door. The room is empty from minute 0, a person presses the button at press_at seconds.
    Returns photo_refused, photo_discarded or the kiosk answer status (stored / no_item)."""
    scene = cv2.imread(os.path.join(DATA, s["photo"]))
    node = B.DoorNode(room, grab=lambda: scene, face_fn=lambda f: s["tag"].startswith("person"))  # face stub: SIMULATED
    for t in range(0, press_at, 60):
        post(url + "/api/room_state", dict(node.step(t, "empty", "empty"), source="sim"))
    post(url + "/api/room_state", dict(node.step(press_at, "empty", "empty"), source="sim"))
    ev = node.press(press_at)
    if ev["type"] != "photo_ready":
        return ev["type"]
    jpg = cv2.imencode(".jpg", ev["frame"])[1].tobytes()
    r = post(url + "/api/found", {"image": "data:image/jpeg;base64," + base64.b64encode(jpg).decode(), "room": room})
    return r["status"]


if __name__ == "__main__":
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tests"))
    from test_finder import M
    for s in M["scenes"]:
        print(s["tag"], [k for _, k in run_scene(sys.argv[1], s) if k != "room_state"])

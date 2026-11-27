"""Build dist/index.html: site.html with the demo data embedded (one self-contained file).

Data follows the SPEC contracts: room_state, booking, object_flag. Sensor values are simulated and labelled so.
Item flags and crops come from lane software (data/object_flag.jsonl and data/crops/).
"""
import base64
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")

# demo clock: Sat 2026-11-28 14:22 Vienna time (13:22 UTC)
NOW = "2026-11-28T13:22:00Z"


def rs(room, state, wifi, radar, conf, mins):  # room_state contract
    return {"room_id": room, "state": state, "wifi_vote": wifi, "radar_vote": radar, "confidence": conf, "empty_minutes": mins}


ROOMS = [
    {"id": "K1.03", "floor": 1, "capacity": 24, "state": rs("K1.03", "occupied", "occupied", "occupied", 0.96, 0)},
    {"id": "K1.05", "floor": 1, "capacity": 12, "state": rs("K1.05", "empty", "empty", "empty", 0.93, 95)},
    {"id": "K1.07", "floor": 1, "capacity": 18, "state": rs("K1.07", "empty", "empty", "empty", 0.91, 22)},
    {"id": "K1.09", "floor": 1, "capacity": 10, "state": rs("K1.09", "occupied", "empty", "occupied", 0.84, 0)},
    {"id": "K2.11", "floor": 2, "capacity": 30, "state": rs("K2.11", "empty", "empty", "empty", 0.9, 40)},
    {"id": "K2.13", "floor": 2, "capacity": 8, "state": rs("K2.13", "occupied", "occupied", "occupied", 0.95, 0)},
]


def bk(room, a, b, who):  # booking contract (UTC)
    return {"room_id": room, "start": f"2026-11-28T{a}:00Z", "end": f"2026-11-28T{b}:00Z", "booked_by": who}


BOOKINGS = [
    bk("K1.03", "12:00", "14:00", "c07e"), bk("K1.07", "13:00", "15:00", "a91f"), bk("K1.07", "08:00", "10:00", "5d20"),
    bk("K1.09", "13:00", "14:30", "e3b8"), bk("K2.11", "14:00", "16:00", "77ac"), bk("K1.05", "08:30", "09:30", "19fd"),
]


def flags():
    out = []
    for line in open(os.path.join(D, "object_flag.jsonl")):
        f = json.loads(line)
        raw = open(os.path.join(D, f["crop_path"]), "rb").read()
        f["crop_data"] = "data:image/jpeg;base64," + base64.b64encode(raw).decode()
        out.append(f)
    return out


def main():
    data = {"now": NOW, "rooms": ROOMS, "bookings": BOOKINGS, "object_flags": flags()}
    html = open(os.path.join(HERE, "site.html")).read().replace("/*__DATA__*/{}", json.dumps(data))
    os.makedirs(os.path.join(HERE, "dist"), exist_ok=True)
    open(os.path.join(HERE, "dist", "index.html"), "w").write(html)
    print("dist/index.html", len(html) // 1024, "KB")


if __name__ == "__main__":
    main()

"""Draws how the room board connects, twice: static (numbered) and animated (packets travel).
Run: python3 make_diagram.py   ->  diagram/board-connections-static.svg and -animated.svg"""
import os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "diagram")
C = {"bg": "#0f1419", "card": "#1a2129", "line": "#3a4652", "tx": "#e8edf2", "mu": "#8fa0b0",
     "wifi": "#4cc9f0", "pic": "#ffb454", "book": "#b388ff", "alert": "#ff6b6b", "ok": "#3ddc97"}
# (number, points, colour, slot in the animation loop)
FLOWS = [
    (1, [(210, 205), (280, 205)], C["wifi"], (0.00, 0.08)),
    (2, [(920, 180), (820, 180)], C["book"], (0.10, 0.17)),
    (2, [(600, 320), (500, 320)], C["book"], (0.17, 0.26)),
    (3, [(210, 355), (280, 355)], C["pic"], (0.30, 0.37)),
    (4, [(500, 250), (600, 250)], C["pic"], (0.40, 0.48)),
    (5, [(820, 325), (920, 325)], C["alert"], (0.52, 0.60)),
    (5, [(820, 400), (920, 400)], C["alert"], (0.52, 0.60)),
]
LEGEND = [(1, C["wifi"], "Wi-Fi tells: room empty or busy"), (2, C["book"], "Booking: when it ends"),
          (3, C["pic"], "Camera: before and after photo"), (4, C["pic"], "Board sends the item crop only"),
          (5, C["alert"], "Guard alert and email to booker")]
CAPTION = {1: "Wi-Fi tells the board: room empty or busy", 2: "Booking tells the board: when it ends",
           3: "Camera: before and after photo", 4: "Board sends only the item crop",
           5: "Guard gets an alert, booker gets an email"}
CAP_SLOT = {1: (0.00, 0.09), 2: (0.10, 0.27), 3: (0.30, 0.38), 4: (0.40, 0.49), 5: (0.52, 0.61)}
T = 20.0


def card(x, y, w, h, title, icon, sub="", col=None):
    s = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="18" fill="{C["card"]}" stroke="{col or C["line"]}" stroke-width="3"/>'
    s += f'<text x="{x + w / 2}" y="{y + 46}" font-size="40" text-anchor="middle">{icon}</text>'
    s += f'<text x="{x + w / 2}" y="{y + 80}" font-size="24" font-weight="700" fill="{C["tx"]}" text-anchor="middle">{title}</text>'
    if sub:
        s += f'<text x="{x + w / 2}" y="{y + 103}" font-size="17" fill="{C["mu"]}" text-anchor="middle">{sub}</text>'
    return s


def path(pts):
    return "M" + " L".join(f"{x},{y}" for x, y in pts)


def build(animated):
    W, H = 1280, 720
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="system-ui,Segoe UI,Arial,sans-serif">',
         f'<rect width="{W}" height="{H}" fill="{C["bg"]}"/>',
         f'<text x="40" y="56" font-size="34" font-weight="800" fill="{C["tx"]}">The room board and its connections</text>',
         f'<text x="40" y="88" font-size="19" fill="{C["mu"]}">Sensors and booking simulated, detection logic real</text>',
         f'<rect x="30" y="115" width="500" height="320" rx="26" fill="none" stroke="{C["line"]}" stroke-width="3" stroke-dasharray="10 8"/>',
         f'<text x="48" y="140" font-size="18" font-weight="700" fill="{C["mu"]}">ROOM</text>']
    o.append(card(50, 150, 160, 115, "Wi-Fi", "📶", "empty or busy", C["wifi"]))
    o.append(card(50, 300, 160, 115, "Camera", "📷", "0.3 MP", C["pic"]))
    # board
    o.append(f'<rect x="280" y="150" width="220" height="265" rx="18" fill="{C["card"]}" stroke="{C["ok"]}" stroke-width="3"/>')
    o.append(f'<text x="390" y="215" font-size="46" text-anchor="middle">🧠</text>')
    o.append(f'<text x="390" y="258" font-size="28" font-weight="800" fill="{C["tx"]}" text-anchor="middle">Board</text>')
    o.append(f'<text x="390" y="284" font-size="17" fill="{C["mu"]}" text-anchor="middle">ESP32-S3</text>')
    o.append(f'<text x="390" y="338" font-size="19" fill="{C["tx"]}" text-anchor="middle">finds the new item</text>')
    o.append(f'<text x="390" y="366" font-size="19" fill="{C["tx"]}" text-anchor="middle">keeps no photo</text>')
    # server, booking, guard, email
    o.append(f'<rect x="600" y="150" width="220" height="265" rx="18" fill="{C["card"]}" stroke="{C["ok"]}" stroke-width="3"/>')
    o.append(f'<text x="710" y="230" font-size="46" text-anchor="middle">🖥️</text>')
    o.append(f'<text x="710" y="274" font-size="28" font-weight="800" fill="{C["tx"]}" text-anchor="middle">Server</text>')
    o.append(f'<text x="710" y="300" font-size="17" fill="{C["mu"]}" text-anchor="middle">on the laptop</text>')
    o.append(card(920, 130, 320, 115, "Booking", "📅", "simulated", C["book"]))
    o.append(card(920, 280, 320, 100, "Guard phone", "📱", "", C["alert"]).replace(f'y="{280 + 103}"', ""))
    o.append(card(920, 385, 320, 100, "Booker", "✉️", "", C["alert"]))
    for n, pts, col, _ in FLOWS:
        o.append(f'<path d="{path(pts)}" fill="none" stroke="{col}" stroke-width="7" stroke-linecap="round" opacity="0.6"/>')
        (px, py), (x, y) = pts[-2], pts[-1]
        ux = 1 if x > px else -1
        o.append(f'<polygon points="{x},{y} {x - 20 * ux},{y - 12} {x - 20 * ux},{y + 12}" fill="{col}"/>')
    if not animated:
        for n, pts, col, _ in FLOWS:
            if n == 5 and pts[0][1] == 400:
                continue
            mx, my = (pts[0][0] + pts[1][0]) / 2, pts[0][1]
            o.append(f'<circle cx="{mx}" cy="{my - 22}" r="16" fill="{col}"/><text x="{mx}" y="{my - 16}" font-size="19" font-weight="800" fill="#0f1419" text-anchor="middle">{n}</text>')
        for i, (n, col, label) in enumerate(LEGEND):
            x, y = 50 + (i % 2) * 620, 530 + (i // 2) * 62
            o.append(f'<circle cx="{x + 18}" cy="{y}" r="18" fill="{col}"/><text x="{x + 18}" y="{y + 7}" font-size="21" font-weight="800" fill="#0f1419" text-anchor="middle">{n}</text>')
            o.append(f'<text x="{x + 50}" y="{y + 8}" font-size="24" fill="{C["tx"]}">{label}</text>')
    else:
        for n, pts, col, (a, b) in FLOWS:
            kt, okt = f"0;{a};{b};1", f"0;{a};{a + 0.001};{b};{b + 0.001};1"
            o.append(f'<circle r="14" fill="#fff" stroke="{col}" stroke-width="7" opacity="0">'
                     f'<animateMotion dur="{T}s" repeatCount="indefinite" path="{path(pts)}" keyPoints="0;0;1;1" keyTimes="{kt}" calcMode="linear"/>'
                     f'<animate attributeName="opacity" dur="{T}s" repeatCount="indefinite" values="0;0;1;1;0;0" keyTimes="{okt}" calcMode="discrete"/></circle>')
        cols = {n: col for n, _, col, _ in FLOWS}
        for n, label in CAPTION.items():
            a, b = CAP_SLOT[n]
            ckt = f"0;{a};{a + 0.001};{b};{b + 0.001};1"
            o.append(f'<g opacity="0"><rect x="30" y="540" width="1210" height="90" rx="18" fill="{cols[n]}"/>'
                     f'<text x="70" y="598" font-size="40" font-weight="800" fill="#0f1419">{n}   {label}</text>'
                     f'<animate attributeName="opacity" dur="{T}s" repeatCount="indefinite" values="0;0;1;1;0;0" keyTimes="{ckt}" calcMode="discrete"/></g>')
    o.append("</svg>")
    return "\n".join(o)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for name, anim in (("board-connections-static.svg", False), ("board-connections-animated.svg", True)):
        open(os.path.join(OUT, name), "w").write(build(anim))
        print("wrote", name)

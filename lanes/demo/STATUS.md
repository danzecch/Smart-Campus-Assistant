# demo status (assistant, website, 3D map)
- done: one self-contained website (`dist/index.html`, 86 KB) with four views: rooms and bookings (timeline, ghost booking, release, booking form with clash check), lost and found (privacy pipeline strip, search by object and colour, claim with pick-up code), assistant (free text plus the three demo beats, one click each), 3D room map (drag to rotate, wheel to zoom, radar cone and Wi-Fi rings, item pins, simulated person). 48 checks pass in a real Chrome (contracts, three beats, booking, claim, map drawn, phone width).
- doing: nothing
- blocked: no real sensor data yet. Every sensor value, booking and the clock are simulated and labelled so on the page. Item pictures are real test photos from lane software.
- others can rely on: `python3 lanes/demo/build_site.py` rebuilds the page from `data/` (copy of lane software demo_output). To plug in real data, replace ROOMS and BOOKINGS in build_site.py with the real room_state and booking files.

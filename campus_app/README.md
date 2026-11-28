# Smart Campus Room Assistant: website

A room booking calendar modeled on the AAU library booking system (room cards, day grid with 30-min slots,
max 4 h, up to 5 days ahead), plus live presence from the Wi-Fi CSI board.

| Page | What |
|---|---|
| `/` | All rooms: live status cards + day calendar (Day / Week). Click a free slot to book. |
| `/display/<room>` | **Door display** for one room (tablet at the entrance): big status, today's bookings, sensor state, **QR code** |
| `/book/<room>` | Mobile booking page the QR code opens: "book now for 30 min … 4 h" |
| `/lost` | Lost & found: photos of items left in rooms, "This is mine" claim button |
| `/admin` | Backend: live sensor, ghost-rule progress, all bookings (cancel), **email outbox**, events, lost items, demo controls |

Rooms: Groupwork room 1–2, Smart Box 1–4 (AAU library) and Z.1.08–Z.1.12. **The board/sensor is in Z.1.09.**

## How the pieces connect
- The **board** talks to this server exactly as before: `GET /window` (recorded CSI), `POST /result` (its decision).
  This server replaces `csi_ml/velxio_test/replay_server.py`, so use **one** server and one tunnel.
- **Ghost-booking rule:** every board result covers a 2-s window. **5 windows in a row where the board says EMPTY**
  during an active booking (10 s) → booking released, room shows free, the booker gets an email.
  Change `EMPTY_WINDOWS_TO_RELEASE` in `logic.py`. Released bookings stay on the calendar, crossed out, with the release time.
- **Lost item:** the board (later) or the admin page uploads a photo crop → `POST /api/lost-items`.
  The person who booked the room last gets an email **with the photo**; the item appears on `/lost`.
- **Emails:** confirmation (with cancel link), ghost release, lost item, claim. Everything shows in the admin outbox.
  Demo bookings use `example.com` and are never mailed.

## Run
```bash
cd campus_app
cp .env.example .env        # then fill in SMTP + PUBLIC_BASE_URL
../.venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8000
```
Open http://127.0.0.1:8000. If `.venv` is missing: `python3 -m venv ../.venv && ../.venv/bin/pip install -r requirements.txt`.

Demo flow: open `/display/z-1-09` (booked now) and `/admin` → in Admin click **Empty room** → the board reports empty
→ after 5 empty windows (10 s) the booking is released, the door display turns green, and the release email appears in the outbox.
Then upload a photo under "Upload a test lost item" → it appears on `/lost` and the booker gets the photo by email.

Database: `data/campus.db` (delete it to start fresh with new demo bookings). Photos: `data/uploads/`.

## Tested (laptop, with the stand-in board `sim_device.py`)
- Ghost rule end to end: empty CSI → 5 empty windows → booking released, email logged.
- Booking rules: overlap, > 4 h, > 5 days ahead, 30-min slots all rejected; QR booking works; cancel link works.
- Lost item upload → linked to the last booking → email with photo; claim works once.
- Not tested: real SMTP delivery (needs your account in `.env`), the real Velxio board against this server.

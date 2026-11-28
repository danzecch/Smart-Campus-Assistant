"""SQLite storage: schema, seed data and small helpers."""
import os, sqlite3, threading, secrets
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.getenv("CAMPUS_DB") or os.path.join(HERE, "data", "campus.db")
_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS rooms (
  id TEXT PRIMARY KEY,            -- url-safe id, e.g. z-1-09
  name TEXT NOT NULL,             -- display name, e.g. Z.1.09
  area TEXT NOT NULL,             -- group heading
  location TEXT NOT NULL,         -- e.g. 'Library E3' / 'Building Z, floor 1'
  capacity INTEGER NOT NULL,
  sensor TEXT                     -- room code the board reports with (ROOM in the sketch), or NULL
);
CREATE TABLE IF NOT EXISTS bookings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  room_id TEXT NOT NULL REFERENCES rooms(id),
  title TEXT NOT NULL,
  name TEXT NOT NULL,
  email TEXT NOT NULL,
  start TEXT NOT NULL,            -- local time 'YYYY-MM-DDTHH:MM'
  end TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'active',   -- active | released (ghost) | cancelled
  source TEXT NOT NULL DEFAULT 'web',      -- web | qr | demo
  token TEXT NOT NULL,            -- secret for the cancel link
  created TEXT NOT NULL,
  released_at TEXT
);
CREATE TABLE IF NOT EXISTS room_state (
  room_id TEXT PRIMARY KEY REFERENCES rooms(id),
  occupied INTEGER,               -- latest board decision: 1 / 0 / NULL unknown
  p30 REAL, feature REAL,
  empty_stages INTEGER NOT NULL DEFAULT 0,   -- consecutive empty 30-s stages
  stage_windows INTEGER NOT NULL DEFAULT 0,  -- windows collected in the current stage
  stage_psum REAL NOT NULL DEFAULT 0,
  last_stage TEXT,                -- 'empty' | 'occupied'
  tracked_booking INTEGER,        -- booking the empty-stage counter belongs to
  updated TEXT,
  scenario TEXT
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL, room_id TEXT, kind TEXT NOT NULL, message TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS lost_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  room_id TEXT NOT NULL REFERENCES rooms(id),
  ts TEXT NOT NULL,
  label TEXT NOT NULL DEFAULT 'unidentified item',
  confidence REAL,
  image TEXT,                     -- file name in data/uploads
  status TEXT NOT NULL DEFAULT 'found',    -- found | claimed | returned
  booking_id INTEGER REFERENCES bookings(id),   -- the booking that probably left it
  claimed_by TEXT, claimed_at TEXT
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS emails (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL, to_addr TEXT NOT NULL, subject TEXT NOT NULL, body TEXT NOT NULL,
  attachment TEXT, kind TEXT, status TEXT NOT NULL, error TEXT
);
"""

ROOMS = [
    # AAU library teamwork rooms (names / capacities as on the AAU library booking page)
    ("groupwork-1", "Groupwork room 1", "Library – group rooms & Smart Boxes", "Library E3", 12, None),
    ("groupwork-2", "Groupwork room 2", "Library – group rooms & Smart Boxes", "Library E2", 15, None),
    ("smartbox-1", "Smart Box 1", "Library – group rooms & Smart Boxes", "Library E3", 2, None),
    ("smartbox-2", "Smart Box 2", "Library – group rooms & Smart Boxes", "Library E3", 2, None),
    ("smartbox-3", "Smart Box 3", "Library – group rooms & Smart Boxes", "Library E3, barrier-free", 4, None),
    ("smartbox-4", "Smart Box 4", "Library – group rooms & Smart Boxes", "Library E2", 4, None),
    # Building Z, floor 1 (from the challenge slide); the board sits in Z.1.09
    ("z-1-08", "Z.1.08", "Building Z – floor 1", "Building Z, floor 1", 30, None),
    ("z-1-09", "Z.1.09", "Building Z – floor 1", "Building Z, floor 1", 24, "Z.1.09"),
    ("z-1-10", "Z.1.10", "Building Z – floor 1", "Building Z, floor 1", 20, None),
    ("z-1-11", "Z.1.11", "Building Z – floor 1", "Building Z, floor 1", 20, None),
    ("z-1-12", "Z.1.12", "Building Z – floor 1", "Building Z, floor 1", 16, None),
]


def now():
    return datetime.now().replace(second=0, microsecond=0)


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M")


def connect():
    c = sqlite3.connect(DB_PATH, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


_conn = None


def conn():
    global _conn
    if _conn is None:
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        _conn = connect()
    return _conn


def q(sql, args=(), one=False):
    with _lock:
        cur = conn().execute(sql, args)
        rows = [dict(r) for r in cur.fetchall()]
    return (rows[0] if rows else None) if one else rows


def x(sql, args=()):
    with _lock:
        cur = conn().execute(sql, args)
        conn().commit()
        return cur.lastrowid


def log_event(room_id, kind, message):
    x("INSERT INTO events (ts, room_id, kind, message) VALUES (?,?,?,?)",
      (datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), room_id, kind, message))


def init(seed_demo=True):
    with _lock:
        conn().executescript(SCHEMA)
        conn().commit()
        try:                                   # added later: "I'm still here" hold on the door display
            conn().execute("ALTER TABLE room_state ADD COLUMN hold_until TEXT"); conn().commit()
        except Exception:  # noqa: BLE001 – column already exists
            pass
    for r in ROOMS:
        x("INSERT OR IGNORE INTO rooms (id, name, area, location, capacity, sensor) VALUES (?,?,?,?,?,?)", r)
        x("INSERT OR IGNORE INTO room_state (room_id) VALUES (?)", (r[0],))
    if seed_demo and not q("SELECT 1 FROM bookings LIMIT 1"):
        seed()


def seed():
    """Demo bookings for today (example.com addresses are never emailed)."""
    t = now()
    day = t.replace(hour=0, minute=0)
    slot = t.replace(minute=0 if t.minute < 30 else 30)
    demo = [
        ("groupwork-1", "Statistics study group", 8, 0, 4),
        ("groupwork-1", "Thesis meeting", 14, 0, 2),
        ("groupwork-2", "Online seminar", 9, 0, 2),
        ("smartbox-1", "Exam prep", 10, 0, 3),
        ("smartbox-3", "Group work – hackathon", 13, 30, 4),
        ("z-1-08", "Tutorial Algorithms", 8, 0, 3),
        ("z-1-08", "Robotics club", 16, 0, 2),
        ("z-1-10", "Language tandem", 11, 0, 1.5),
        ("z-1-11", "Lecture rehearsal", 12, 0, 2),
    ]
    for room, title, h, m, dur in demo:
        s = day + timedelta(hours=h, minutes=m)
        add_booking(room, title, "Demo user", "demo@example.com", s, s + timedelta(hours=dur), "demo")
    # the sensor room: booked right now -> the board can turn it into a ghost booking
    add_booking("z-1-09", "Project meeting (demo ghost booking)", "Demo user", "demo@example.com",
                slot - timedelta(minutes=30), slot + timedelta(hours=2), "demo")


def add_booking(room_id, title, name, email, start, end, source="web"):
    return x("INSERT INTO bookings (room_id, title, name, email, start, end, source, token, created) "
             "VALUES (?,?,?,?,?,?,?,?,?)",
             (room_id, title, name, email, iso(start), iso(end), source, secrets.token_urlsafe(16), iso(now())))


def get_setting(key, default=None):
    r = q("SELECT value FROM settings WHERE key=?", (key,), one=True)
    return r["value"] if r else default


def set_setting(key, value):
    x("INSERT INTO settings (key, value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))

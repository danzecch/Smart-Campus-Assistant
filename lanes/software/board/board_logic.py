"""Logic that belongs ON the board (PSOC Edge E84 or the Velxio ESP32-S3 simulator).

Plain Python, no libraries, integers and byte arrays only, so it ports line by line to C.
 1. two sensors vote (Wi-Fi + radar), unsure means "someone is there"
 2. the camera opens only after 10 minutes empty
 3. a photo with a person is dropped at once
 4. a new object = block-wise difference to the morning (reference) photo, light changes ignored
 5. only a box (later the crop) leaves the board, the full photo is dropped
Simulated here: sensor votes come from the caller, person_fn is a stub for the NPU person detector.
"""
EMPTY_SECONDS = 600
BLOCK = 4          # pixels per block side on the small grayscale frame
THRESH = 28        # brightness change per block that counts as different
MIN_BLOCKS = 3     # smaller changes are noise
ROOM_W_M, ROOM_D_M = 6.0, 5.0   # assumed room size, simulated mapping from picture to metres


def vote(wifi: str, radar: str):
    if "occupied" in (wifi, radar):
        return "occupied", 0.9
    if wifi == "empty" and radar == "empty":
        return "empty", 0.95
    if "empty" in (wifi, radar):
        return "empty", 0.6
    return "occupied", 0.3  # nothing known: fail closed


def _block_means(f, w, h):
    bw, bh = w // BLOCK, h // BLOCK
    out = [0] * (bw * bh)
    for by in range(bh):
        for bx in range(bw):
            s = 0
            for j in range(BLOCK):
                row = (by * BLOCK + j) * w + bx * BLOCK
                for i in range(BLOCK):
                    s += f[row + i]
            out[by * bw + bx] = s // (BLOCK * BLOCK)
    return out, bw, bh


def _med(v):
    return sorted(v)[len(v) // 2]


def _remove_light(d, bw, bh):
    """Lights on/off, sun, a lamp on one side: each is a smooth shift over the picture.
    Take away the median of every column, then of every row. A small item is not the median of its line."""
    for x in range(bw):
        m = _med([d[y * bw + x] for y in range(bh)])
        for y in range(bh):
            d[y * bw + x] -= m
    for y in range(bh):
        m = _med(d[y * bw:(y + 1) * bw])
        for x in range(bw):
            d[y * bw + x] -= m
    return d


MAX_ITEMS = 4   # several things can be left at once; more than this is a mess, not items


def changed_boxes(ref, cur, w, h):
    """[(x, y, w, h), ...] in pixels, one box per group of new blocks, largest first, at most MAX_ITEMS."""
    a, bw, bh = _block_means(ref, w, h)
    b, _, _ = _block_means(cur, w, h)
    d = [b[i] - a[i] for i in range(len(a))]
    d = _remove_light(d, bw, bh)
    hit = {(i % bw, i // bw) for i, v in enumerate(d) if abs(v) > THRESH}
    groups = []
    for seed in sorted(hit, key=lambda p: (p[1], p[0])):   # row by row, so the order is the same as the C++ port
        if seed not in hit:
            continue
        hit.remove(seed)
        stack, grp = [seed], []
        while stack:
            x, y = stack.pop(); grp.append((x, y))
            for nb in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if nb in hit:
                    hit.remove(nb); stack.append(nb)
        if len(grp) >= MIN_BLOCKS:
            groups.append(grp)
    groups.sort(key=len, reverse=True)
    out = []
    for g in groups[:MAX_ITEMS]:
        x0 = min(x for x, _ in g); x1 = max(x for x, _ in g) + 1
        y0 = min(y for _, y in g); y1 = max(y for _, y in g) + 1
        out.append((x0 * BLOCK, y0 * BLOCK, (x1 - x0) * BLOCK, (y1 - y0) * BLOCK))
    return out


def changed_box(ref, cur, w, h):
    """(x, y, w, h) in pixels around the biggest new thing, or None."""
    boxes = changed_boxes(ref, cur, w, h)
    return boxes[0] if boxes else None


class BoardNode:
    def __init__(self, room_id, reference, w, h, grab, person_fn):
        self.room, self.ref, self.w, self.h = room_id, reference, w, h
        self.grab, self.person = grab, person_fn
        self.empty_since = None
        self.scanned = False
        self.n = 0

    def step(self, now_s, wifi, radar):
        state, conf = vote(wifi, radar)
        if state == "occupied":
            self.empty_since, self.scanned = None, False
        elif self.empty_since is None:
            self.empty_since = now_s
        mins = 0 if self.empty_since is None else int((now_s - self.empty_since) // 60)
        is_open = state == "empty" and now_s - self.empty_since >= EMPTY_SECONDS
        ev = [{"type": "room_state", "room_id": self.room, "state": state, "wifi_vote": wifi,
               "radar_vote": radar, "confidence": conf, "empty_minutes": mins,
               "camera": "open" if is_open else "locked"}]
        if is_open and not self.scanned:
            self.scanned = True
            frame = self.grab()
            if self.person(frame):
                ev.append({"type": "photo_discarded", "reason": "person"})
            else:
                for box in changed_boxes(self.ref, frame, self.w, self.h):
                    x, y, bw, bh = box
                    self.n += 1
                    ev.append({"type": "object_flag", "object_id": f"brd-{self.n}", "room_id": self.room,
                               "label": "unknown", "box": box, "photo_deleted": True,
                               "x_m": round((x + bw / 2) / self.w * ROOM_W_M, 2),
                               "y_m": round((y + bh / 2) / self.h * ROOM_D_M, 2)})
            # `frame` goes out of scope here: the full photo is never stored or sent
        return ev


class DoorNode:
    """Camera outside, next to the door. A person shows an item that was left in the room.
    The camera works only while Wi-Fi + radar say the room behind the door is empty for gate_s seconds.
    The board hands the photo to the caller and keeps nothing; a photo with a face is dropped."""

    def __init__(self, room_id, grab, face_fn, gate_s=EMPTY_SECONDS):
        self.room, self.grab, self.face, self.gate_s = room_id, grab, face_fn, gate_s
        self.empty_since = None

    def step(self, now_s, wifi, radar):
        state, conf = vote(wifi, radar)
        if state == "occupied":
            self.empty_since = None
        elif self.empty_since is None:
            self.empty_since = now_s
        mins = 0 if self.empty_since is None else int((now_s - self.empty_since) // 60)
        return {"type": "room_state", "room_id": self.room, "state": state, "wifi_vote": wifi,
                "radar_vote": radar, "confidence": conf, "empty_minutes": mins,
                "camera": "open" if self._open(now_s) else "locked"}

    def _open(self, now_s):
        return self.empty_since is not None and now_s - self.empty_since >= self.gate_s

    def press(self, now_s):
        """The button next to the camera."""
        if not self._open(now_s):
            return {"type": "photo_refused", "reason": "room not empty long enough"}
        frame = self.grab()
        if self.face(frame):
            return {"type": "photo_discarded", "reason": "face"}
        return {"type": "photo_ready", "room_id": self.room, "frame": frame}

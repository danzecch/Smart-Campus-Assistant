// Run this in the Velxio tab (DevTools console, or Claude does it). It reads the serial lines of the simulated board
// and forwards them to the kiosk on THIS computer. Nothing leaves your machine except what Velxio itself does.
//   @@ROOM <n> {json}   -> POST /api/room_state
//   @@PHOTO <n> <jpeg base64>  -> POST /api/found   (door camera version)
//   @@AFTER <seq> <i>/<total> <base64 chunk> lines  -> put together, POST /api/room_photo (room camera version, room_camera_velxio.ino)
//   (BEFORE photos are ignored: ONE photo after the room is freed, the kiosk detects laptop / bag / phone / book in it)
//   every 3 s asks GET /api/room_states: each time `confirm_id` goes up (booking released = room free again) it types `c`
//   into the serial box, the confirmation the board waits for. Start the bridge BEFORE the release.
(function (KIOSK) {
  if (window.__bridge) window.__bridge.stop();
  const seen = new Set();
  const log = [];
  const send = (path, obj) => fetch(KIOSK + path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(obj) })
    .then(r => r.json().then(j => ({ status: r.status, body: j }))).catch(e => ({ error: String(e) }));
  function scan(text) {   // photo = short lines "@@AFTER <seq> <i>/<total> <chunk>", complete when all chunks are there
    const done = text.lastIndexOf("photo taken");   // the board prints this line after the last chunk
    if (done < 0) return [];
    text = text.slice(0, done);
    const parts = {};
    for (const m of text.matchAll(/@@(BEFORE|AFTER) (\d+) (\d+)\/(\d+) ([A-Za-z0-9+\/=]+)/g)) {
      const key = m[1] + "|" + m[2];
      (parts[key] = parts[key] || { k: m[1], n: m[2], total: +m[4], c: {} }).c[+m[3]] = m[5];
    }
    const out = [];
    for (const p of Object.values(parts)) {
      if (Object.keys(p.c).length === p.total) out.push({ k: p.k, n: p.n, v: Array.from({ length: p.total }, (_, i) => p.c[i + 1]).join("") });
    }
    return out;
  }
  async function tick() {
    for (const e of scan(document.body.textContent)) {
      const id = e.k + e.n;
      if (seen.has(id)) continue;
      seen.add(id);
      if (e.k === "BEFORE") continue;   // one photo is enough now: the kiosk detects objects in the AFTER photo alone
      let r;
      if (e.k === "ROOM") r = await send("/api/room_state", JSON.parse(e.v));
      else if (e.k === "BEFORE" || e.k === "AFTER") r = await send("/api/room_photo", { room: "K1.07", kind: e.k.toLowerCase(), image: "data:image/jpeg;base64," + e.v, auto: true, source: "esp_sim" });
      else r = await send("/api/found", { image: "data:image/jpeg;base64," + e.v, room: "K1.07" });
      log.push({ id, r });
      console.log("[bridge]", id, JSON.stringify(r).slice(0, 200));
    }
  }
  function typeSerial(ch) {   // the Velxio serial box: the first text input that looks like one
    const box = [...document.querySelectorAll("input[type=text],input:not([type]),textarea")].find(i => /serial|send|command/i.test((i.placeholder || "") + (i.getAttribute("aria-label") || "")));
    if (!box) return false;
    const set = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(box), "value").set;
    set.call(box, ch); box.dispatchEvent(new Event("input", { bubbles: true }));
    for (const t of ["keydown", "keypress", "keyup"]) box.dispatchEvent(new KeyboardEvent(t, { key: "Enter", code: "Enter", keyCode: 13, bubbles: true }));
    return true;
  }
  let lastConfirm = null;
  async function confirmTick() {
    send("/api/device_camera", { room: "K1.07" });   // tells the kiosk: this board is the camera
    try {
      const st = (await (await fetch(KIOSK + "/api/room_states")).json()).rooms["K1.07"];
      if (!st) return;
      if (lastConfirm === null) { lastConfirm = st.confirm_id || 0; return; }   // what happened before the bridge started is not replayed
      if ((st.confirm_id || 0) > lastConfirm) {   // the server decided "room is free" (booking released): the board takes ONE picture
        lastConfirm = st.confirm_id;
        log.push({ id: "confirm", r: String(typeSerial("c")) });
      }
    } catch (e) { log.push({ id: "err", r: String(e) }); }
  }
  const t = setInterval(tick, 1500), t2 = setInterval(confirmTick, 3000);
  window.__bridge = { stop: () => { clearInterval(t); clearInterval(t2); }, log, seen, scan };
})("http://localhost:8080");

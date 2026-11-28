// Run this in the Velxio tab (DevTools console, or Claude does it). It reads the serial lines of the simulated board
// and forwards them to the kiosk on THIS computer. Nothing leaves your machine except what Velxio itself does.
//   @@ROOM <n> {json}   -> POST /api/room_state
//   @@PHOTO <n> <jpeg base64>  -> POST /api/found   (door camera version)
//   @@AFTER <seq> <i>/<total> <base64 chunk> lines  -> put together, POST /api/room_photo (room camera version, room_camera_velxio.ino)
//   (BEFORE photos are ignored: ONE photo after the room is freed, the kiosk detects laptop / bag / phone / book in it)
//   every 3 s asks GET /api/room_states: each time `confirm_id` goes up (booking released = room free again) it types `c`
//   into the serial box, the confirmation the board waits for. Start the bridge BEFORE the release.
//   WEBCAM MODE (default): Velxio's own camera stream is often blank, so on each confirmation the bridge takes the picture with
//   this computer's webcam (source "webcam_sim", labelled simulated) and ignores the board's photo. A person in the photo -> up to
//   3 tries, 10 s apart. Switch off: window.__bridge.webcam = false (then the board's own photo is sent).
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
      if (api.webcam && e.k === "AFTER") continue;   // webcam mode: the board's (blank) photo is not used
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
  async function webcamShot(tries = 3, gapMs = 10000) {
    await new Promise(res => setTimeout(res, api.delayMs));   // time to step away from the camera after the release
    for (let k = 1; k <= tries; k++) {
      let r;
      try {
        const s = await navigator.mediaDevices.getUserMedia({ video: true });
        const v = document.createElement("video"); v.srcObject = s; v.muted = true; await v.play();
        await new Promise(res => setTimeout(res, 1500));
        const c = document.createElement("canvas"); c.width = v.videoWidth; c.height = v.videoHeight;
        c.getContext("2d").drawImage(v, 0, 0);
        s.getTracks().forEach(t => t.stop());
        r = await send("/api/room_photo", { room: "K1.07", kind: "after", image: c.toDataURL("image/jpeg", 0.85), auto: true, source: "webcam_sim" });
      } catch (e) { r = { error: String(e) }; }
      log.push({ id: "webcam" + k, r });
      if (!(r.body && r.body.status === "person_in_photo")) return r;   // only "a person is in the photo" is worth another try
      await new Promise(res => setTimeout(res, gapMs));
    }
  }
  let lastConfirm = null, boot = null;
  async function confirmTick() {
    send("/api/device_camera", { room: "K1.07" });   // tells the kiosk: this board is the camera
    try {
      const js = await (await fetch(KIOSK + "/api/room_states")).json();
      const st = js.rooms["K1.07"];
      if (js.boot !== boot) { boot = js.boot; lastConfirm = null; }   // the kiosk restarted (e.g. after an update): its counter started over
      if (!st) { if (lastConfirm === null) lastConfirm = 0; return; }
      if (lastConfirm === null) { lastConfirm = st.confirm_id || 0; return; }   // what happened before the bridge started is not replayed
      if ((st.confirm_id || 0) > lastConfirm) {   // the server decided "room is free" (booking released): the board takes ONE picture
        lastConfirm = st.confirm_id;
        log.push({ id: "confirm", r: String(typeSerial("c")) });   // the board shows "TAKING"
        if (api.webcam) webcamShot();
      }
    } catch (e) { log.push({ id: "err", r: String(e) }); }
  }
  const t = setInterval(tick, 1500), t2 = setInterval(confirmTick, 3000);
  const api = { stop: () => { clearInterval(t); clearInterval(t2); }, log, seen, scan, typeSerial, webcamShot, webcam: true, delayMs: 6000 };
  window.__bridge = api;
})("http://localhost:8080");

// Run this in the Velxio tab (DevTools console, or Claude does it). It reads the serial lines of the simulated board
// and forwards them to the kiosk on THIS computer. Nothing leaves your machine except what Velxio itself does.
//   @@ROOM <n> {json}   -> POST /api/room_state
//   @@PHOTO <n> <jpeg base64>  -> POST /api/found   (the kiosk hides faces, crops the item, deletes the photo)
(function (KIOSK) {
  if (window.__bridge) window.__bridge.stop();
  const seen = new Set();
  const log = [];
  const send = (path, obj) => fetch(KIOSK + path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(obj) })
    .then(r => r.json().then(j => ({ status: r.status, body: j }))).catch(e => ({ error: String(e) }));
  function scan(text) {
    const out = [];
    for (const m of text.matchAll(/@@ROOM (\d+) (\{\S*\})/g)) out.push({ k: "ROOM", n: m[1], v: m[2] });
    for (const m of text.matchAll(/@@PHOTO (\d+) ([A-Za-z0-9+\/=]{200,})/g)) out.push({ k: "PHOTO", n: m[1], v: m[2] });
    return out;
  }
  async function tick() {
    for (const e of scan(document.body.textContent)) {
      const id = e.k + e.n;
      if (seen.has(id)) continue;
      seen.add(id);
      let r;
      if (e.k === "ROOM") r = await send("/api/room_state", JSON.parse(e.v));
      else r = await send("/api/found", { image: "data:image/jpeg;base64," + e.v, room: "K1.07" });
      log.push({ id, r });
      console.log("[bridge]", id, JSON.stringify(r).slice(0, 200));
    }
  }
  const t = setInterval(tick, 1500);
  window.__bridge = { stop: () => clearInterval(t), log, seen, scan };
})("http://localhost:8080");

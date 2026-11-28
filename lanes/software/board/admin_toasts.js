// Pop-ups in the bottom right of the campus /admin page (and any page on 127.0.0.1:8000).
//  - "Room Z.1.09 released" when the campus site releases a booking (ghost event)
//  - "Photo sent to server" + what the kiosk found (item and confidence, "no item", "person in photo") for every scan
// Reads GET /api/events/recent (campus, same page) and GET http://localhost:8080/api/scan_status (kiosk, CORS allowed for :8000).
// Include once in admin.html:  <script src="http://localhost:8080/admin_toasts.js"></script>   (or paste it in the console)
(function (KIOSK) {
  if (window.__toasts) window.__toasts.stop();
  let box = document.getElementById("toasts-box");
  if (!box) {
    box = document.createElement("div"); box.id = "toasts-box";
    box.style.cssText = "position:fixed;right:16px;bottom:16px;z-index:99999;display:flex;flex-direction:column;gap:8px;max-width:340px;font:14px system-ui,sans-serif";
    document.body.appendChild(box);
  }
  function toast(title, text, color) {
    const d = document.createElement("div");
    d.style.cssText = `background:#fff;border-left:6px solid ${color};box-shadow:0 4px 16px rgba(0,0,0,.25);padding:10px 14px;border-radius:8px;color:#111`;
    d.innerHTML = `<b>${title}</b><div style="margin-top:2px;color:#444">${text}</div>`;
    box.appendChild(d); setTimeout(() => d.remove(), 12000);
  }
  let lastEv = null, lastScan = null;
  async function tick() {
    try {
      const ev = await (await fetch("/api/events/recent?after=" + (lastEv ?? 0))).json();
      if (lastEv === null) lastEv = ev.last_id || 0;   // old events are not replayed
      else {
        for (const e of (ev.events || []).slice().reverse()) {
          if (e.id <= lastEv) continue;
          if (e.kind === "ghost") toast("Room released", e.message || e.room_id, "#e08a00");
          lastEv = Math.max(lastEv, e.id);
        }
      }
    } catch (e) { /* campus not reachable: skip */ }
    try {
      const sc = (await (await fetch(KIOSK + "/api/scan_status")).json()).scans || [];
      const top = sc.length ? sc[sc.length - 1].n : 0;
      if (lastScan === null || top < lastScan) lastScan = lastScan === null ? top : 0;   // kiosk restarted: numbering starts over
      else for (const s of sc) {
        if (s.n <= lastScan) continue;
        toast("Photo sent to server", s.room + " (" + s.source + ")", "#2563eb");
        if (s.status === "flagged") toast("Item found", s.items.join(", ") + ". Booker emailed.", "#16a34a");
        else if (s.status === "person_in_photo") toast("Person in the photo", "Photo thrown away. Trying again.", "#dc2626");
        else toast("No item found", "The room looks empty.", "#6b7280");
        lastScan = s.n;
      }
    } catch (e) { /* kiosk not reachable: skip */ }
  }
  const t = setInterval(tick, 2000); tick();
  window.__toasts = { stop: () => clearInterval(t), toast };
})("http://localhost:8080");

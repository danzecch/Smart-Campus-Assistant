// Shared helpers for all pages.
const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const pad = n => String(n).padStart(2, "0");
const isoDate = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const isoMin = d => `${isoDate(d)}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
const hm = s => s ? s.slice(11, 16) : "";
const parseLocal = s => { const [d, t] = s.split("T"); const [y, m, dd] = d.split("-").map(Number);
  const [h, mi] = (t || "00:00").split(":").map(Number); return new Date(y, m - 1, dd, h, mi); };

async function api(url, opts = {}) {
  const r = await fetch(url, {headers: {"Content-Type": "application/json", ...(opts.headers || {})}, ...opts});
  let data = null; try { data = await r.json(); } catch (e) { /* no body */ }
  if (!r.ok) throw Object.assign(new Error((data && (data.error || data.detail)) || r.statusText), {status: r.status});
  return data;
}

// ---------------------------------------------------------------- language (EN / DE)
let LANG = "en"; try { LANG = localStorage.getItem("lang") || "en"; } catch (e) {}
const DE = {
  "All rooms": "Alle Räume", "Floor map": "Raumplan", "Lost & found": "Fundsachen", "Admin": "Admin",
  "Free now": "Jetzt frei", "Booked": "Gebucht", "Booked – occupied": "Gebucht – belegt",
  "In use without booking": "Belegt ohne Buchung", "Booked – nobody here": "Gebucht – niemand da",
  "Rooms on campus": "Räume am Campus", "Book": "Buchen", "Door display": "Türanzeige", "New booking": "Neue Buchung",
  "Today": "Heute", "Day": "Tag", "Week": "Woche", "Free until": "Frei bis", "until": "bis",
  "Free for the rest of the day": "Für den Rest des Tages frei", "Booking": "Buchung",
  "Booked on the spot (QR)": "Vor Ort gebucht (QR)", "Released: booked but nobody came (ghost booking)": "Freigegeben: gebucht, aber niemand kam (Geisterbuchung)",
  "Live status from the room sensors · click a free slot to book · scan the QR code at the door to book on the spot":
    "Live-Status der Raumsensoren · freien Slot anklicken zum Buchen · QR-Code an der Tür scannen und sofort buchen",
  "Ghost bookings detected today": "Geisterbuchungen heute erkannt", "Room time freed": "Freigegebene Raumzeit",
  "Bookings today": "Buchungen heute", "Lost items waiting": "Fundsachen offen",
  "FREE": "FREI", "BOOKED": "GEBUCHT", "BOOKED – EMPTY": "GEBUCHT – LEER", "IN USE": "BELEGT",
  "Today in this room": "Heute in diesem Raum", "Scan to book this room": "Scannen, um diesen Raum zu buchen",
  "or go to": "oder öffne", "No more bookings today.": "Heute keine weiteren Buchungen.",
  "Someone is here without a booking": "Jemand ist ohne Buchung hier",
  "Wi-Fi sensor: presence detected": "WLAN-Sensor: Anwesenheit erkannt", "Wi-Fi sensor: nobody detected": "WLAN-Sensor: niemand erkannt",
  "Wi-Fi sensor offline": "WLAN-Sensor offline", "Wi-Fi sensor: deciding…": "WLAN-Sensor: entscheidet…",
  "I'm still here": "Ich bin noch da", "Thanks! Booking kept for 10 minutes.": "Danke! Buchung für 10 Minuten behalten.",
  "Room freed": "Raum freigegeben", "Nobody was here, so the booking was released. Book it now!":
    "Niemand war da, daher wurde die Buchung freigegeben. Jetzt buchen!",
  "Nobody detected": "Niemand erkannt", "released in": "Freigabe in", "if nobody comes": "wenn niemand kommt",
  "Building Z – floor 1": "Gebäude Z – Stock 1", "Library – group rooms & Smart Boxes": "Bibliothek – Gruppenräume & Smart Boxes",
  "corridor": "Gang", "occupied": "belegt", "ghost booking": "Geisterbuchung", "free now": "jetzt frei", "booked": "gebucht",
  "lost item": "Fundsache", "people": "Personen", "What the Wi-Fi sensor sees": "Was der WLAN-Sensor sieht",
  "presence score (30 s average)": "Anwesenheitswert (30-s-Mittel)", "threshold": "Schwelle", "released": "freigegeben",
  "waiting for the board…": "warte auf das Board…", "live": "live", "Book room": "Raum buchen", "Cancel": "Abbrechen",
  "Title / purpose": "Titel / Zweck", "Your name": "Dein Name", "Email (confirmation + cancel link)": "E-Mail (Bestätigung + Storno-Link)",
  "Room": "Raum", "Date": "Datum", "Start": "Beginn", "Duration": "Dauer", "This is mine": "Gehört mir",
  "Waiting for owner": "Wartet auf Besitzer", "All": "Alle", "Claimed": "Abgeholt", "Returned": "Zurückgegeben",
};
const t = en => (LANG === "de" && DE[en]) || en;
function applyI18n(root = document) {
  root.querySelectorAll("[data-i18n]").forEach(el => { el.dataset.en = el.dataset.en || el.textContent.trim(); el.textContent = t(el.dataset.en); });
}

// ---------------------------------------------------------------- presentation mode (bigger text)
const ZOOMS = [1, 1.25, 1.5];
let ZOOM = 1; try { ZOOM = Number(localStorage.getItem("zoom")) || 1; } catch (e) {}
function applyZoom() { document.body.style.zoom = ZOOM; }

function header(active) {
  const links = [["/", "All rooms"], ["/map", "Floor map"], ["/lost", "Lost & found"], ["/admin", "Admin"]];
  document.body.insertAdjacentHTML("afterbegin", `<header class="top"><div class="bar">
    <div class="logo"><span class="mark">▦</span> Smart Campus · Room booking</div>
    <div class="clock-top" id="topClock"></div>
    <div class="tools"><button class="tbtn" id="zoomBtn" title="Bigger text for presentations">A+</button>
      <button class="tbtn" id="langBtn" title="Deutsch / English">${LANG === "de" ? "EN" : "DE"}</button></div>
    <nav>${links.map(([h, x]) => `<a href="${h}" class="${h === active ? "on" : ""}">${t(x)}</a>`).join("")}</nav>
  </div></header>`);
  const tick = () => { const n = new Date();
    $("#topClock").innerHTML = `<b>${pad(n.getHours())}:${pad(n.getMinutes())}</b><span>:${pad(n.getSeconds())}</span>
      <small>${n.toLocaleDateString(LANG === "de" ? "de-AT" : undefined, {weekday: "short", day: "numeric", month: "short", year: "numeric"})}</small>`; };
  tick(); setInterval(tick, 1000);
  $("#zoomBtn").textContent = ZOOM > 1 ? `A+ ${Math.round(ZOOM * 100)}%` : "A+";
  $("#zoomBtn").onclick = () => { ZOOM = ZOOMS[(ZOOMS.indexOf(ZOOM) + 1) % ZOOMS.length]; try { localStorage.setItem("zoom", ZOOM); } catch (e) {}
    applyZoom(); $("#zoomBtn").textContent = ZOOM > 1 ? `A+ ${Math.round(ZOOM * 100)}%` : "A+"; };
  $("#langBtn").onclick = () => { try { localStorage.setItem("lang", LANG === "de" ? "en" : "de"); } catch (e) {} location.reload(); };
  applyZoom(); applyI18n();
}

const STATE_CLASS = {free: "s-free", booked: "s-booked", ghost: "s-ghost", walkin: "s-walkin"};
function stateLabel(st) {
  if (st.state === "ghost") return `${t("Booked – nobody here")} (${st.sensor.empty_windows}/${RULES.windows_to_release || 5})`;
  if (st.state === "booked") return st.sensor.occupied === 1 ? t("Booked – occupied") : t("Booked");
  if (st.state === "walkin") return t("In use without booking");
  return t("Free now");
}
const pill = st => `<span class="pill ${STATE_CLASS[st.state]}">${esc(stateLabel(st))}</span>`;

// ---------------------------------------------------------------- toasts (room released, lost item, …)
function toast(html, kind = "") {
  let box = $("#toasts");
  if (!box) { document.body.insertAdjacentHTML("beforeend", `<div id="toasts"></div>`); box = $("#toasts"); }
  const el = document.createElement("div");
  el.className = `toast ${kind}`; el.innerHTML = html; box.appendChild(el);
  setTimeout(() => el.classList.add("out"), 7000); setTimeout(() => el.remove(), 7600);
}
function startToasts() {
  let last = null;
  const icon = {ghost: "👻", lost: "🔎", still: "🙋"};
  const poll = async () => {
    try {
      const d = await api(`/api/events/recent?after=${last ?? 0}`);
      if (last !== null) d.events.slice().reverse().forEach(e => toast(`<b>${icon[e.kind] || "•"} ${e.kind === "ghost" ? t("Room freed") : ""}</b> ${esc(e.message)}`, e.kind));
      last = d.last_id;
    } catch (e) { /* offline */ }
  };
  poll(); setInterval(poll, 3000);
}

// ---------------------------------------------------------------- live sensor chart (SVG)
async function drawSensorChart(el, minutes = 4) {
  let d; try { d = await api("/api/sensor/history"); } catch (e) { return; }
  const W = el.clientWidth || 600, H = el.clientHeight || 220, L = 34, R = 10, T = 14, B = 26;
  const t1 = d.now, t0 = t1 - minutes * 60, pts = d.points.filter(p => p.t >= t0 && p.p30 != null);
  const X = tt => L + (tt - t0) / (t1 - t0) * (W - L - R), Y = v => T + (1 - v) * (H - T - B);
  let svg = `<svg viewBox="0 0 ${W} ${H}" width="100%" height="100%" class="chart">`;
  // background bands: board decision
  for (let i = 0; i < pts.length; i++) {
    const a = pts[i], b = pts[i + 1] || {t: Math.min(t1, a.t + 2)};
    if (a.occupied === 1 || a.occupied === 0)
      svg += `<rect x="${X(a.t)}" y="${T}" width="${Math.max(0, X(b.t) - X(a.t))}" height="${H - T - B}" class="${a.occupied ? "band-occ" : "band-empty"}"/>`;
  }
  [0, 0.5, 1].forEach(v => svg += `<line x1="${L}" x2="${W - R}" y1="${Y(v)}" y2="${Y(v)}" class="${v === 0.5 ? "thr" : "grid"}"/>
    <text x="${L - 6}" y="${Y(v) + 4}" class="ax" text-anchor="end">${v}</text>`);
  svg += `<text x="${W - R}" y="${Y(0.5) - 5}" class="ax thrtxt" text-anchor="end">${t("threshold")} 0.5</text>`;
  for (let m = 0; m <= minutes; m++) svg += `<text x="${X(t1 - m * 60)}" y="${H - 8}" class="ax" text-anchor="middle">${m ? `-${m} min` : t("live")}</text>`;
  pts.forEach(p => { if (p.p != null) svg += `<circle cx="${X(p.t)}" cy="${Y(p.p)}" r="2.2" class="dot"/>`; });
  if (pts.length > 1) svg += `<polyline points="${pts.map(p => `${X(p.t).toFixed(1)},${Y(p.p30).toFixed(1)}`).join(" ")}" class="line"/>`;
  pts.filter(p => p.released).forEach(p => svg += `<line x1="${X(p.t)}" x2="${X(p.t)}" y1="${T}" y2="${H - B}" class="rel"/>
    <text x="${X(p.t) + 4}" y="${T + 12}" class="reltxt">👻 ${t("released")}</text>`);
  if (!pts.length) svg += `<text x="${W / 2}" y="${H / 2}" class="ax" text-anchor="middle">${t("waiting for the board…")}</text>`;
  el.innerHTML = svg + "</svg>";
}

// ---------------------------------------------------------------- booking modal
let RULES = {max_hours: 4, days_ahead: 5, open: 0, close: 24};
api("/api/now").then(d => RULES = d.rules).catch(() => {});

function ensureModal() {
  if ($("#bookModal")) return;
  document.body.insertAdjacentHTML("beforeend", `<div class="modal" id="bookModal"><div class="card">
    <h2>${t("New booking")}</h2><div class="muted small" id="bmRoomInfo"></div>
    <form id="bmForm">
      <label>${t("Room")}</label><select id="bmRoom"></select>
      <div class="row"><div style="flex:1"><label>${t("Date")}</label><input type="date" id="bmDate" required></div>
        <div style="flex:1"><label>${t("Start")}</label><select id="bmStart"></select></div>
        <div style="flex:1"><label>${t("Duration")}</label><select id="bmDur"></select></div></div>
      <label>${t("Title / purpose")}</label><input id="bmTitle" maxlength="80" placeholder="e.g. Group work statistics" required>
      <label>${t("Your name")}</label><input id="bmName" maxlength="60" autocomplete="name" required>
      <label>${t("Email (confirmation + cancel link)")}</label><input id="bmEmail" type="email" autocomplete="email" required>
      <div class="err" id="bmErr"></div>
      <p class="muted small">Max ${RULES.max_hours} h per booking, up to ${RULES.days_ahead} days ahead. If the room sensor
        detects nobody for a few minutes during your booking, the room is released for others.</p>
      <div class="row"><span class="spacer"></span><button type="button" class="btn" id="bmCancel">${t("Cancel")}</button>
        <button class="btn primary">${t("Book room")}</button></div>
    </form></div></div>`);
  $("#bmCancel").onclick = () => $("#bookModal").classList.remove("open");
  $("#bookModal").addEventListener("click", e => { if (e.target.id === "bookModal") e.target.classList.remove("open"); });
  const slots = []; for (let h = RULES.open; h < RULES.close; h++) for (const m of [0, 30]) slots.push(`${pad(h)}:${pad(m)}`);
  $("#bmStart").innerHTML = slots.map(s => `<option>${s}</option>`).join("");
  const durs = []; for (let m = 30; m <= RULES.max_hours * 60; m += 30) durs.push(m);
  $("#bmDur").innerHTML = durs.map(m => `<option value="${m}" ${m === 60 ? "selected" : ""}>${m < 60 ? m + " min" : (m / 60) + " h"}</option>`).join("");
  try { $("#bmName").value = localStorage.getItem("bkName") || ""; $("#bmEmail").value = localStorage.getItem("bkEmail") || ""; } catch (e) {}
}

function openBooking(rooms, roomId, startIso, onDone, source = "web") {
  ensureModal();
  $("#bmRoom").innerHTML = rooms.map(r => `<option value="${r.id}">${esc(r.name)} · ${r.capacity} people</option>`).join("");
  $("#bmRoom").value = roomId;
  const d = parseLocal(startIso);
  $("#bmDate").value = isoDate(d); $("#bmStart").value = `${pad(d.getHours())}:${pad(d.getMinutes())}`;
  $("#bmErr").textContent = "";
  $("#bookModal").classList.add("open"); $("#bmTitle").focus();
  $("#bmForm").onsubmit = async e => {
    e.preventDefault();
    const start = parseLocal(`${$("#bmDate").value}T${$("#bmStart").value}`);
    const end = new Date(start.getTime() + Number($("#bmDur").value) * 60000);
    try {
      localStorage.setItem("bkName", $("#bmName").value); localStorage.setItem("bkEmail", $("#bmEmail").value);
    } catch (e2) {}
    try {
      const r = await api("/api/bookings", {method: "POST", body: JSON.stringify({room_id: $("#bmRoom").value,
        title: $("#bmTitle").value, name: $("#bmName").value, email: $("#bmEmail").value,
        start: isoMin(start), end: isoMin(end), source})});
      $("#bookModal").classList.remove("open"); $("#bmTitle").value = "";
      onDone && onDone(r);
    } catch (err) { $("#bmErr").textContent = err.message; }
  };
}

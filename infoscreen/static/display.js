/* Retro-Infoscreen screen: renders the terminal boxes, polls the server, plays the secret animation. */
{
const $ = id => document.getElementById(id);
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const pad = n => String(n).padStart(2, "0");
const DAYS = ["SO", "MO", "DI", "MI", "DO", "FR", "SA"];
const TITLES = { weather: "> weather", transit: "> öffis", timetable: "> untis", moodle: "> moodle" };
const ICON = { weather: "sun", transit: "train", timetable: "calendar", moodle: "clipboard" };
const icon = (n, c) => PixelIcons.svg(n, c);

let bootId = null, settings = null, settingsVersion = -1, lastTrigger = null, data = {}, secretUrl = null, art = null;

/* ---------- boxes ---------- */
function box(id, body, extra = "", side = "") {
  const head = id === "weather" && data.weather && data.weather.data ? PixelIcons.weatherIcon(data.weather.data.code) : ICON[id];
  return `<section class="box" data-id="${id}"><div class="bh">${icon(head)}<span>${TITLES[id]}</span><small>${side}</small></div><div class="bb ${extra}">${body}</div></section>`;
}
function stale(entry) { return entry.state === "error" ? `<span class="dim">${icon("warn")} <span class="inv">veraltet</span></span>` : ""; }

function weather(d) {
  const now = new Date().getHours();
  const hours = d.hours || [];
  const today = d.hours_label !== "Morgen";
  const fc = hours.map(h => `<div class="${today && h.h < now ? "past" : ""}"><span class="h">${pad(h.h)}</span>${icon(PixelIcons.weatherIcon(h.code))}<span class="t">${h.temp ?? "-"}°</span><i class="bar" style="--p:${Math.max(0, Math.min(100, h.rain || 0))}%"></i></div>`).join("");
  return `<div class="now">${icon(PixelIcons.weatherIcon(d.code))}<span class="big">${d.temp ?? "--"}°</span>
      <span class="sub">${esc(d.text)}</span><span class="sub dim">${d.max ?? "-"}° / ${d.min ?? "-"}°</span></div>` +
    (hours.length ? `<div class="fc" style="--n:${hours.length}">${fc}</div>` : "");
}
function weatherSide(d) { return d && d.hours && d.hours.length ? `${esc(d.hours_label).toLowerCase()} ${pad(d.hours[0].h)}–${pad(d.hours[d.hours.length - 1].h)}` : ""; }
function mins(list) { return list.length ? list.map(m => m === 0 ? "jetzt" : m).join(" / ") : "–"; }
function transit(d) {
  const rows = d.rows || [];
  if (!rows.length) return `<span class="msg dim">Keine Abfahrten</span>`;
  return `<span class="dim">${esc(rows[0].stop)}</span><div class="scrollbox"><div class="scroller">` + rows.map(r => {
    const soon = r.minutes.length && r.minutes[0] <= 1;
    return `<div class="row"><span class="line">${esc(r.line)}</span><span class="grow">${esc(r.towards)}</span><span class="mid ${soon ? "blink" : ""}">${esc(mins(r.minutes))}</span></div>`;
  }).join("") + `</div></div>`;
}
function transitSide() { return "min"; }
function timetable(d) {
  const ls = d.lessons || [];
  if (!ls.length) return `<span class="msg">${esc(d.label || "Keine Stunden")}</span>`;
  return `<div class="scrollbox"><div class="scroller">` + ls.map(l => {
    const name = (l.subject_long && l.subject_long.length <= 9) ? l.subject_long : l.subject;
    if (l.status === "cancelled")
      return `<div class="row"><span class="dim">${esc(l.start)}</span><span class="grow strike dim">${esc(name)}</span><span class="inv">entfällt</span></div>`;
    const chg = l.status === "changed";
    return `<div class="row ${chg ? "chg" : ""}"><span class="${chg ? "" : "dim"}">${esc(l.start)}</span><span class="grow">${esc(name)}</span><span class="${chg ? "inv" : ""}">${esc(l.room)}</span></div>`;
  }).join("") + `</div></div>`;
}
function timetableSide(d) { return d ? esc(d.label).toLowerCase() : ""; }

/* Auto-scroll: when a list does not fit its window it slides down slowly, waits, and slides back.
   The position follows the clock, so it carries on smoothly when the windows are redrawn. */
const HOLD = 4, SPEED_ROWS = 0.6;   // seconds at each end, rows per second
function autoScroll() {
  for (const box of document.querySelectorAll(".scrollbox")) {
    const inner = box.firstElementChild;
    const dist = inner.scrollHeight - box.clientHeight;
    box.classList.toggle("more", dist > 2);
    if (dist <= 2) { inner.style.transform = ""; continue; }
    const row = inner.firstElementChild ? inner.firstElementChild.offsetHeight || 20 : 20;
    const move = dist / (row * SPEED_ROWS);
    const cycle = 2 * HOLD + 2 * move;
    const t = (Date.now() / 1000) % cycle;
    let y;
    if (t < HOLD) y = 0;
    else if (t < HOLD + move) y = (t - HOLD) / move * dist;
    else if (t < 2 * HOLD + move) y = dist;
    else y = dist - (t - 2 * HOLD - move) / move * dist;
    inner.style.transform = `translateY(${-Math.round(y)}px)`;
    box.classList.toggle("end", y >= dist - 1);
  }
}
setInterval(autoScroll, 50);

function dueText(iso) {
  const due = new Date(iso), now = new Date();
  const day = d => new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const diff = Math.round((day(due) - day(now)) / 86400000);
  const hm = `${pad(due.getHours())}:${pad(due.getMinutes())}`;
  if (diff <= 0) return `heute ${hm}`;
  if (diff === 1) return "fällig morgen";
  if (diff < 7) return `in ${diff} Tagen`;
  return `${pad(due.getDate())}.${pad(due.getMonth() + 1)}.`;
}
function moodle(d) {
  const items = d.items || [];
  if (!items.length) return `<span class="msg mid">${icon("check")} nichts fällig</span>`;
  return `<div class="scrollbox"><div class="scroller">` + items.map(i => {
    const h = (new Date(i.due) - new Date()) / 3600000;
    const due = esc(dueText(i.due));
    const tag = h < 12 ? `<span class="inv blink">${due}</span>` : h < 48 ? `<span class="inv">${due}</span>` : `<span class="dim">${due}</span>`;
    return `<div class="item"><div class="row"><span class="grow">${esc(i.name)}</span></div><div class="row">${tag}${i.course ? `<span class="dim">· ${esc(i.course)}</span>` : ""}</div></div>`;
  }).join("") + `</div></div>`;
}
const RENDER = { weather, transit, timetable, moodle };
const SIDE = { weather: weatherSide, timetable: timetableSide, transit: transitSide };

function renderModule(id) {
  const e = data[id];
  if (!e) return `<span class="msg dim">> lade<span class="cur">█</span></span>`;
  if (e.state === "setup") return `<span class="msg dim">> nicht eingerichtet</span><span class="dim">${esc(e.error)}</span>`;
  if (!e.data) return `<span class="msg"><span class="inv">keine verbindung</span></span><span class="dim">${esc(e.error)}</span>`;
  try { return RENDER[id](e.data) + stale(e); } catch (err) { return `<span class="msg inv">anzeigefehler</span>`; }
}
/* weather gets the full-width top row; the others share the space below */
function place(ids) {
  const hasW = ids.includes("weather");
  const rest = ids.filter(i => i !== "weather").sort((a, b) => (b === "timetable") - (a === "timetable"));   // the timetable gets the tall slot
  const r0 = hasW ? 2 : 1, pos = {};
  if (hasW) pos.weather = "grid-column:1/-1;grid-row:1";
  if (rest.length === 1) pos[rest[0]] = `grid-column:1/-1;grid-row:${r0}/span 2`;
  if (rest.length === 2) rest.forEach((id, i) => pos[id] = `grid-column:${i + 1};grid-row:${r0}/span 2`);
  if (rest.length === 3) { pos[rest[0]] = `grid-column:1;grid-row:${r0}/span 2`; pos[rest[1]] = `grid-column:2;grid-row:${r0}`; pos[rest[2]] = `grid-column:2;grid-row:${r0 + 1}`; }
  if (rest.length === 4) rest.forEach((id, i) => pos[id] = `grid-column:${i % 2 + 1};grid-row:${r0 + (i > 1)}`);
  return { pos, rows: hasW ? "auto 1fr 1fr" : "1fr 1fr" };
}
function render() {
  if (!settings) return;
  const ids = settings.modules.filter(m => m.enabled).map(m => m.id);
  const grid = $("grid"), { pos, rows } = place(ids);
  grid.style.gridTemplateRows = rows;
  grid.innerHTML = ids.map(id => {
    const e = data[id], side = e && e.data && SIDE[id] ? SIDE[id](e.data) : "";
    return box(id, renderModule(id), id === "weather" && e && e.data ? "wx" : "", side).replace('<section class="box"', `<section class="box" style="${pos[id]}"`);
  }).join("");
  const bad = ids.filter(id => data[id] && data[id].state === "error").length;
  $("status").textContent = bad ? `> ${bad} quelle${bad > 1 ? "n" : ""} offline` : "> system bereit";
}

/* ---------- clock, countdown, polling ---------- */
function nextSecret() {
  const iv = settings.secret.interval_min, now = new Date();
  const mid = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const elapsed = (now - mid) / 60000;
  return new Date(mid.getTime() + (Math.floor(elapsed / iv) + 1) * iv * 60000);
}
let nextAt = null, running = false;
function tick() {
  const now = new Date();
  $("clock").textContent = `${pad(now.getHours())}:${pad(now.getMinutes())}`;
  $("date").textContent = `${DAYS[now.getDay()]} ${pad(now.getDate())}.${pad(now.getMonth() + 1)}.${now.getFullYear()}`;
  if (!settings) return;
  const on = settings.secret.enabled;
  $("tmrBox").hidden = !on;
  if (!on) return;
  if (!nextAt) nextAt = nextSecret();
  const s = Math.max(0, Math.round((nextAt - now) / 1000));
  $("tmr").textContent = s >= 3600 ? `${Math.floor(s / 3600)}:${pad(Math.floor(s / 60) % 60)}h` : `${pad(Math.floor(s / 60))}:${pad(s % 60)}`;
  if (s === 0 && !running) { nextAt = null; play(); }
}
async function poll(url) { const r = await fetch(url, { cache: "no-store" }); if (!r.ok) throw new Error(r.status); return r.json(); }
async function pollState() {
  try {
    const st = await poll("/api/state");
    if (bootId && st.boot !== bootId) { location.reload(); return; }   // server was updated
    bootId = st.boot;
    if (st.settings_version !== settingsVersion) {
      settingsVersion = st.settings_version; settings = st.settings; nextAt = null; render();
      if (st.secret_image !== secretUrl) { secretUrl = st.secret_image; loadArt(); }
      else if (art) loadArt();
    }
    if (lastTrigger === null) lastTrigger = st.trigger;
    else if (st.trigger !== lastTrigger) { lastTrigger = st.trigger; play(); }
  } catch (e) { /* server restarting: keep showing what we have */ }
}
async function pollData() {
  try { data = await poll("/api/data"); render(); } catch (e) { }
}
async function loadArt() {
  if (!secretUrl) { art = null; return; }
  try {
    const blob = await (await fetch(secretUrl, { cache: "no-store" })).blob();
    art = await AsciiArt.fromBlob(blob, settings.secret.cols, settings.secret.remove_bg);
  } catch (e) { art = null; }
}

/* ---------- secret animation ---------- */
const screen = $("screen"), cv = $("fx"), ctx = cv.getContext("2d");
function size() { cv.width = cv.clientWidth; cv.height = cv.clientHeight; }
new ResizeObserver(size).observe(cv);

const BODY = [".......A........", ".......G........", ".......G........", ".....GGGGG......", "...GGGGGGGGG....", "..GGWWGGGWWGG...",
  "..GGWDGGGWDGG...", ".GGGGGGGGGGGGG..", ".GGGGDDDDDGGGG..", ".GGGGGDDDGGGGG..", ".GGGGGGGGGGGGG..", "..GGGGGGGGGGG...", "...GGGGGGGGG...."];
const LEGS = [["...GG.....GG....", "..GG.......GG...", ".GGG.......GGG.."], ["....GG...GG.....", "....GG...GG.....", "...GGG...GGG...."]];
const FRAMES = LEGS.map(l => BODY.concat(l));
const COL = { G: "#FF8A00", D: "#7A4200", W: "#000000", A: "#FF8A00" };

function noise(n) {
  const W = cv.width, H = cv.height;
  for (let i = 0; i < n; i++) {
    ctx.fillStyle = ["#FF8A00", "#7A4200", "#000000", "#140C02", "#FF8A00"][i % 5];
    ctx.globalAlpha = .15 + Math.random() * .6;
    ctx.fillRect(Math.random() * W * .3 - 20, Math.random() * H, W * (.4 + Math.random() * .8), 2 + Math.random() * 18);
  }
  ctx.globalAlpha = 1;
}
function rr(x, y, w, h, r) { ctx.beginPath(); ctx.roundRect(x, y, w, h, r); }
function winFrame(x, y, w, h, tb) {
  ctx.fillStyle = "#000000"; ctx.fillRect(x, y, w, h);
  ctx.shadowColor = "#FF8A00"; ctx.shadowBlur = 12;
  ctx.strokeStyle = "#7A4200"; ctx.lineWidth = Math.max(2, tb * .1); ctx.strokeRect(x, y, w, h);
  ctx.beginPath(); ctx.setLineDash([6, 4]); ctx.moveTo(x, y + tb); ctx.lineTo(x + w, y + tb); ctx.stroke(); ctx.setLineDash([]);
  ctx.font = `${Math.round(tb * .8)}px VT323, "DejaVu Sans Mono", monospace`; ctx.textAlign = "left"; ctx.textBaseline = "middle";
  ctx.fillStyle = "#FF8A00"; ctx.fillText("> triple_t.exe" + (Math.floor(Date.now() / 500) % 2 ? "█" : ""), x + tb * .4, y + tb / 2 + 1);
  ctx.shadowBlur = 0;
}
function actor(t, p, still) {
  const W = cv.width, H = cv.height, tb = Math.max(16, Math.round(H / 22)), padp = Math.round(tb * .5);
  let cw, ch, draw;
  if (art) {
    let fs = Math.floor(H * .62 / art.rows);
    ctx.font = `${fs}px "DejaVu Sans Mono", "Courier New", monospace`;
    let chw = ctx.measureText("M").width;
    if (art.cols * chw > W * .7) { fs = Math.floor(fs * W * .7 / (art.cols * chw)); ctx.font = `${fs}px "DejaVu Sans Mono", "Courier New", monospace`; chw = ctx.measureText("M").width; }
    fs = Math.max(4, fs);
    const total = art.frames.reduce((s, f) => s + f.dur, 0);
    let m = t % total, idx = 0; while (idx < art.frames.length - 1 && m > art.frames[idx].dur) { m -= art.frames[idx].dur; idx++; }
    cw = art.cols * chw; ch = art.rows * fs;
    draw = (x, y) => {
      ctx.font = `${fs}px "DejaVu Sans Mono", "Courier New", monospace`; ctx.textAlign = "left"; ctx.textBaseline = "top";
      ctx.fillStyle = "#FF8A00"; ctx.shadowColor = "#FF8A00"; ctx.shadowBlur = fs * .8;
      art.frames[idx].lines.forEach((l, r) => ctx.fillText(l, x, y + r * fs));
      ctx.shadowBlur = 0;
    };
  } else {
    const px = Math.max(4, Math.floor(H / 40)), f = still ? 0 : Math.floor(t / 220) % FRAMES.length;
    cw = ch = 16 * px;
    draw = (x, y) => {
      ctx.shadowColor = "#FF8A00"; ctx.shadowBlur = px * 2;
      FRAMES[f].forEach((row, r) => { for (let c = 0; c < 16; c++) { const k = row[c]; if (k === ".") continue; ctx.fillStyle = COL[k]; ctx.fillRect(x + c * px, y + r * px + (f ? -px : 0), px, px); } });
      ctx.shadowBlur = 0;
    };
  }
  const ww = cw + padp * 2 + 8, wh = ch + padp * 2 + tb + 7;
  const x = -ww + p * (W / 2 + ww / 2), bob = still ? 0 : Math.abs(Math.sin(t / 220)) * -H * .01, y = H * .56 - wh / 2 + bob;
  winFrame(x, y, ww, wh, tb);
  draw(x + 4 + padp, y + tb + 3 + padp);
}

const T_IN = 900, T_WALK = 4500, T_STAND = 3000, T_OUT = 900, BG = "#000000";
function play() {
  if (running) return;
  running = true;
  const t0 = performance.now();
  const step = now => {
    const t = now - t0, W = cv.width, H = cv.height;
    ctx.clearRect(0, 0, W, H);
    if (t < T_IN) {
      screen.classList.add("glitch");
      noise(6 + Math.floor(t / 40));
      if (t > T_IN * .7) { ctx.fillStyle = BG; ctx.globalAlpha = (t - T_IN * .7) / (T_IN * .3); ctx.fillRect(0, 0, W, H); ctx.globalAlpha = 1; }
    } else if (t < T_IN + T_WALK + T_STAND) {
      screen.classList.remove("glitch"); screen.classList.add("gone");
      const g = ctx.createRadialGradient(W / 2, H * .3, 0, W / 2, H * .3, W * .8); g.addColorStop(0, "#000000"); g.addColorStop(1, "#000000");
      ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
      if (Math.floor(t / 300) % 2) {
        ctx.font = `${Math.max(16, Math.floor(H / 9))}px VT323, "DejaVu Sans Mono", monospace`;
        ctx.textAlign = "center"; ctx.textBaseline = "alphabetic"; ctx.fillStyle = "#FF8A00"; ctx.shadowColor = "#FF8A00"; ctx.shadowBlur = 16;
        ctx.fillText("> triple t_", W / 2, H * .18); ctx.shadowBlur = 0;
      }
      const k = Math.min(1, (t - T_IN) / T_WALK);
      actor(t - T_IN, 1 - (1 - k) ** 2, k >= 1);
      if (Math.random() < .08) noise(3);
    } else if (t < T_IN + T_WALK + T_STAND + T_OUT) {
      screen.classList.remove("gone"); screen.classList.add("glitch");
      const q = 1 - (t - T_IN - T_WALK - T_STAND) / T_OUT;
      ctx.fillStyle = BG; ctx.globalAlpha = Math.max(0, q - .3); ctx.fillRect(0, 0, W, H); ctx.globalAlpha = 1;
      noise(Math.floor(30 * q));
    } else {
      screen.classList.remove("glitch", "gone"); ctx.clearRect(0, 0, W, H);
      running = false; window.__secretPlays = (window.__secretPlays || 0) + 1;
      return;
    }
    requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

/* small pixel shift every few minutes so static parts don't burn into the tube */
let shift = 0;
setInterval(() => { shift = (shift + 1) % 4; $("ui").style.translate = `${[0, 2, 2, 0][shift]}px ${[0, 0, 2, 2][shift]}px`; }, 180000);

/* labels also set here, so an already running server picks them up without a restart */
document.querySelector(".brand").innerHTML = '> infoscreen<span class="cur">█</span>';
document.querySelector("#tmrBox").firstChild.textContent = "> secret thing ";
window.__playSecret = play;
pollState().then(pollData);
setInterval(pollState, 3000);
setInterval(pollData, 10000);
setInterval(tick, 250);
tick();
}

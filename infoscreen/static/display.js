/* Retro-Infoscreen screen: renders the windows, polls the server, plays the secret animation. */
{
const $ = id => document.getElementById(id);
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const pad = n => String(n).padStart(2, "0");
const DAYS = ["SO", "MO", "DI", "MI", "DO", "FR", "SA"];
const TITLES = { weather: "Wetter.exe", transit: "Öffis.exe", timetable: "Stundenplan.exe", moodle: "Moodle.exe" };

let bootId = null, settings = null, settingsVersion = -1, lastTrigger = null, data = {}, secretUrl = null, art = null;

/* ---------- windows ---------- */
function win(id, body) {
  return `<div class="win" data-id="${id}"><div class="tb"><i></i><span>${TITLES[id]}</span><b>_</b><b>□</b><b class="x">×</b></div><div class="wb">${body}</div></div>`;
}
function stale(entry) { return entry.state === "error" ? `<span class="dim hot">⚠ veraltet</span>` : ""; }

function weather(d) {
  return `<span class="big">${d.temp ?? "--"}°C</span><span>${esc(d.text)}</span>
    <span class="dim">max ${d.max ?? "-"}° · min ${d.min ?? "-"}°</span>${d.rain != null ? `<span class="dim">Regen ${d.rain}%</span>` : ""}`;
}
function lineClass(name) {
  const n = String(name).toUpperCase();
  if (/^U\d$/.test(n)) return "line " + n.toLowerCase();
  if (/^\d+[AB]$/.test(n) || /^N\d+/.test(n)) return "line bus";
  return "line tram";
}
function mins(list, short) { return list.length ? list.map(m => m === 0 ? "jetzt" : m).join(" / ") + (short || list[list.length - 1] === 0 ? "" : " min") : "–"; }
function transit(d) {
  const rows = d.rows || [];
  if (!rows.length) return `<span class="msg dim">Keine Abfahrten</span>`;
  if (rows.length === 1) {
    const r = rows[0];
    return `<div class="row"><span class="${lineClass(r.line)}">${esc(r.line)}</span><span class="grow">${esc(r.stop)}</span></div>
      <span class="mid">${esc(mins(r.minutes))}</span><span class="dim">Ri. ${esc(r.towards)}</span>`;
  }
  const stop = rows[0].stop;
  return `<span class="dim">${esc(stop)}</span>` + rows.slice(0, 3).map(r =>
    `<div class="row"><span class="${lineClass(r.line)}">${esc(r.line)}</span><span class="go">${esc(mins(r.minutes))}</span></div><span class="dim">Ri. ${esc(r.towards)}</span>`).join("");
}
function timetable(d) {
  const ls = d.lessons || [];
  if (!ls.length) return `<span class="msg">${esc(d.label || "Keine Stunden")}</span>`;
  const max = 6, shown = ls.slice(0, max);
  return `<span class="dim">${esc(d.label)} ${esc(d.date)}</span>` + shown.map(l => {
    const name = (l.subject_long && l.subject_long.length <= 9) ? l.subject_long : l.subject;
    const cls = l.status === "cancelled" ? "hot" : l.status === "changed" ? "amb" : "";
    const right = l.status === "cancelled" ? "ENTFÄLLT" : esc(l.room);
    return `<div class="row ${cls}"><span>${esc(l.start)}</span><span class="grow ${l.status === "cancelled" ? "strike" : ""}">${esc(name)}</span><span>${right}</span></div>`;
  }).join("") + (ls.length > max ? `<span class="dim">+${ls.length - max} weitere</span>` : "");
}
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
  if (!items.length) return `<span class="msg mid">Nichts fällig</span>`;
  return items.slice(0, 3).map(i => {
    const h = (new Date(i.due) - new Date()) / 3600000;
    const cls = h < 12 ? "hot" : h < 48 ? "amb" : "dim";
    return `<div class="row"><span class="grow">${esc(i.name)}</span></div><span class="${cls}">${esc(dueText(i.due))}${i.course ? ` · ${esc(i.course)}` : ""}</span>`;
  }).join("");
}
const RENDER = { weather, transit, timetable, moodle };

function renderModule(id) {
  const e = data[id];
  if (!e) return `<span class="msg dim">Lade …</span>`;
  if (e.state === "setup") return `<span class="msg dim">Noch nicht eingerichtet</span><span class="dim">${esc(e.error)}</span>`;
  if (!e.data) return `<span class="msg hot">Keine Verbindung</span><span class="dim">${esc(e.error)}</span>`;
  try { return RENDER[id](e.data) + stale(e); } catch (err) { return `<span class="msg hot">Anzeigefehler</span>`; }
}
function render() {
  if (!settings) return;
  const ids = settings.modules.filter(m => m.enabled).map(m => m.id);
  const grid = $("grid");
  grid.className = "grid n" + Math.min(ids.length, 4);
  grid.innerHTML = ids.map(id => win(id, renderModule(id))).join("");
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
const COL = { G: "#39ff6a", D: "#0e5a24", W: "#e8ffe9", A: "#ffb000" };

function noise(n) {
  const W = cv.width, H = cv.height;
  for (let i = 0; i < n; i++) {
    ctx.fillStyle = ["#39ff6a", "#ff2e5c", "#2ee8ff", "#0a140b", "#e8ffe9"][i % 5];
    ctx.globalAlpha = .15 + Math.random() * .6;
    ctx.fillRect(Math.random() * W * .3 - 20, Math.random() * H, W * (.4 + Math.random() * .8), 2 + Math.random() * 18);
  }
  ctx.globalAlpha = 1;
}
function rr(x, y, w, h, r) { ctx.beginPath(); ctx.roundRect(x, y, w, h, r); }
function winFrame(x, y, w, h, tb) {
  ctx.fillStyle = "#000a"; rr(x + 6, y + 8, w, h, 8); ctx.fill();
  const g = ctx.createLinearGradient(0, y, 0, y + h); g.addColorStop(0, "#c9cfe6"); g.addColorStop(1, "#8790b8");
  ctx.fillStyle = g; rr(x, y, w, h, [8, 8, 4, 4]); ctx.fill();
  const t = ctx.createLinearGradient(0, y, 0, y + tb); t.addColorStop(0, "#5aa0ff"); t.addColorStop(.45, "#1c64e0"); t.addColorStop(.6, "#0a4cc8"); t.addColorStop(1, "#2a6ff0");
  ctx.fillStyle = t; rr(x, y, w, tb, [8, 8, 0, 0]); ctx.fill();
  ctx.fillStyle = "#f5c040"; ctx.fillRect(x + tb * .3, y + tb * .28, tb * .44, tb * .44);
  ctx.font = `700 ${Math.round(tb * .5)}px Verdana, Tahoma, sans-serif`; ctx.textAlign = "left"; ctx.textBaseline = "middle";
  ctx.fillStyle = "#0a2a70"; ctx.fillText("TripleT.exe", x + tb * 1.05 + 1, y + tb / 2 + 1);
  ctx.fillStyle = "#fff"; ctx.fillText("TripleT.exe", x + tb * 1.05, y + tb / 2);
  const bs = tb * .62;
  ["_", "□", "×"].forEach((c, i) => {
    const bx = x + w - (3 - i) * (bs + 4) - 4, by = y + (tb - bs) / 2;
    ctx.fillStyle = i === 2 ? "#d9532a" : "#3a78ec"; rr(bx, by, bs, bs, 3); ctx.fill();
    ctx.strokeStyle = "#fff"; ctx.lineWidth = 1; ctx.stroke();
    ctx.fillStyle = "#fff"; ctx.textAlign = "center"; ctx.font = `700 ${Math.round(bs * .7)}px Verdana, sans-serif`; ctx.fillText(c, bx + bs / 2, by + bs / 2 + 1);
  });
  ctx.fillStyle = "#0e1430"; ctx.fillRect(x + 4, y + tb + 3, w - 8, h - tb - 7);
  ctx.strokeStyle = "#3a4170"; ctx.lineWidth = 2; ctx.strokeRect(x + 4, y + tb + 3, w - 8, h - tb - 7);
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
      ctx.fillStyle = "#39ff6a"; ctx.shadowColor = "#39ff6a"; ctx.shadowBlur = fs * .8;
      art.frames[idx].lines.forEach((l, r) => ctx.fillText(l, x, y + r * fs));
      ctx.shadowBlur = 0;
    };
  } else {
    const px = Math.max(4, Math.floor(H / 40)), f = still ? 0 : Math.floor(t / 220) % FRAMES.length;
    cw = ch = 16 * px;
    draw = (x, y) => {
      ctx.shadowColor = "#39ff6a"; ctx.shadowBlur = px * 2;
      FRAMES[f].forEach((row, r) => { for (let c = 0; c < 16; c++) { const k = row[c]; if (k === ".") continue; ctx.fillStyle = COL[k]; ctx.fillRect(x + c * px, y + r * px + (f ? -px : 0), px, px); } });
      ctx.shadowBlur = 0;
    };
  }
  const ww = cw + padp * 2 + 8, wh = ch + padp * 2 + tb + 7;
  const x = -ww + p * (W / 2 + ww / 2), bob = still ? 0 : Math.abs(Math.sin(t / 220)) * -H * .01, y = H * .56 - wh / 2 + bob;
  winFrame(x, y, ww, wh, tb);
  draw(x + 4 + padp, y + tb + 3 + padp);
}

const T_IN = 900, T_WALK = 4500, T_STAND = 3000, T_OUT = 900, BG = "#10163a";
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
      const g = ctx.createRadialGradient(W / 2, H * .3, 0, W / 2, H * .3, W * .8); g.addColorStop(0, "#2a3470"); g.addColorStop(.7, "#10163a"); g.addColorStop(1, "#080b20");
      ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
      if (Math.floor(t / 300) % 2) {
        ctx.font = `${Math.max(12, Math.floor(H / 16))}px "Press Start 2P", monospace`;
        ctx.textAlign = "center"; ctx.textBaseline = "alphabetic"; ctx.fillStyle = "#ffb000"; ctx.shadowColor = "#ffb000"; ctx.shadowBlur = 12;
        ctx.fillText("TRIPLE T", W / 2, H * .17); ctx.shadowBlur = 0;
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

window.__playSecret = play;
pollState().then(pollData);
setInterval(pollState, 3000);
setInterval(pollData, 10000);
setInterval(tick, 250);
tick();
}

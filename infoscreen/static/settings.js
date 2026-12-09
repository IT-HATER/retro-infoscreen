{
const $ = id => document.getElementById(id);
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const NAMES = { weather: "weather", transit: "öffis", timetable: "untis", homework: "hausübungen" };
let s = null, secretUrl = null;

function toast(msg, err) {
  const t = $("toast"); t.textContent = msg; t.className = "toast show" + (err ? " err" : "");
  clearTimeout(toast.t); toast.t = setTimeout(() => t.className = "toast", 2200);
}
async function api(url, opts) {
  const r = await fetch(url, opts);
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(body.error || `Fehler ${r.status}`);
  return body;
}
async function save(patch) {
  try { s = await api("/api/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(patch) }); fill(); toast("Gespeichert"); }
  catch (e) { toast(e.message, true); }
}

function fill() {
  $("modules").innerHTML = s.modules.map((m, i) => `
    <li><label class="chk"><input type="checkbox" data-i="${i}" ${m.enabled ? "checked" : ""}></label>
      <span class="name">${esc(NAMES[m.id])}</span>
      <button class="btn arrow" data-up="${i}" aria-label="${esc(NAMES[m.id])} nach oben" ${i === 0 ? "disabled" : ""}>▲</button>
      <button class="btn arrow" data-down="${i}" aria-label="${esc(NAMES[m.id])} nach unten" ${i === s.modules.length - 1 ? "disabled" : ""}>▼</button></li>`).join("");
  $("maxdep").value = s.transit_max_departures;
  $("switchHour").value = s.timetable_switch_hour;
  $("fcFrom").value = s.forecast_from;
  $("fcTo").value = s.forecast_to;
  $("secOn").checked = s.secret.enabled;
  $("secInt").value = s.secret.interval_min;
  if (![...$("secInt").options].some(o => o.value == s.secret.interval_min)) $("secInt").add(new Option(`alle ${s.secret.interval_min} Minuten`, s.secret.interval_min, true, true));
  $("secBg").checked = s.secret.remove_bg;
  $("secCols").value = s.secret.cols;
}

$("modules").addEventListener("change", e => {
  const i = e.target.dataset.i; if (i === undefined) return;
  const mods = structuredClone(s.modules); mods[i].enabled = e.target.checked; save({ modules: mods });
});
$("modules").addEventListener("click", e => {
  const b = e.target.closest("button"); if (!b) return;
  const mods = structuredClone(s.modules);
  const i = +(b.dataset.up ?? b.dataset.down), j = b.dataset.up !== undefined ? i - 1 : i + 1;
  if (j < 0 || j >= mods.length) return;
  [mods[i], mods[j]] = [mods[j], mods[i]]; save({ modules: mods });
});
for (let h = 10; h <= 23; h++) $("switchHour").add(new Option(`${h}:00`, h));
for (let h = 0; h <= 23; h++) { $("fcFrom").add(new Option(`${h}:00`, h)); $("fcTo").add(new Option(`${h}:00`, h)); }
$("fcFrom").addEventListener("change", e => save({ forecast_from: +e.target.value, forecast_to: Math.max(+e.target.value + 1, s.forecast_to) }));
$("fcTo").addEventListener("change", e => save({ forecast_to: +e.target.value, forecast_from: Math.min(s.forecast_from, +e.target.value - 1) }));
$("maxdep").addEventListener("change", e => save({ transit_max_departures: +e.target.value }));
$("switchHour").addEventListener("change", e => save({ timetable_switch_hour: +e.target.value }));
$("secOn").addEventListener("change", e => save({ secret: { enabled: e.target.checked } }));
$("secInt").addEventListener("change", e => save({ secret: { interval_min: +e.target.value } }));
$("secBg").addEventListener("change", e => save({ secret: { remove_bg: e.target.checked } }).then(preview));
$("secCols").addEventListener("change", e => save({ secret: { cols: +e.target.value } }).then(preview));
$("trigger").addEventListener("click", async () => {
  try { await api("/api/secret/trigger", { method: "POST" }); toast("Ausgelöst, schau auf den Bildschirm"); } catch (e) { toast(e.message, true); }
});
$("refresh").addEventListener("click", async () => {
  try { await api("/api/refresh", { method: "POST" }); toast("Wird neu geladen …"); setTimeout(status, 3000); } catch (e) { toast(e.message, true); }
});
$("pic").addEventListener("change", async e => {
  const f = e.target.files[0]; if (!f) return;
  const fd = new FormData(); fd.append("image", f);
  $("picInfo").textContent = "Wird hochgeladen …";
  try { await api("/api/secret/image", { method: "POST", body: fd }); toast("Bild gespeichert"); await loadState(); }
  catch (err) { $("picInfo").textContent = err.message; toast(err.message, true); }
  e.target.value = "";
});
$("delPic").addEventListener("click", async () => {
  try { await api("/api/secret/image", { method: "DELETE" }); toast("Bild entfernt"); await loadState(); } catch (e) { toast(e.message, true); }
});

async function preview() {
  if (!secretUrl) { $("prev").hidden = true; $("delPic").hidden = true; $("picInfo").textContent = "Kein Bild gespeichert, der Platzhalter läuft."; return; }
  $("delPic").hidden = false;
  try {
    const blob = await (await fetch(secretUrl, { cache: "no-store" })).blob();
    const art = await AsciiArt.fromBlob(blob, s.secret.cols, s.secret.remove_bg);
    $("prev").textContent = art.frames[0].lines.join("\n"); $("prev").hidden = false;
    $("picInfo").textContent = `Gespeichert: ${art.frames.length} ${art.frames.length === 1 ? "Bild" : "Bilder"}. Vorschau vom ersten Bild:`;
  } catch (e) { $("picInfo").textContent = "Vorschau nicht möglich, das Bild wird trotzdem verwendet."; }
}
async function loadState() {
  const st = await api("/api/state");
  s = st.settings; secretUrl = st.secret_image; fill(); preview();
}
function ago(iso) {
  if (!iso) return "noch nie";
  const m = Math.round((Date.now() - new Date(iso)) / 60000);
  return m < 1 ? "gerade eben" : m < 60 ? `vor ${m} min` : `vor ${Math.round(m / 60)} h`;
}
async function status() {
  try {
    const d = await api("/api/data");
    $("status").innerHTML = Object.keys(NAMES).map(id => {
      const e = d[id];
      const [cls, txt] = !e ? ["setup", "aus oder noch nicht geladen"] : e.state === "ok" ? ["ok", "OK"] : e.state === "setup" ? ["setup", "nicht eingerichtet"] : ["bad", "Fehler"];
      return `<tr><td>${esc(NAMES[id])}</td><td><span class="${cls}">${txt}</span>${e && e.error ? `<br><small>${esc(e.error)}</small>` : ""}</td><td>${e ? ago(e.updated) : ""}</td></tr>`;
    }).join("");
  } catch (e) { }
}
loadState().catch(e => toast(e.message, true));
status(); setInterval(status, 10000);
}

const $ = (id) => document.getElementById(id), W = 32, H = 8;

/* Language: German if the browser is set to German, English otherwise. Missing texts fall back to English. */
const LANG = navigator.language.toLowerCase().startsWith("de") ? "de" : "en";
const texts = async (l) => (await fetch(`i18n/${l}.json?v=1`)).json().catch(() => ({}));
const TEXT = Object.assign({}, ...await Promise.all((LANG === "en" ? ["en"] : ["en", LANG]).map(texts)));
const t = (key, values = {}, missing = key) => (TEXT[key] ?? missing).replace(/\{(\w+)\}/g, (all, k) => values[k] ?? all);
document.documentElement.lang = LANG;
document.querySelectorAll("[data-i18n]").forEach((e) => { [...e.childNodes].find((n) => n.nodeType === 3 && n.data.trim()).data = t(e.dataset.i18n); });
for (const a of ["title", "placeholder", "aria-label"]) document.querySelectorAll(`[data-i18n-${a}]`).forEach((e) => e.setAttribute(a, t(e.getAttribute("data-i18n-" + a))));

const COLORS = { "#ffffff": "white", "#ff2020": "red", "#ff8000": "orange", "#ffd500": "yellow", "#20e040": "green", "#00c8ff": "lightblue", "#2850ff": "blue", "#b030ff": "purple", "#ff40a0": "pink", "#7a4a20": "brown", "#ffb890": "skin", "#808080": "grey", "#006030": "darkgreen", "#103080": "darkblue", "#500050": "darkpurple" };
const hex = (n) => "#" + n.toString(16).padStart(6, "0"), num = (h) => parseInt(h.slice(1), 16);

let toastTimer;
function toast(text) {
  $("toast").textContent = text; $("toast").classList.add("show");
  clearTimeout(toastTimer); toastTimer = setTimeout(() => $("toast").classList.remove("show"), 2200);
}
async function api(path, body, method) {
  let r;
  try {
    r = await fetch("api/" + path, body === undefined && !method ? {} :
      { method: method || "POST", headers: { "Content-Type": "application/json" }, body: body == null ? undefined : JSON.stringify(body) });
  } catch { throw new Error(t("error.connection")); }
  const data = await r.json().catch(() => null);
  if (!r.ok) throw new Error(typeof data?.detail === "string" ? t(data.detail) : t("error.failed"));
  return data;
}
const freely = (fn, ok) => async (...a) => { try { await fn(...a); if (ok) toast(ok); } catch (e) { toast(e.message); } };
/* like freely, but a second tap is ignored instead of queued */
const run = (fn, ok) => { let on = false; return async (...a) => { if (on) return; on = true; try { await freely(fn, ok)(...a); } finally { on = false; } }; };
function el(tag, props = {}, ...kids) { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; }
function icon(name) {
  const ns = "http://www.w3.org/2000/svg", s = document.createElementNS(ns, "svg"), u = document.createElementNS(ns, "use");
  s.setAttribute("class", "i"); s.setAttribute("aria-hidden", "true"); u.setAttribute("href", "icons.svg#" + name); s.append(u); return s;
}
function tile(ic, name, onclick, title = name) { return el("button", { onclick, title }, /^\d+$/.test(ic) ? el("b", { textContent: ic }) : icon(ic), name); }

/* Duration: applies to pictures, text, effects, weather, light and clips */
let seconds = +(localStorage.dauer ?? 15) || null;
const DUR = [[5, "5 s"], [15, "15 s"], [60, "1 min"], [300, "5 min"], [null, ""]];
let delay = 0;
function durations() {
  const choice = (list, now, set, last) => list.map(([v, n, tip]) => el("button", { title: tip, ariaLabel: tip, className: v === now ? "on" : "", onclick: () => { set(v); durations(); } }, ...(n ? [n] : [icon(last)])));
  document.querySelectorAll(".duration").forEach((box) => box.replaceChildren(
    el("div", {}, icon("timer"), ...choice(DUR.map(([v, n]) => [v, n, v ? t("length.tip", { n }) : t("length.endless")]), seconds, (v) => { seconds = v; localStorage.dauer = v ?? 0; }, "infinity")),
    el("div", {}, icon("clapperboard"), ...choice([[0, t("delay.none"), t("delay.none.tip")], ...[3, 5, 10].map((n) => [n, t("delay.in", { n }), t("delay.in.tip", { n })])], delay, (v) => { delay = v; }))));
}

/* Stop / again */
let running = [], lastPlay = null, version = 0, busy = 0, mode = "an", nextPoll = 0;
const alive = () => running.filter((r) => r.end == null || r.end > Date.now());
function setRunning(list) {
  running = list.map((r) => ({ label: r.label, total: r.total, end: r.rest == null ? null : Date.now() + r.rest * 1000 }));
  stopButton();
}
function stopButton() {
  running = alive();
  const r = running[0], b = $("stop"), box = $("player");
  box.hidden = !r && !lastPlay && !busy && mode === "an"; b.hidden = !r && !lastPlay && !busy;
  const mine = r && lastPlay && lastPlay[3] === r.label;
  const label = (x) => t("run." + x.label, {}, x.label);
  let name;
  if (busy) name = t("player.wait");
  else if (r) name = running.length > 1 ? running.map(label).join(" + ") : mine ? lastPlay[2] : label(r);
  else if (mode !== "an") name = t(mode === "aus" ? "player.sleeping" : "player.quiet"); else name = lastPlay?.[2] || "";
  if (r?.label === "soon") name = label(r);
  $("nowname").textContent = name;
  $("nowbar").parentElement.style.visibility = r && !busy ? "" : "hidden";
  b.disabled = busy > 0; b.className = r ? "stop" : ""; b.replaceChildren(icon(r ? "square" : "rotate-ccw"), t(r ? "player.stop" : "player.again"));
  b.title = t(r ? "player.stop.tip" : "player.again.tip");
  progress();
}
/* Remaining time and bar run towards the real end time */
function progress() {
  if (alive().length !== running.length) { nextPoll = Date.now() + 600; return stopButton(); }
  const r = running[0]; let time = "", part = 1;
  if (r && !busy) {
    if (r.end == null) time = t("player.until_stop");
    else {
      const left = (r.end - Date.now()) / 1000, s = Math.ceil(left); part = Math.min(1, left / r.total);
      time = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
    }
  }
  if ($("nowtime").textContent !== time) $("nowtime").textContent = time;
  $("nowbar").style.transform = `scaleX(${part})`;
}
setInterval(() => running.length && !document.hidden && progress(), 100);
async function working(fn) {
  busy++; version++; stopButton();
  try { return await fn(); } finally { busy--; version++; stopButton(); }
}
/* label is what the page shows, kind is what the server calls it */
async function play(path, body, kind, label = t("run." + kind)) {
  if (path !== "timer") body = { ...body, delay };
  const now = await working(async () => { await api(path, body); return api("live"); });
  lastPlay = [path, body, label, kind]; setRunning(now.running);
}
function pick(box, btn) { box.querySelectorAll(".on").forEach((b) => b.classList.remove("on")); btn?.classList.add("on"); }

function draw(cv, px, from = 0, cols = W, grid = false) {
  const c = cv.getContext("2d"), s = cv.width / cols;
  c.fillStyle = "#05060a"; c.fillRect(0, 0, cv.width, cv.height);
  for (let y = 0; y < H; y++) for (let x = 0; x < cols; x++) {
    const v = px[y * W + x + from] || 0;
    c.fillStyle = v ? hex(v) : grid ? "#1a1e2c" : "#11141d";
    c.beginPath(); c.roundRect(x * s + s * .07, y * s + s * .07, s * .86, s * .86, s * .22); c.fill();
  }
}

/* Colour picker with a free colour */
function palette(box, onpick, first, extra) {
  const set = (b, c) => { pick(box, b); onpick(c); };
  if (extra) box.append(el("button", { onclick: (e) => set(e.currentTarget, extra[1]), ariaLabel: extra[2], title: extra[2] }, icon(extra[0])));
  Object.keys(COLORS).slice(0, extra ? 14 : 15).forEach((c) => {
    const b = el("button", { ariaLabel: t("color.name", { name: t("color." + COLORS[c]) }), title: t("color." + COLORS[c]), onclick: () => set(b, c) }); b.style.background = c; box.append(b);
    if (c === first) b.classList.add("on");
  });
  const own = el("input", { type: "color", value: "#00ffaa", ariaLabel: t("color.own") }), lab = el("label", { title: t("color.mix") }, own);
  let mixed = false;
  own.onclick = () => mixed && set(lab, own.value); own.onchange = () => { mixed = true; set(lab, own.value); }; box.append(lab);
}

/* Drawing */
let px = new Array(W * H).fill(0), color = 0xffffff, tool = "pen", zoom = 0, undo = [], last = null;
const paint = $("paint"), cols = () => (zoom ? 16 : 32), from = () => (zoom === 2 ? 16 : 0);
function repaint() { paint.width = 1280; paint.height = 1280 / cols() * H; draw(paint, px, from(), cols(), true); }
function cell(e) {
  const r = paint.getBoundingClientRect();
  return [Math.floor((e.clientX - r.left) / r.width * cols()) + from(), Math.floor((e.clientY - r.top) / r.height * H)];
}
function dot(x, y) { if (x >= from() && x < from() + cols() && y >= 0 && y < H) px[y * W + x] = tool === "erase" ? 0 : color; }
function line([x0, y0], [x1, y1]) {
  const n = Math.max(Math.abs(x1 - x0), Math.abs(y1 - y0), 1);
  for (let i = 0; i <= n; i++) dot(Math.round(x0 + (x1 - x0) * i / n), Math.round(y0 + (y1 - y0) * i / n));
}
function flood(x, y) {
  const old = px[y * W + x], todo = [[x, y]]; if (old === color) return;
  while (todo.length) {
    const [a, b] = todo.pop(); if (a < 0 || b < 0 || a >= W || b >= H || px[b * W + a] !== old) continue;
    px[b * W + a] = color; todo.push([a + 1, b], [a - 1, b], [a, b + 1], [a, b - 1]);
  }
}
const remember = () => { undo.push([...px]); if (undo.length > 40) undo.shift(); };
let finger = null;
paint.onpointerdown = (e) => {
  if (finger !== null) return; finger = e.pointerId;
  paint.setPointerCapture(e.pointerId); remember(); const c = cell(e);
  if (tool === "fill") flood(...c); else { last = c; line(c, c); } repaint();
};
paint.onpointermove = (e) => { if (!last || e.pointerId !== finger) return; const c = cell(e); line(last, c); last = c; repaint(); };
paint.onpointerup = paint.onpointercancel = (e) => { if (e.pointerId === finger) last = finger = null; };
document.querySelectorAll("[data-tool]").forEach((b) => b.onclick = () => { tool = b.dataset.tool; pick(b.parentElement, b); });
$("undo").onclick = () => { if (undo.length) { px = undo.pop(); repaint(); } };
$("clear").onclick = () => { remember(); px = px.map(() => 0); repaint(); };
$("zoom").onclick = () => { zoom = (zoom + 1) % 3; $("zoom").replaceChildren(icon(["zoom-in", "panel-left", "panel-right"][zoom]), el("small", { textContent: t(["tool.zoom", "tool.left", "tool.right"][zoom]) })); repaint(); };
palette($("palette"), (c) => { color = num(c); if (tool === "erase") document.querySelector('[data-tool="pen"]').click(); }, "#ffffff");
document.querySelectorAll("[data-show]").forEach((b) => b.onclick = run(async () => {
  const keep = b.dataset.show === "1"; if (!px.some(Boolean)) throw new Error(t("draw.first"));
  if (keep) { await api("show", { pixels: px, keep }); toast(t("kept")); } else await play("show", { pixels: [...px], seconds }, "image");
}));
$("save").onclick = run(async () => {
  if (!px.some(Boolean)) throw new Error(t("draw.first")); await api("drawings", { pixels: px }); await gallery();
}, t("saved"));
function thumb(pixels, onclick, ondelete) {
  const c = el("canvas", { width: 320, height: 80, onclick, title: onclick ? t("draw.open") : "" }); draw(c, pixels);
  return el("div", {}, c, el("button", { title: t("delete"), ariaLabel: t("delete"), onclick: ondelete }, icon("x")));
}
async function gallery() {
  const list = await api("drawings");
  $("gallery").replaceChildren(...list.map((d) => thumb(d.pixels, () => { remember(); px = [...d.pixels]; repaint(); scrollTo({ top: 0, behavior: "smooth" }); },
    run(async () => { if (confirm(t("draw.confirm"))) { await api("drawings/" + d.id, null, "DELETE"); await gallery(); } }))));
  if (!list.length) $("gallery").append(el("p", { className: "empty", textContent: t("draw.empty") }));
}

/* Text */
let msgColor = "#ffffff", rainbow = false, msgMelody = null;
palette($("msgcolors"), (c) => { rainbow = c === "rainbow"; if (!rainbow) msgColor = c; else if (msgStyle !== "normal") setStyle("normal"); }, "#ffffff", ["rainbow", "rainbow", t("color.rainbow")]);
let msgStyle = "normal", msgColor2 = "#00c8ff", msgSpeed = "normal", msgFx = null;
palette($("msgcolors2"), (c) => { msgColor2 = c; }, msgColor2);
function setStyle(v) {
  msgStyle = v; pick(document.querySelector("[data-style]").parentElement, document.querySelector(`[data-style="${v}"]`)); $("msgcolors2").hidden = v !== "verlauf";
  if (v !== "normal" && rainbow) $("msgcolors").children[1].click();
}
document.querySelectorAll("[data-style]").forEach((b) => b.onclick = () => setStyle(b.dataset.style));
document.querySelectorAll("[data-speed]").forEach((b) => b.onclick = () => { msgSpeed = b.dataset.speed; pick(b.parentElement, b); });
$("send").onclick = run(async () => {
  const text = $("msg").value.trim(); if (!text) throw new Error(t("msg.first"));
  await play("message", { text, color: msgColor, color2: msgColor2, rainbow, style: msgStyle, speed: msgSpeed, effect: msgFx, melody: msgMelody, seconds }, "text", t("msg.quote", { text })); $("msg").blur();
});
$("msg").onkeydown = (e) => { if (e.key === "Enter") $("send").click(); };

/* Effects */
const FX = { Fireworks: "rocket", Matrix: "code", Snake: "worm", PingPong: "circle-dot", BrickBreaker: "brick-wall", LookingEyes: "eye", Plasma: "flame", PlasmaCloud: "cloud", Pacifica: "waves", TwinklingStars: "star", ColorWaves: "rainbow", Radar: "radar", Ripple: "droplet", TheaterChase: "lightbulb", Checkerboard: "grid-3x3", SwirlIn: "orbit", SwirlOut: "orbit", MovingLine: "minus", Fade: "palette" };
[["power", "clear"], ["snowflake", "snow"], ["cloud-rain", "rain"], ["cloud-drizzle", "drizzle"], ["wind", "storm"], ["cloud-lightning", "thunder"], ["thermometer-snowflake", "frost"]]
  .forEach(([i, v]) => { const n = t("weather." + v), b = tile(i, n, run(async () => { if (v === "clear") { await api("overlay", { name: v }); nextPoll = 0; } else await play("overlay", { name: v, seconds }, "weather", n); pick($("overlays"), b); })); b.dataset.v = v; $("overlays").append(b); });
let moodColor = null; const sendMood = freely(async () => { const b = { color: moodColor, brightness: +$("moodb").value, seconds }; if (moodColor) await play("mood", b, "light"); else { await api("mood", b); nextPoll = 0; } });
palette($("mood"), (c) => { moodColor = c === "off" ? null : c; sendMood(); }, null, ["power", "off", t("light.off")]);
$("moodb").onchange = () => moodColor && sendMood();
$("volume").onchange = run(() => api("clock", { volume: +$("volume").value }));

/* Previews are our own drawings, see tools/previews.py */
const preview = (f) => el("img", { src: `fx/${f}.gif?v=4`, loading: "lazy", alt: "" });
Object.keys(FX).forEach((f) => $("effects").append(el("button", { title: t("fx.tip", { name: t("fx." + f) }), onclick: run(() => play("effect", { name: f, seconds }, "effect", t("fx." + f))) }, preview(f), t("fx." + f))));
["", "TwinklingStars", "Fireworks", "Matrix", "Radar", "Pacifica", "PlasmaCloud", "Plasma"].forEach((f) => {
  const b = el("button", { title: f ? t("msg.background.tip", { name: t("fx." + f) }) : t("msg.background.none.tip"), className: f ? "" : "on", onclick: () => { msgFx = f || null; pick($("msgfx"), b); } }, ...(f ? [preview(f), t("fx." + f)] : [t("msg.background.none")]));
  $("msgfx").append(b);
});

/* Clips */
let request = 0, keepClip = false, cat = "voll", page = 1, layout = "viermal";
document.querySelectorAll("[data-layout]").forEach((b) => b.onclick = () => { layout = b.dataset.layout; pick(b.parentElement, b); });
document.querySelectorAll("[data-keep]").forEach((b) => b.onclick = () => { keepClip = b.dataset.keep === "1"; pick(b.parentElement, b); });
[["sparkles", "voll"], ["clapperboard", "video"], ["flame", "popular"], ["gamepad-2", "games"], ["smile", "emoji"], ["cat", "animals"], ["film", "cartoons_movies"], ["trophy", "sport"], ["pizza", "food"], ["party-popper", "holidays"], ["trees", "environment"]]
  .forEach(([ic, v]) => { const n = t("cat." + v), b = el("button", { title: t("clips.tip", { name: n }), onclick: () => { pick($("cats"), b); cat = v; page = 1; $("library").replaceChildren(); library(); } }, icon(ic), n); if (v === cat) b.className = "on"; $("cats").append(b); });
const library = freely(async () => {
  const mine = ++request;
  const full = cat === "voll" || cat === "video"; $("library").classList.toggle("full", full); $("layouts").hidden = full; $("more").hidden = true;
  const list = await api(`library?category=${cat}&page=${page}`); if (mine !== request) return;
  $("library").append(...list.map((i) => ({ id: i.id, name: i.name ?? t("clip." + i.id) })).map((i) => el("button", { ariaLabel: i.name, title: i.name, onclick: run(async () => {
    toast(t("player.wait")); if (keepClip) { await api("clip", { id: i.id, layout, keep: true }); toast(t("kept")); await refresh(); } else { await play("clip", { id: i.id, layout, seconds }, "clip", i.name); toast(t("player.playing")); }
  }) }, el("img", { src: "api/library/" + i.id, loading: "lazy", alt: "" }), full ? i.name : "")));
  $("more").hidden = full || !list.length;
  bottom.unobserve($("more")); bottom.observe($("more"));  // fires at once if the end is still visible
});
/* Load more automatically at the end of the list */
let loaded = 0;
const bottom = new IntersectionObserver(([e]) => { if (e.isIntersecting && loaded !== request) { loaded = request; page++; library(); } }, { rootMargin: "400px" });

/* Clock and timer */
let minutesOnly = localStorage.minutesOnly === "1", timerMelody = localStorage.timerMelody ?? "sieg";
document.querySelectorAll("[data-minutes]").forEach((b) => {
  const on = b.dataset.minutes === "1"; b.classList.toggle("on", on === minutesOnly);
  b.onclick = () => { minutesOnly = on; localStorage.minutesOnly = +on; pick(b.parentElement, b); };
});
const startTimer = run(async (min) => { if (busy) return; toast(t("timer.loading")); await play("timer", { seconds: Math.round(min * 60), minutes_only: minutesOnly, melody: timerMelody || null, lang: LANG }, "timer"); toast(t("timer.running")); });
[1, 3, 5, 10, 15, 20, 30, 45].forEach((m) => $("presets").append(tile(String(m), t("timer.min"), () => startTimer(m), t("timer.preset", { n: m }))));
$("tstart").onclick = () => { const m = +$("mins").value; m >= 1 && m <= 99 ? startTimer(m) : toast(t("timer.range")); };
["clock", "calendar", "calendar-days", "notebook-text", "notebook-text", "hash", "binary"].forEach((ic, i) => {
  const b = tile(ic, t("design." + i), run(async () => { await api("clock", { design: i }); pick($("designs"), b); })); $("designs").append(b);
});
palette($("timecolors"), freely((c) => api("clock", { color: c })), null);
$("bri").onchange = run(async () => { await api("clock", { brightness: +$("bri").value }); $("abri").checked = false; });
$("abri").onchange = run(() => api("clock", { auto_brightness: $("abri").checked }));
for (const [k, ic] of [["TIM", "clock"], ["DAT", "calendar"], ["TEMP", "thermometer"], ["HUM", "droplets"], ["BAT", "battery"]])
  $("screens").append(el("label", { className: "switch" }, el("span", {}, icon(ic), t("screen." + k)), el("input", { type: "checkbox", id: "s_" + k, onchange: () => setScreens() })));
const setScreens = freely(async () => {
  try { await api("screens", Object.fromEntries(["TIM", "DAT", "TEMP", "HUM", "BAT"].map((k) => [k, $("s_" + k).checked]))); } finally { await refresh(); }
});

$("stop").onclick = run(async () => {
  if (running.length) { await working(() => api("stop", null)); running = []; stopButton(); await refresh(); } else if (lastPlay) await play(...lastPlay);
});

/* State */
let ready = false, melodyKey = "";
async function refresh() {
  const s = await api("state");
  s.melodies.forEach((m) => { m.name ??= t("melody." + m.id); });
  const key = s.melodies.map((m) => m.id + m.name).join();
  if (key !== melodyKey) {
    melodyKey = key; msgMelody = null;
    $("melodies").replaceChildren(...s.melodies.map((m) => tile(m.icon, m.name, freely(() => api("melody/" + m.id, null)), t("sound.tip", { name: m.name }))));
    $("msgmelody").replaceChildren(...s.melodies.map((m) => {
      const b = el("button", { title: t("msg.sound.tip", { name: m.name }), onclick: () => { const on = msgMelody !== m.id; msgMelody = on ? m.id : null; pick($("msgmelody"), on ? b : null); } }, icon(m.icon), m.name);
      return b;
    }));
    if (!s.melodies.some((m) => m.id === timerMelody)) timerMelody = "";
    $("timermelody").replaceChildren(...[{ id: "", icon: "volume-x", name: t("melody.none") }, ...s.melodies].map((m) => {
      const b = el("button", { title: t("timer.sound.tip", { name: m.name }), className: m.id === timerMelody ? "on" : "", onclick: () => { timerMelody = localStorage.timerMelody = m.id; pick($("timermelody"), b); } }, icon(m.icon), m.name);
      return b;
    }));
    $("own").replaceChildren(...s.melodies.filter((m) => m.own).map((m) => el("div", { className: "own" }, m.name, el("button", { className: "ghost", title: t("own.delete"), ariaLabel: t("own.delete"), onclick: run(async () => { await api("admin/melodies/" + m.id, null, "DELETE"); await refresh(); }) }, icon("trash-2")))));
  }
  $("keptbox").hidden = !s.kept.length;
  $("kept").replaceChildren(...s.kept.map((k) => {
    const del = run(async () => { await api("kept/" + k.id, null, "DELETE"); await refresh(); });
    if (k.type === "bild") return thumb(k.pixels, null, del);
    return el("div", {}, el("img", { src: "api/library/" + k.icon, alt: t("clock.clip") }), el("button", { title: t("remove"), ariaLabel: t("remove"), onclick: del }, icon("x")));
  }));
  mode = s.mode; stopButton();
  $("volume").max = s.max_volume; $("volume").value = s.volume;
  $("offline").hidden = s.online; $("offline").textContent = s.error ? t(s.error) : "";
  ready = s.online; nextRefresh = Date.now() + 3000; if (!ready) return;
  $("bri").value = s.brightness; $("abri").checked = s.auto_brightness;
  pick($("designs"), $("designs").children[s.design]); pick($("overlays"), document.querySelector(`[data-v="${s.overlay || "clear"}"]`));
  for (const k in s.screens) $("s_" + k).checked = s.screens[k];
  $("info").textContent = t("parents.info", { battery: s.battery, wifi: s.wifi, quality: t(s.wifi > -67 ? "wifi.good" : s.wifi > -76 ? "wifi.fair" : "wifi.weak") });
}
let fails = 0, nextRefresh = 0;
/* The live picture reads the clock's screen every second, so it is opt-in and stops after 2 minutes.
   Otherwise the page only asks the server every 5 s and counts the remaining time itself. */
let liveUntil = 0;
function setLive(on) {
  liveUntil = on ? Date.now() + 120000 : 0; nextPoll = 0;
  $("live").hidden = !on; $("livebtn").classList.toggle("on", on); $("livebtn").setAttribute("aria-pressed", on);
  $("livebtn").title = t(on ? "live.off" : "live.on_limited");
  if (on) draw($("live"), []);
}
$("livebtn").onclick = () => setLive(!liveUntil);
async function tick() {
  if (!document.hidden) try {
    if (liveUntil && Date.now() > liveUntil) setLive(false);
    if (liveUntil || Date.now() >= nextPoll) {
      const seen = version, on = liveUntil > 0, l = await api("live" + (on ? "?screen=1" : ""));
      nextPoll = Date.now() + 5000; fails = 0; mode = l.mode;
      if (l.screen && liveUntil) draw($("live"), l.screen);
      if (seen === version) setRunning(l.running);
    }
    if (!ready && Date.now() >= nextRefresh) await refresh();
  } catch (e) { nextPoll = Date.now() + 5000; if (++fails === 3) toast(e.message); }
  setTimeout(tick, 1000);
}
document.addEventListener("visibilitychange", () => { if (document.hidden) setLive(false); else { nextPoll = 0; refresh().catch(() => {}); } });
document.querySelectorAll("[data-tab]").forEach((b) => b.onclick = () => {
  pick(b.parentElement, b); document.querySelectorAll("main>section").forEach((s) => { s.hidden = s.id !== b.dataset.tab; }); scrollTo(0, 0);
  if (b.dataset.tab === "clips" && !$("library").children.length) library();
  if (b.dataset.tab === "eltern") openAdmin().catch((e) => toast(e.message));
  else if (!$("parent").hidden) { $("parent").hidden = true; api("admin/logout", null).catch(() => {}); }
  if (b.dataset.tab === "uhr") refresh().catch((e) => toast(e.message));
});

/* Parents */
const F = ["leise", "aus", "an"];
let maxVolume = 15;
async function openAdmin() {
  const a = await api("admin"); $("login").hidden = a.open; $("parent").hidden = !a.open; if (a.open) $("pw").value = "";
  $("logintitle").textContent = t(a.setup ? "parents.setup" : "parents.title");
  if (!a.open) return;
  maxVolume = a.max_volume; $("ren").checked = a.rules.enabled; $("qbri").value = a.rules.quiet_brightness;
  for (const d of ["woche", "ende"]) for (const f of F) $(`${d}_${f}`).value = a.rules[d][f];
  clockId = ""; await showClocks();
}
/* Connection: clocks found and login */
let clockId = "";
async function showClocks(search = false) {
  const c = await api("admin/clock" + (search ? "?search=1" : "")); if (!clockId) { clockId = c.id; $("cuser").value = c.user; }
  $("cpass").placeholder = t(c.user ? "access.unchanged" : "access.password"); $("search").hidden = c.fixed;
  const list = c.found.some((f) => f.id === c.id) || !c.address ? c.found : [{ id: c.id, url: c.address }, ...c.found];
  $("clocks").replaceChildren(...list.map((f) => el("label", { className: "switch" }, el("span", {}, icon("clock"), `${f.id || t("access.fixed")} · ${new URL(f.url).hostname}`),
    el("input", { type: "radio", name: "clock", checked: f.id === clockId, onchange: () => { clockId = f.id; } }))));
  if (!list.length) $("clocks").append(el("p", { className: "empty", textContent: t("access.none") }));
  return c.searching;
}
$("search").onclick = run(async () => {
  toast(t("access.searching")); let on = await showClocks(true);
  for (let i = 0; i < 12 && on && !$("parent").hidden; i++) { await new Promise((r) => setTimeout(r, 1000)); on = await showClocks(); }
  toast(t("access.searched"));
});
const submit = (id, fn, ok) => { $(id).onsubmit = (e) => { e.preventDefault(); run(fn, ok)(); }; };
submit("login", async () => { await api("admin/login", { password: $("pw").value }); await openAdmin(); await refresh(); });
submit("rules", async () => {
  const times = (d) => Object.fromEntries(F.map((f) => [f, $(`${d}_${f}`).value]));
  await api("admin", { max_volume: maxVolume, rules: { enabled: $("ren").checked, quiet_brightness: +$("qbri").value, woche: times("woche"), ende: times("ende") } }); await refresh();
}, t("saved"));
submit("addmelody", async () => { await api("admin/melodies", { name: $("mname").value.trim(), notes: $("mnotes").value }); $("addmelody").reset(); await refresh(); }, t("own.added"));
submit("access", async () => {
  await api("admin/clock", { id: clockId || null, user: $("cuser").value.trim(), password: $("cpass").value || null });
  $("cpass").value = ""; await showClocks(); await refresh();
}, t("access.connected"));
$("logout").onclick = run(async () => { await api("admin/logout", null); await openAdmin(); });

durations(); stopButton(); repaint(); api("admin/logout", null).catch(() => {}); gallery().catch(() => {}); library(); tick();

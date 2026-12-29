// Seite "Lichtsteuerung" in der Seitenleiste. Ohne Build-Schritt, nutzt die Farben des HA-Designs.
//
// Aufbau: links die Räume, rechts der gewählte Raum mit den Reitern Licht, Zeitplan und
// Einstellungen. Auf schmalen Bildschirmen ist der Raum eine eigene Seite (/lichtsteuerung/<id>).
const DAYS = { mon: "Mo", tue: "Di", wed: "Mi", thu: "Do", fri: "Fr", sat: "Sa", sun: "So" };
const PRESETS = { all: Object.keys(DAYS), work: ["mon", "tue", "wed", "thu", "fri"], weekend: ["sat", "sun"] };
const MODES = {
  motion: "Bei Bewegung",
  on: "Die ganze Zeit",
  hold: "Nur per Schalter, Bewegung hält es an",
  off: "Gar nicht, Automatik macht Pause",
};
const OUTSIDE = { motion: "Bei Bewegung, 100 %", off: "Automatik schaltet nichts ein" };
const COMMANDS = {
  on: "An",
  off: "Aus",
  toggle: "An oder aus",
  brighter: "Heller",
  darker: "Dunkler",
  full: "Alles auf 100 %",
  resume: "Zurück zur Automatik",
  all_off: "Alle Räume aus",
  none: "Nichts",
};
// "3_double" wird zu "Taste 3, doppelt"
const pressName = (action) => {
  const known = {
    single: "einfach", press: "einfach", pressed: "einfach", short_release: "einfach", multi_press_1: "einfach", click: "einfach",
    double: "doppelt", double_press: "doppelt", multi_press_2: "doppelt", hold: "lang", long: "lang", long_press: "lang",
    triple: "dreifach", multi_press_3: "dreifach", on: "An", off: "Aus", toggle: "Umschalten",
    brightness_move_up: "Heller, lang", brightness_move_down: "Dunkler, lang", brightness_step_up: "Heller", brightness_step_down: "Dunkler",
  };
  const m = action.match(/^(?:button_)?(\d+)_(.+)$/);
  if (m) return `Taste ${m[1]}, ${known[m[2]] || m[2]}`;
  return known[action] ? known[action][0].toUpperCase() + known[action].slice(1) : action;
};
const KINDS = {
  light: "Lichter",
  motion: "Bewegungsmelder",
  remote: "Taster und Fernbedienungen",
  lux: "Helligkeitssensoren",
  relay: "Steckdosen und Relais (schalten wie ein Licht)",
};
const START = { time: "Uhrzeit", sunrise: "Sonnenaufgang", sunset: "Sonnenuntergang" };
const SETUP_URL = "/config/integrations/integration/lichtsteuerung";

const esc = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const num = (v) => Number(v).toLocaleString("de-DE");

// Farbtemperatur als Farbe zwischen Kerzenlicht und Tageslicht
const tint = (kelvin) => {
  const stops = [
    [1800, 255, 147, 41],
    [2700, 255, 190, 105],
    [4000, 255, 224, 170],
    [6500, 214, 232, 255],
  ];
  const k = Math.min(6500, Math.max(1800, kelvin || 3000));
  const i = Math.max(1, stops.findIndex((s) => k <= s[0]));
  const [a, b] = [stops[i - 1], stops[i]];
  const t = (k - a[0]) / (b[0] - a[0]);
  return `rgb(${[1, 2, 3].map((n) => Math.round(a[n] + (b[n] - a[n]) * t)).join(",")})`;
};
const shade = (s) => (s.color ? `rgb(${s.color.join(",")})` : tint(s.kelvin));
const blockStyle = (s) =>
  s.mode === "off"
    ? ""
    : `background:color-mix(in srgb, ${shade(s)} ${25 + s.brightness * 0.75}%, var(--night))`;
const daysText = (days) =>
  days.length === 7
    ? "Jeden Tag"
    : { "mon,tue,wed,thu,fri": "Mo bis Fr", "sat,sun": "Sa und So" }[Object.keys(DAYS).filter((d) => days.includes(d)).join()] ||
      Object.keys(DAYS).filter((d) => days.includes(d)).map((d) => DAYS[d]).join(", ");
// "18:00" oder "30 min nach Sonnenuntergang (16:24)"
const whenText = (type, time, offset, today) => {
  if (type === "time") return time.slice(0, 5);
  const at = offset ? `${Math.abs(offset)} min ${offset < 0 ? "vor" : "nach"} ${START[type]}` : START[type];
  return today ? `${at} (${today})` : at;
};
const spanText = (s) => {
  const from = whenText(s.start_type, s.time, s.offset, s.from);
  if (!s.end_type) return `Ab ${from}`;
  const to = whenText(s.end_type, s.end_time, s.end_offset, s.to);
  return from === to ? (s.start_type === "time" && from === "00:00" ? "Ganzer Tag" : `Ab ${from}, 24 Stunden`) : `${from} bis ${to}`;
};
const whiteName = (k) => (k < 2450 ? "Kerzenlicht" : k < 3350 ? "Warmweiß" : k < 5000 ? "Neutralweiß" : "Kaltweiß");
const lightText = (s) =>
  s.mode === "off"
    ? "Automatik macht Pause"
    : `${s.brightness} %${s.color ? ", Farbe" : s.kelvin ? `, ${whiteName(s.kelvin)}` : ""}, ${{ motion: "bei Bewegung", on: "die ganze Zeit an", hold: "nur per Schalter" }[s.mode]}`;
const presetText = (c) => {
  const light = { on: `Licht ${c.brightness} %${c.color ? ", Farbe" : c.kelvin ? `, ${whiteName(c.kelvin)}` : ""}`, off: "Licht aus", keep: "Licht bleibt" }[c.light];
  return `${light}${c.pause ? ", Automatik aus" : ""}`;
};
const againText = (c) =>
  ({ auto: c.pause ? "Automatik wieder an" : "zurück zur Automatik", off: `Licht aus${c.pause ? ", Automatik wieder an" : ""}`, repeat: "dasselbe noch einmal" })[c.again];
const partOfDay = (s) => {
  if (s.start_type !== "time") return s.start_type === "sunrise" ? "Morgen" : "Abend";
  const hour = Number(s.time.slice(0, 2));
  return hour >= 5 && hour < 10 ? "Morgen" : hour >= 10 && hour < 17 ? "Tag" : hour >= 17 && hour < 22 ? "Abend" : "Nacht";
};
// Lässt der Plan an keinem Tag eine Lücke?
const coversAll = (plan) => {
  if (plan.some((s) => !s.end_type)) return true;
  const minutes = (t) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3));
  const free = new Set(Array.from({ length: 7 * 1440 }, (_, i) => i));
  for (const s of plan.filter((x) => x.from && x.to)) {
    const length = (minutes(s.to) - minutes(s.from) + 1440) % 1440 || 1440;
    for (const d of s.days) {
      const start = Object.keys(DAYS).indexOf(d) * 1440 + minutes(s.from);
      for (let i = 0; i < length; i++) free.delete((start + i) % (7 * 1440));
    }
  }
  return !free.size;
};
const overlaps = (plan) => {
  const ranges = plan.filter((s) => s.from && s.to).map((s) => ({ days: s.days, parts: s.from < s.to ? [[s.from, s.to]] : [[s.from, "24:00"], ["00:00", s.to]] }));
  return ranges.some((a, i) =>
    ranges.slice(i + 1).some((b) => a.days.some((d) => b.days.includes(d)) && a.parts.some(([x, y]) => b.parts.some(([u, v]) => x < v && u < y)))
  );
};
// Manche Lampen vertauschen warm und kalt, gespiegelt wird wie in der Lampe in Mired
const swapKelvin = (k, min, max) => Math.min(max, Math.max(min, Math.round(1 / (1 / min + 1 / max - 1 / Math.min(max, Math.max(min, k))))));
const COLOR_MODES = ["hs", "xy", "rgb", "rgbw", "rgbww"];
const WHITES = [
  ["Kerze", 2200],
  ["Warm", 2700],
  ["Neutral", 4000],
  ["Tageslicht", 6000],
];
const COLORS = [
  ["Rot", 0, 100],
  ["Orange", 28, 100],
  ["Gelb", 50, 90],
  ["Grün", 120, 90],
  ["Türkis", 175, 85],
  ["Blau", 230, 95],
  ["Violett", 275, 90],
  ["Rosa", 325, 65],
];
const TABS = { light: "Licht", plan: "Zeitplan", settings: "Einstellungen" };
const WIDE = window.matchMedia("(min-width: 1000px)");

// Farbton und Sättigung wie in Home Assistant, bei voller Helligkeit
const hsToRgb = ([h, s]) => {
  const f = (n) => {
    const k = (n + h / 60) % 6;
    return Math.round(255 * (1 - (s / 100) * Math.max(0, Math.min(k, 4 - k, 1))));
  };
  return [f(5), f(3), f(1)];
};
const rgbToHs = ([r, g, b]) => {
  const max = Math.max(r, g, b);
  const d = max - Math.min(r, g, b);
  if (!d) return [0, 0];
  const h = max === r ? ((g - b) / d + 6) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return [Math.round(h * 60), Math.round((d / max) * 100)];
};
// Dunkles oder helles Symbol, je nachdem was auf der Farbe besser zu sehen ist
const ink = (color) => {
  const [r, g, b] = (color?.match(/\d+/g) || [255, 255, 255]).map(Number);
  return r * 0.3 + g * 0.59 + b * 0.11 < 110 ? "#fff" : "#2a2015";
};
const css = (rgb) => `rgb(${rgb.join(",")})`;

const CSS = `
:host { display:block; min-height:100vh; background:var(--primary-background-color); color:var(--primary-text-color);
  font-family:var(--ha-font-family-body, Roboto, sans-serif); font-size:14px; line-height:1.4;
  --line:var(--divider-color); --soft:var(--secondary-text-color); --accent:var(--primary-color); --night:#2b3140;
  --track:color-mix(in srgb, var(--primary-text-color) 12%, transparent); }
:host(.glass) { --line:color-mix(in srgb, var(--primary-text-color) 22%, transparent); }
* { box-sizing:border-box; }
button { font:inherit; color:inherit; cursor:pointer; }
button:disabled { cursor:default; }
button:focus-visible, a:focus-visible, select:focus-visible, input:focus-visible, .sw input:focus-visible + i { outline:2px solid var(--accent); outline-offset:2px; }
ha-icon { --mdc-icon-size:22px; flex:none; }
.soft { color:var(--soft); } .active { color:var(--accent); font-weight:500; } .err { color:var(--error-color); } .err:empty { display:none; }
.grow { flex:1; min-width:0; } [hidden] { display:none !important; }
.sr { position:absolute; width:1px; height:1px; overflow:hidden; clip-path:inset(50%); }

header { position:sticky; top:0; z-index:3; display:flex; align-items:center; gap:4px; height:var(--header-height,56px); padding:0 12px;
  background:var(--header-surface,var(--app-header-background-color,var(--primary-color))); color:var(--app-header-text-color,#fff); }
header h1 { flex:1; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; margin:0 0 0 4px; font-size:20px; font-weight:400; }
.hb { display:inline-flex; align-items:center; justify-content:center; gap:8px; min-width:44px; min-height:44px; padding:0 10px; border:0; border-radius:22px; background:none; }
.hb:hover { background:color-mix(in srgb, currentColor 10%, transparent); } .hb:focus-visible { outline-color:currentColor; }

#app { display:grid; grid-template-columns:minmax(320px,400px) minmax(0,1fr); gap:24px; align-items:start; max-width:1280px; margin:0 auto; padding:20px; }
#app.empty { display:block; text-align:center; padding:64px 16px; }
#detail { position:sticky; top:calc(var(--header-height,56px) + 20px); min-width:0; }
#rooms { display:grid; gap:10px; min-width:0; }
.box { background:var(--ha-card-background,var(--card-background-color)); border:1px solid var(--ha-card-border-color,var(--line));
  border-radius:var(--ha-card-border-radius,12px); box-shadow:var(--ha-card-box-shadow,none); backdrop-filter:var(--ha-card-backdrop-filter,none); }
:host(.glass) .box { border-color:var(--line); }

.room { padding:10px; }
.room.sel { border-color:var(--accent) !important; box-shadow:inset 0 0 0 1px var(--accent); }
.line { display:flex; align-items:center; gap:12px; }
.pow { display:grid; place-items:center; width:44px; height:44px; flex:none; padding:0; border:0; border-radius:50%; background:var(--track); color:var(--soft); }
.pow.on { background:var(--c); color:var(--ink); }
.open { flex:1; min-width:0; display:flex; align-items:center; gap:8px; min-height:44px; padding:0; border:0; background:none; text-align:left; }
.open b { display:block; font-size:16px; font-weight:500; overflow-wrap:anywhere; }
.room .slider { margin-top:10px; }

.slider { position:relative; display:block; height:40px; }
.slider input { appearance:none; -webkit-appearance:none; display:block; width:100%; height:100%; margin:0; border-radius:10px; cursor:pointer; touch-action:pan-y;
  background:var(--bg, linear-gradient(to right, var(--c) var(--v), var(--track) var(--v))); }
.slider input::-webkit-slider-runnable-track { height:100%; background:none; }
.slider input::-moz-range-track { height:100%; background:none; }
.slider input::-webkit-slider-thumb { -webkit-appearance:none; width:10px; height:100%; border:2px solid rgba(30,30,40,.55); border-radius:6px; background:#fff; }
.slider input::-moz-range-thumb { width:6px; height:36px; border:2px solid rgba(30,30,40,.55); border-radius:6px; background:#fff; }
.room .slider { height:28px; }

.dhead { display:flex; align-items:center; gap:14px; margin-bottom:16px; }
.dhead .pow { width:56px; height:56px; } .dhead ha-icon { --mdc-icon-size:28px; }
.dhead h2 { margin:0; font-size:24px; font-weight:500; line-height:1.2; overflow-wrap:anywhere; }
.sw { display:inline-flex; align-items:center; gap:10px; min-height:44px; cursor:pointer; }
.sw input { position:absolute; opacity:0; }
.sw i { flex:none; width:44px; height:26px; border-radius:13px; background:var(--soft); position:relative; transition:background .15s; }
.sw i::after { content:""; position:absolute; top:3px; left:3px; width:20px; height:20px; border-radius:50%; background:#fff; transition:left .15s; }
.sw input:checked + i { background:var(--accent); } .sw input:checked + i::after { left:21px; }
.tabs { display:flex; gap:4px; margin-bottom:16px; border-bottom:1px solid var(--line); }
.tabs button { min-height:44px; padding:0 16px; border:0; border-bottom:3px solid transparent; background:none; color:var(--soft); font-weight:500; }
.tabs button[aria-selected=true] { border-color:var(--accent); color:var(--primary-text-color); }
#panes { display:grid; gap:12px; }
.pad { padding:16px; } .pad h3 { margin:0 0 12px; font-size:16px; font-weight:500; }
.lamp { padding:12px 16px; }
.ctl { display:grid; gap:12px; margin-top:12px; }
.cap { display:flex; justify-content:space-between; margin-bottom:6px; color:var(--soft); } .cap output { color:var(--primary-text-color); font-variant-numeric:tabular-nums; }
.sws { display:flex; flex-wrap:wrap; gap:10px; }
.sws button { width:40px; height:40px; padding:0; border:2px solid color-mix(in srgb, var(--primary-text-color) 25%, transparent); border-radius:50%; background:var(--c); }
.facts { display:grid; gap:6px; } .facts div { display:flex; align-items:center; gap:8px; }
.set { display:flex; align-items:center; gap:4px; min-height:52px; } .set + .set { border-top:1px solid var(--line); }
.set span:first-child { flex:1; } .two { display:grid; grid-template-columns:1fr 1fr; gap:8px; } .two select { max-width:none; }
.set .val { min-width:84px; padding:0 8px; } .set output { min-width:84px; text-align:center; font-variant-numeric:tabular-nums; }
.go { display:flex; align-items:center; gap:14px; width:100%; min-height:56px; padding:8px 0; border:0; background:none; text-align:left; }
.go + .go { border-top:1px solid var(--line); } .go small { display:block; color:var(--soft); font-size:13px; }

.row { display:flex; flex-wrap:wrap; gap:8px; align-items:center; }
.btn { display:inline-flex; align-items:center; justify-content:center; gap:8px; min-height:44px; min-width:44px; padding:0 16px; border:1px solid var(--line);
  border-radius:10px; background:none; }
.btn:hover { background:color-mix(in srgb, var(--primary-text-color) 6%, transparent); }
.btn.main { background:var(--accent); border-color:var(--accent); color:var(--text-primary-color,#fff); }
.btn.danger { color:var(--error-color); }
.chips { display:flex; flex-wrap:wrap; gap:6px; }
.chip { display:inline-flex; align-items:center; justify-content:center; gap:8px; min-width:44px; min-height:40px; padding:0 12px; border:1px solid var(--line); border-radius:20px; background:none; }
.chip i { width:14px; height:14px; border-radius:50%; background:var(--c); border:1px solid rgba(0,0,0,.25); }
.chip[aria-pressed=true] { background:var(--accent); border-color:var(--accent); color:var(--text-primary-color,#fff); }
.sample.off { background:repeating-linear-gradient(45deg,var(--line) 0 4px,transparent 4px 9px); }
.seg { display:flex; align-items:center; gap:12px; width:100%; min-height:56px; padding:6px 8px; border:0; border-radius:8px; background:none; text-align:left; }
button.seg:hover { background:color-mix(in srgb, var(--primary-text-color) 6%, transparent); }
.seg .body { flex:1; min-width:0; }
.seg + .seg { border-top:1px solid var(--line); border-radius:0; } .seg b { font-size:16px; font-weight:500; } .seg select { margin-top:4px; max-width:100%; }
.seg em { display:inline-block; margin-left:8px; padding:0 8px; border-radius:10px; background:var(--accent); color:var(--text-primary-color,#fff); font-size:12px; font-style:normal; }
.whens { display:grid; gap:8px; } .when { display:grid; grid-template-columns:40px 1.2fr 1fr; gap:8px; align-items:center; } .when .lab { margin:0; } .when select, .when input { width:100%; max-width:none; min-width:0; }
.sum { margin:0; padding:12px; border-radius:8px; background:color-mix(in srgb, var(--accent) 12%, transparent); }
.sample { width:16px; height:48px; border-radius:4px; flex:none; }

dialog { width:min(520px,calc(100vw - 24px)); max-height:calc(100dvh - 24px); padding:0; border:0; border-radius:16px; color:var(--primary-text-color);
  background:var(--surface); overflow:auto; }
dialog::backdrop { background:rgba(0,0,0,.5); }
dialog form { padding:20px; display:grid; gap:16px; }
dialog h2 { margin:0; font-size:20px; font-weight:500; } dialog h3 { margin:12px 0 4px; font-size:16px; font-weight:500; }
fieldset { border:0; margin:0; padding:0; min-width:0; } legend, .lab { padding:0; margin-bottom:6px; font-weight:500; }
input[type=text], input[type=time], input[type=number] { font:inherit; width:100%; min-height:44px; padding:0 12px; border:1px solid var(--soft); border-radius:8px;
  background:transparent; color:inherit; color-scheme:light dark; }
.opt { display:flex; gap:10px; align-items:center; min-height:40px; cursor:pointer; }
.opt:has(input:disabled) { opacity:.6; cursor:default; }
.opt input { width:20px; height:20px; margin:0; accent-color:var(--accent); flex:none; }
.opt small { display:block; color:var(--soft); font-size:12px; }
.foot { position:sticky; bottom:0; z-index:1; display:flex; gap:8px; padding:12px 0; margin-bottom:-20px; }
dialog form, .foot { background:var(--surface); }
.press { display:flex; align-items:center; gap:12px; min-height:52px; padding:4px 8px; border-radius:8px; }
.press span { flex:1; } .press.hot { background:color-mix(in srgb, var(--accent) 18%, transparent); }
.own { display:flex; align-items:center; gap:12px; margin:0 0 8px; padding:0 8px 8px; }
select { font:inherit; min-height:44px; max-width:60%; padding:0 10px; border:1px solid var(--soft); border-radius:8px; color:inherit; background:var(--surface); }
details summary { cursor:pointer; min-height:32px; color:var(--soft); }
.kind { border-top:1px solid var(--line); padding:4px 0; } .kind summary { padding:10px 0; font-weight:500; color:inherit; }
details ul { margin:4px 0 0; padding-left:20px; color:var(--soft); columns:2; }
#toast { position:fixed; left:50%; bottom:24px; transform:translateX(-50%); padding:12px 20px; border-radius:8px; background:#323232; color:#fff; z-index:9; }
@media (max-width:999px) { #app { grid-template-columns:minmax(0,1fr); max-width:640px; padding:12px; } #detail { position:static; }
  #app.inroom #rooms, #app:not(.inroom) #detail { display:none; } .dhead h2 { font-size:20px; } }
@media (max-width:600px) { header .txt { display:none; } details ul { columns:1; } .tabs button { flex:1; padding:0 6px; } }
@media (prefers-reduced-motion:reduce) { * { transition:none !important; } }
`;

// Zeiten bis zum Ausschalten sind in Minuten gespeichert, gewählt wird in Sekunden oder Minuten
const inSeconds = (minutes) => Math.round(minutes * 60) < 60 || Math.round(minutes * 60) % 30 !== 0;
const delayText = (minutes) => (inSeconds(minutes) ? `${num(Math.round(minutes * 60))} s` : `${num(minutes)} min`);
const DELAY_ERROR = "Bitte eine Zeit zwischen 5 Sekunden und 120 Minuten eingeben.";
const delayFields = (minutes) => {
  const seconds = inSeconds(minutes);
  return `<div class="two"><input type="number" name="delay" min="0" step="any" inputmode="decimal" value="${seconds ? Math.round(minutes * 60) : minutes}" aria-label="Zeit bis zum Ausschalten">
    <select name="delay_unit" aria-label="Einheit"><option value="s" ${seconds ? "selected" : ""}>Sekunden</option><option value="min" ${seconds ? "" : "selected"}>Minuten</option></select></div>`;
};
const readDelay = (form) => {
  const f = form.elements;
  const seconds = Math.round(Number(f.delay.value) * (f.delay_unit.value === "s" ? 1 : 60));
  return seconds >= 5 && seconds <= 7200 ? seconds / 60 : null;
};

// Helligkeit und Farbe in Zeitplan und Tastenbelegung
const lightFields = (s, tones, hs) => `
        <label><div class="lab">Helligkeit <output name="b"></output></div><span class="slider bri" style="--c:#ffd591"><input type="range" name="brightness" min="1" max="100" value="${s.brightness}"></span></label>
        <fieldset ${tones.length < 2 ? "hidden" : ""}><legend>Farbe</legend><div class="chips">${tones.map(([k, v]) => `<button type="button" class="chip" data-tone="${k}">${v}</button>`).join("")}</div>
          <label data-tone-for="white" class="slider" style="margin-top:12px;--bg:linear-gradient(to right,${[1800, 2700, 4000, 5200, 6500].map(tint).join(",")})"><span class="sr">Weißton</span>
            <input type="range" name="kelvin" min="1800" max="6500" step="50" value="${s.kelvin || 2700}"></label>
          <div data-tone-for="white" class="soft"><output name="k"></output></div>
          <label data-tone-for="color" class="slider" style="margin-top:12px;--bg:linear-gradient(to right,#f00,#ff0,#0f0,#0ff,#00f,#f0f,#f00)"><span class="sr">Farbton</span>
            <input type="range" name="hue" min="0" max="359" value="${hs[0]}"></label>
          <label data-tone-for="color" class="slider sat" style="margin-top:12px"><span class="sr">Kräftigkeit</span><input type="range" name="sat" min="0" max="100" value="${hs[1]}"></label>
        </fieldset>`;
const syncLight = (form, tone) => {
  const f = form.elements;
  f.b.value = `${f.brightness.value} %`;
  f.k.value = `${whiteName(Number(f.kelvin.value))}, ${f.kelvin.value} K`;
  form.querySelectorAll("[data-tone]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.tone === tone));
  form.querySelectorAll("[data-tone-for]").forEach((b) => (b.hidden = b.dataset.toneFor !== tone));
  form.querySelector(".sat").style.setProperty("--bg", `linear-gradient(to right,#fff,${css(hsToRgb([Number(f.hue.value), 100]))})`);
  form.querySelector(".bri").style.setProperty("--v", `${f.brightness.value}%`);
};
const readTone = (form, tone) => {
  const f = form.elements;
  if (tone === "white") return { kelvin: Number(f.kelvin.value) };
  return tone === "color" ? { color: hsToRgb([Number(f.hue.value), Number(f.sat.value)]) } : {};
};

class LichtsteuerungPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._rooms = null;
    this._tab = "light";
    this._more = new Set();
    this._tone = {};
    this._hold = {};
  }

  set hass(hass) {
    const themes = this._hass?.themes;
    this._hass = hass;
    if (themes !== hass.themes) requestAnimationFrame(() => this._surfaces());
    if (this._menu) this._menu.hass = hass;
    if (this.isConnected) this._start();
    this._render();
  }

  set narrow(value) {
    this._narrow = value;
    if (this._menu) this._menu.narrow = value;
  }

  // Home Assistant meldet hier die Adresse, dadurch funktioniert auch "Zurück" am Handy
  set route(route) {
    const id = decodeURIComponent((route?.path || "").replace(/^\//, ""));
    if (id !== this._path) {
      this._path = id;
        if (id) window.scrollTo(0, 0);
      this._render();
    }
  }

  connectedCallback() {
    if (!this._built) this._build();
    if (this._hass) this._start();
    this._surfaces();
    this._tick = setInterval(() => this._everySecond(), 1000);
    this._resized = () => this._render();
    WIDE.addEventListener("change", this._resized);
  }

  disconnectedCallback() {
    clearInterval(this._tick);
    WIDE.removeEventListener("change", this._resized);
    this._stop();
  }

  _start() {
    if (this._sub) return;
    this._sub = this._hass.connection.subscribeMessage(
      (msg) => {
        this._rooms = msg.rooms;
        this._render();
        this._renderButtons();
      },
      { type: "lichtsteuerung/subscribe" }
    );
    this._sub.catch((err) => {
      this._sub = null;
      this._toast(`Keine Verbindung: ${err.message || err.code}`);
    });
  }

  _stop() {
    this._sub?.then((unsub) => unsub()).catch(() => {});
    this._sub = null;
  }

  _build() {
    this._built = true;
    this.shadowRoot.innerHTML = `<style>${CSS}</style>
      <header><ha-menu-button></ha-menu-button>
        <button class="hb" data-act="back" aria-label="Zurück zu allen Räumen" hidden><ha-icon icon="mdi:arrow-left"></ha-icon></button><h1>Lichtsteuerung</h1>
        <button class="hb" data-act="all-off" aria-label="Alles aus"><ha-icon icon="mdi:lightbulb-off-outline"></ha-icon><span class="txt">Alles aus</span></button>
        <button class="hb" data-act="areas" aria-label="Räume einrichten" hidden><ha-icon icon="mdi:home-edit-outline"></ha-icon><span class="txt">Räume einrichten</span></button>
      </header>
      <div id="app"><div id="rooms"></div><div id="detail"><div id="dhead"></div><div id="tabs"></div><div id="panes"></div></div></div>
      <dialog></dialog><div id="toast" role="status" hidden></div>`;
    const find = (sel) => this.shadowRoot.querySelector(sel);
    this._menu = find("ha-menu-button");
    this._menu.hass = this._hass;
    this._menu.narrow = this._narrow;
    this._dialog = find("dialog");
    this._app = find("#app");
    this.shadowRoot.addEventListener("click", (ev) => this._click(ev));
    this._app.addEventListener("input", (ev) => this._slide(ev.target));
    this._app.addEventListener("change", (ev) => this._changed(ev.target));
    // Während des Ziehens darf nichts neu gezeichnet werden
    this._app.addEventListener("pointerdown", (ev) => {
      if (ev.target.type === "range") this._dragging = true;
    });
    for (const type of ["pointerup", "pointercancel"]) {
      window.addEventListener(type, () => {
        if (!this._dragging) return;
        // "change" kommt erst nach "pointerup"
        setTimeout(() => {
          this._dragging = false;
          this._render();
        }, 50);
      });
    }
  }

  // ------------------------------------------------------------ Hilfen

  get _admin() {
    return this._hass?.user?.is_admin;
  }

  _state(id) {
    return this._hass.states[id];
  }

  _name(id) {
    return this._state(id)?.attributes.friendly_name || id;
  }

  // "Flur Deckenlampe" heißt im Raum Flur nur "Deckenlampe"
  _short(id, room) {
    const name = this._name(id);
    const rest = name.toLowerCase().startsWith(`${room.title.toLowerCase()} `) ? name.slice(room.title.length).trim() : "";
    return rest ? rest[0].toUpperCase() + rest.slice(1) : name;
  }

  _nowMinutes() {
    const [h, m] = new Date()
      .toLocaleTimeString("en-GB", { timeZone: this._hass.config.time_zone, hour: "2-digit", minute: "2-digit" })
      .split(":");
    return Number(h) * 60 + Number(m);
  }

  async _send(type, data) {
    try {
      await this._hass.callWS({ type: `lichtsteuerung/${type}`, ...data });
      return true;
    } catch (err) {
      this._toast(`Hat nicht geklappt: ${err.message || err.code}`);
      this._render(true);
      return false;
    }
  }

  // Manche Designs haben durchsichtige Karten. Fenster und Kopfzeile brauchen
  // trotzdem eine deckende Farbe, auf der die Schrift lesbar ist.
  _surfaces() {
    if (!this._built || !this.isConnected) return;
    const probe = document.createElement("i");
    this.shadowRoot.append(probe);
    const context = Object.assign(document.createElement("canvas"), { width: 1, height: 1 }).getContext("2d", { willReadFrequently: true });
    const rgba = (name) => {
      probe.style.backgroundColor = `var(${name})`;
      context.clearRect(0, 0, 1, 1);
      context.fillStyle = getComputedStyle(probe).backgroundColor;
      context.fillRect(0, 0, 1, 1);
      return [...context.getImageData(0, 0, 1, 1).data];
    };
    const luminance = (color) => {
      const [red, green, blue] = color.map((v) => (v / 255 <= 0.04045 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4));
      return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
    };
    const pick = (names, textName) => {
      const text = luminance(rgba(textName));
      for (const name of names) {
        const color = rgba(name);
        const light = luminance(color);
        const contrast = (Math.max(light, text) + 0.05) / (Math.min(light, text) + 0.05);
        if (color[3] > 250 && contrast >= 3) return `rgb(${color.slice(0, 3).join(",")})`;
      }
      return text > 0.4 ? "#1f232b" : "#ffffff";
    };
    const cards = ["--ha-card-background", "--card-background-color"];
    const page = ["--primary-background-color", "--secondary-background-color"];
    this.style.setProperty("--surface", pick([...cards, ...page], "--primary-text-color"));
    const header = getComputedStyle(this).getPropertyValue("--app-header-text-color").trim() ? "--app-header-text-color" : "--primary-text-color";
    this.style.setProperty("--header-surface", pick(["--app-header-background-color", ...page], header));
    const card = cards.map(rgba).find((color, i) => getComputedStyle(this).getPropertyValue(cards[i]).trim());
    this.classList.toggle("glass", !card || card[3] < 128);
    probe.remove();
  }

  _toast(text) {
    const toast = this.shadowRoot.getElementById("toast");
    toast.textContent = text;
    toast.hidden = false;
    clearTimeout(this._toastTimer);
    this._toastTimer = setTimeout(() => (toast.hidden = true), 5000);
  }

  _everySecond() {
    if (!this._rooms || !this._hass) return;
    for (const el of this._app.querySelectorAll("[data-ends]")) el.textContent = this._countdown(el.dataset.ends);
    const minute = this._nowMinutes();
    if (minute === this._minute) return;
    // Nach Mitternacht beginnt die Woche mit einem neuen Tag
    if (minute < this._minute) {
      this._stop();
      this._start();
    }
    this._minute = minute;
    this._render();
  }

  _countdown(iso) {
    const left = Math.max(0, Math.round((new Date(iso) - Date.now()) / 1000));
    if (left >= 3600) return `${Math.floor(left / 3600)} h ${Math.floor((left % 3600) / 60)} min`;
    return `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")} min`;
  }

  // ------------------------------------------------------------ Lampen

  // Alles Wichtige zu einer Lampe. Eben Eingestelltes gilt, bis die Lampe es meldet.
  _lamp(id) {
    const state = this._state(id);
    const a = state?.attributes || {};
    const modes = a.supported_color_modes || [];
    const held = this._hold[id]?.until > Date.now() ? this._hold[id] : {};
    const on = held.on ?? state?.state === "on";
    const canColor = modes.some((m) => COLOR_MODES.includes(m));
    const hs = held.hs || (a.hs_color ? a.hs_color.map(Math.round) : null);
    const min = a.min_color_temp_kelvin || 2000;
    const max = a.max_color_temp_kelvin || 6500;
    const swapped = this._rooms.some((r) => r.swap_white?.includes(id));
    const reported = a.color_temp_kelvin || null;
    const kelvin = held.kelvin || (swapped && reported ? swapKelvin(reported, min, max) : reported);
    const colored = held.hs ? true : held.kelvin ? false : COLOR_MODES.includes(a.color_mode);
    const rgb = held.hs ? css(hsToRgb(held.hs)) : held.kelvin || (swapped && !colored && kelvin) ? tint(kelvin) : a.rgb_color ? css(a.rgb_color) : tint(kelvin);
    return {
      id,
      on,
      gone: !state || state.state === "unavailable",
      dims: modes.some((m) => !["onoff", "unknown"].includes(m)),
      bri: held.bri ?? (on && a.brightness ? Math.max(1, Math.round(a.brightness / 2.55)) : null),
      canTemp: modes.includes("color_temp"),
      min,
      max,
      swapped,
      canColor,
      colored,
      kelvin,
      hs,
      rgb,
      effects: a.effect_list || [],
      effect: a.effect,
    };
  }

  // Lampen einstellen und das Ergebnis sofort zeigen
  _apply(ids, values) {
    const groups = new Map();
    for (const lamp of ids.map((id) => this._lamp(id))) {
      const data = {};
      if (values.bri && lamp.dims) data.brightness_pct = values.bri;
      if (values.kelvin && lamp.canTemp) data.color_temp_kelvin = Math.min(lamp.max, Math.max(lamp.min, values.kelvin));
      if (values.hs && lamp.canColor) data.hs_color = values.hs;
      if (values.effect && lamp.effects.includes(values.effect)) data.effect = values.effect;
      if (lamp.gone || !Object.keys(data).length) continue;
      const wanted = data.color_temp_kelvin;
      if (wanted && lamp.swapped) data.color_temp_kelvin = swapKelvin(wanted, lamp.min, lamp.max);
      const before = this._hold[lamp.id]?.until > Date.now() ? this._hold[lamp.id] : {};
      const next = { ...before, on: true, until: Date.now() + 3000 };
      if (data.brightness_pct) next.bri = data.brightness_pct;
      if (wanted) Object.assign(next, { kelvin: wanted, hs: null });
      if (data.hs_color) Object.assign(next, { hs: data.hs_color, kelvin: null });
      this._hold[lamp.id] = next;
      const key = JSON.stringify(data);
      groups.set(key, [...(groups.get(key) || []), lamp.id]);
    }
    for (const [key, entity_id] of groups) this._service("light", "turn_on", { entity_id, ...JSON.parse(key) });
    this._render();
    clearTimeout(this._holdTimer);
    this._holdTimer = setTimeout(() => this._render(), 3100);
  }

  _service(domain, service, data) {
    return this._hass.callService(domain, service, data).catch((err) => {
      this._hold = {};
      this._toast(`Hat nicht geklappt: ${err.message || err.code}`);
      this._render();
    });
  }

  // Woran die gemeinsamen Regler drehen: an brennenden Lampen, sonst an allen
  _targets(room) {
    const lamps = room.lights.map((id) => this._lamp(id)).filter((l) => !l.gone);
    const lit = lamps.filter((l) => l.on);
    return lit.length ? lit : lamps;
  }

  // ------------------------------------------------------------ Anzeige

  _go(url) {
    history.pushState(null, "", url);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  }

  _room() {
    return this._rooms.find((r) => r.entry_id === this._path) || (WIDE.matches ? this._rooms[0] : null);
  }

  // Nur ersetzen, was sich geändert hat, und den Tastaturfokus behalten
  _patch(el, html) {
    if (el._html === html) return;
    el._html = html;
    const active = this.shadowRoot.activeElement;
    const key = el.contains(active) && active.dataset.key;
    el.innerHTML = html;
    if (key) el.querySelector(`[data-key="${window.CSS.escape(key)}"]`)?.focus({ preventScroll: true });
  }

  _list(el, items) {
    const keys = items.map(([key]) => key).join("\n");
    if (el._keys !== keys) {
      el._keys = keys;
      el._html = null;
      el.replaceChildren(...items.map(() => document.createElement("section")));
    }
    items.forEach(([, className, html], i) => {
      el.children[i].className = className;
      this._patch(el.children[i], html);
    });
  }

  _render(force) {
    if (!this._built || !this._rooms || !this._hass || this._dragging) return;
    const find = (sel) => this.shadowRoot.querySelector(sel);
    find("[data-act=areas]").hidden = !this._admin;
    const list = find("#rooms");
    const panes = find("#panes");
    if (force) list._keys = panes._keys = null;
    const room = this._rooms.length ? this._room() : null;
    const inRoom = Boolean(room) && !WIDE.matches;
    find("[data-act=back]").hidden = !inRoom;
    this._menu.hidden = inRoom;
    find("[data-act=all-off]").hidden = !this._rooms.length;
    this._app.classList.toggle("inroom", inRoom);
    this._app.classList.toggle("empty", !this._rooms.length);
    find("#detail").hidden = !room;

    if (!this._rooms.length) {
      this._list(list, [
        [
          "empty",
          "",
          `<h2>Noch kein Raum</h2><p>Übernimm deine Räume mit Lichtern, Meldern und Tastern aus Home Assistant.</p>
          ${this._admin ? `<button class="btn main" data-act="areas">Räume übernehmen</button>` : ""}`,
        ],
      ]);
      return;
    }
    this._list(
      list,
      this._rooms.map((r) => [r.entry_id, `box room${WIDE.matches && r === room ? " sel" : ""}`, this._tile(r)])
    );
    if (!room) return;
    this._patch(find("#dhead"), this._head(room));
    this._patch(
      find("#tabs"),
      `<div class="tabs" role="tablist">${Object.entries(TABS)
        .map(([k, v]) => `<button role="tab" data-key="tab-${k}" data-tab="${k}" aria-selected="${k === this._tab}">${v}</button>`)
        .join("")}</div>`
    );
    const items = { light: () => this._lightPane(room), plan: () => this._planPane(room), settings: () => this._settingsPane(room) }[this._tab]();
    this._list(
      panes,
      items.map(([key, className, html]) => [`${room.entry_id} ${this._tab} ${key}`, className, html])
    );
  }

  _status(room, lit) {
    const ends = room.timer_ends ? `<span data-ends="${room.timer_ends}">${this._countdown(room.timer_ends)}</span>` : "";
    if (!room.enabled) return `${lit ? "An" : "Aus"}, Automatik ausgeschaltet`;
    if (room.mode === "manual_off") return `Von Hand aus${ends ? `, Automatik in ${ends}` : ""}`;
    if (room.mode === "manual_on") return `Von Hand an${ends ? `, aus in ${ends}` : ""}`;
    if (room.mode === "dim") return `Geht gleich aus${ends ? `, in ${ends}` : ""}`;
    if (room.mode === "auto") return `Automatik${ends ? `, aus in ${ends}` : ", an"}`;
    return lit ? "An" : "Aus";
  }

  _power(room, lamps) {
    const lit = lamps.filter((l) => l.on);
    return `<button class="pow${lit.length ? " on" : ""}" style="--c:${lit[0]?.rgb || "none"};--ink:${ink(lit[0]?.rgb)}" data-key="pow-${esc(room.entry_id)}" data-power="${esc(room.entry_id)}"
      aria-pressed="${lit.length > 0}" aria-label="${esc(room.title)} ${lit.length ? "ausschalten" : "einschalten"}"><ha-icon icon="mdi:lightbulb${lit.length ? "" : "-outline"}"></ha-icon></button>`;
  }

  _tile(room) {
    const lamps = room.lights.map((id) => this._lamp(id));
    const lit = lamps.filter((l) => l.on);
    const dimmable = lit.filter((l) => l.dims);
    const moving = [...room.motion, ...room.hold_sensors].some((s) => this._state(s)?.state === "on");
    return `<div class="line">${this._power(room, lamps)}
      <button class="open" data-key="open-${esc(room.entry_id)}" data-open="${esc(room.entry_id)}"><span class="grow"><b>${esc(room.title)}</b><span class="soft">${
        room.lights.length ? this._status(room, lit.length) : "Kein Licht zugeordnet"
      }</span></span>
      ${moving ? `<ha-icon class="active" icon="mdi:motion-sensor" title="Bewegung"></ha-icon>` : ""}<ha-icon class="soft" icon="mdi:chevron-right"></ha-icon></button></div>
      ${dimmable.length ? this._slider("bri", `tile-${room.entry_id}`, dimmable, `Helligkeit ${room.title}`) : ""}`;
  }

  _head(room) {
    const lamps = room.lights.map((id) => this._lamp(id));
    return `<div class="dhead">${this._power(room, lamps)}<div class="grow"><h2>${esc(room.title)}</h2>
      <div class="soft">${this._status(room, lamps.some((l) => l.on))}</div></div></div>`;
  }

  // ------------------------------------------------------------ Reiter Licht

  _slider(kind, key, lamps, label) {
    const first = lamps.find((l) => l.on) || lamps[0];
    const average = (field) => {
      const values = lamps.map((l) => l[field]).filter((v) => v !== null);
      return values.length ? Math.round(values.reduce((x, y) => x + y, 0) / values.length) : null;
    };
    const [hue, sat] = lamps.find((l) => l.hs && l.colored)?.hs || [30, 80];
    let [min, max, value, bg] = [1, 100, 0, ""];
    if (kind === "bri") value = average("bri") ?? 1;
    if (kind === "kelvin") {
      [min, max] = [Math.min(...lamps.map((l) => l.min)), Math.max(...lamps.map((l) => l.max))];
      value = average("kelvin") ?? 2700;
      const stops = [0, 0.25, 0.5, 0.75, 1].map((t) => tint(min + (max - min) * t));
      bg = `linear-gradient(to right, ${stops.join(",")})`;
    }
    if (kind === "hue") {
      [min, max, value] = [0, 359, hue];
      bg = "linear-gradient(to right,#f00,#ff0,#0f0,#0ff,#00f,#f0f,#f00)";
    }
    if (kind === "sat") {
      [min, value] = [0, sat];
      bg = `linear-gradient(to right,#fff,${css(hsToRgb([hue, 100]))})`;
    }
    value = Math.min(max, Math.max(min, value));
    return `<label class="slider" style="--c:${first?.rgb || "var(--accent)"};--v:${((value - min) / (max - min)) * 100}%;${bg ? `--bg:${bg}` : ""}"><span class="sr">${esc(label)}</span>
      <input type="range" min="${min}" max="${max}" step="${kind === "kelvin" ? 50 : 1}" value="${value}" data-key="${esc(`${kind}-${key}`)}" data-kind="${kind}"
        data-ids="${esc(lamps.map((l) => l.id).join(" "))}"></label>`;
  }

  // Regler für eine oder mehrere Lampen, nur was sie wirklich können
  _controls(key, lamps) {
    const dims = lamps.filter((l) => l.dims);
    const temps = lamps.filter((l) => l.canTemp);
    const colors = lamps.filter((l) => l.canColor);
    const tone = temps.length && colors.length ? this._tone[key] || (colors.some((l) => l.on && l.colored) ? "color" : "white") : colors.length ? "color" : "white";
    const ids = (list) => esc(list.map((l) => l.id).join(" "));
    const bri = dims.map((l) => l.bri).filter(Boolean);
    const parts = [];
    if (dims.length) {
      const level = bri.length ? `${Math.round(bri.reduce((a, b) => a + b, 0) / bri.length)} %` : "Aus";
      parts.push(`<div><div class="cap"><span>Helligkeit</span><output>${level}</output></div>${this._slider("bri", key, dims, "Helligkeit")}</div>`);
    }
    if (temps.length && colors.length) {
      parts.push(`<div class="chips">${[["white", "Weiß"], ["color", "Farbe"]]
        .map(([k, v]) => `<button class="chip" data-key="tone-${k}-${esc(key)}" data-tone="${k}" data-for-key="${esc(key)}" aria-pressed="${k === tone}">${v}</button>`)
        .join("")}</div>`);
    }
    if (tone === "white" && temps.length) {
      const [min, max] = [Math.min(...temps.map((l) => l.min)), Math.max(...temps.map((l) => l.max))];
      const now = temps.find((l) => l.on && l.kelvin && !l.colored)?.kelvin;
      parts.push(`<div><div class="cap"><span>Weißton</span><output>${now ? `${now} K` : ""}</output></div>${this._slider("kelvin", key, temps, "Weißton")}</div>
        <div class="chips">${WHITES.filter(([, k]) => k >= min - 200 && k <= max + 500)
          .map(([name, k]) => `<button class="chip" data-key="w${k}-${esc(key)}" data-kelvin="${k}" data-ids="${ids(temps)}"><i style="--c:${tint(k)}"></i>${name}</button>`)
          .join("")}</div>
        ${this._admin && lamps.length === 1 && key === lamps[0].id ? `<label class="opt"><input type="checkbox" data-key="swap-${esc(key)}" data-swap="${esc(key)}" ${lamps[0].swapped ? "checked" : ""}><span>Warm und kalt tauschen<small>Falls die Lampe bei „Warm“ kalt leuchtet</small></span></label>` : ""}`);
    }
    if (tone === "color" && colors.length) {
      parts.push(`<div class="sws">${(temps.length ? COLORS : [["Weiß", 0, 0], ...COLORS]).map(
        ([name, h, s]) => `<button data-key="c${h}-${esc(key)}" data-hs="${h},${s}" data-ids="${ids(colors)}" style="--c:${css(hsToRgb([h, s]))}" aria-label="${name}" title="${name}"></button>`
      ).join("")}</div>
        <div><div class="cap"><span>Farbton</span></div>${this._slider("hue", key, colors, "Farbton")}</div>
        <div><div class="cap"><span>Kräftigkeit</span><output></output></div>${this._slider("sat", key, colors, "Kräftigkeit")}</div>`);
    }
    if (lamps.length === 1 && key === lamps[0].id && lamps[0].effects.length) {
      const effects = lamps[0].effects;
      parts.push(`<label class="line"><span class="grow">Effekt</span><select data-key="fx-${esc(key)}" data-effect="${esc(lamps[0].id)}">
        ${effects.includes(lamps[0].effect) ? "" : `<option value="">Keiner</option>`}
        ${effects.map((e) => `<option ${e === lamps[0].effect ? "selected" : ""}>${esc(e)}</option>`).join("")}</select></label>`);
    }
    return parts.length ? `<div class="ctl">${parts.join("")}</div>` : "";
  }

  _lightPane(room) {
    if (!room.lights.length) {
      return [["none", "box pad", `<p class="soft" style="margin-top:0">Diesem Raum ist noch kein Licht zugeordnet.</p>
        ${this._admin && room.area_id ? `<button class="btn main" data-act="pick">Licht hinzufügen</button>` : ""}`]];
    }
    const lamps = room.lights.map((id) => this._lamp(id));
    const segment = room.segments.find((s) => s.segment_id === room.segment_id);
    const panes = [];
    // Gemeinsame Regler lohnen erst ab zwei einstellbaren Lampen
    if (lamps.filter((l) => l.dims).length > 1) {
      const targets = this._targets(room);
      const lit = lamps.filter((l) => l.on).length;
      const controls = this._controls(`all-${room.entry_id}`, targets);
      if (controls) panes.push(["all", "box pad", `<div class="line"><b class="grow" style="font-size:16px;font-weight:500">${lit && lit < lamps.length ? `${lit} von ${lamps.length} Lampen` : "Alle Lampen"}</b></div>${controls}`]);
    }
    for (const lamp of lamps) {
      const open = lamps.length === 1 || this._more.has(lamp.id);
      const rich = lamp.canTemp || lamp.canColor || lamp.effects.length;
      const text = lamp.gone ? "Nicht erreichbar" : lamp.on ? (lamp.bri ? `${lamp.bri} %` : "An") : "Aus";
      panes.push([
        lamp.id,
        "box lamp",
        `<div class="line"><button class="pow${lamp.on ? " on" : ""}" style="--c:${lamp.rgb};--ink:${ink(lamp.rgb)}" data-key="lamp-${esc(lamp.id)}" data-light="${esc(lamp.id)}" aria-pressed="${lamp.on}"
            aria-label="${esc(this._name(lamp.id))} ${lamp.on ? "ausschalten" : "einschalten"}" ${lamp.gone ? "disabled" : ""}><ha-icon icon="mdi:${lamp.id.startsWith("switch.") ? "power-socket-de" : lamp.on ? "lightbulb" : "lightbulb-outline"}"></ha-icon></button>
          <span class="grow"><b style="display:block;font-weight:500;overflow-wrap:anywhere">${esc(this._short(lamp.id, room))}</b><span class="soft">${text}</span></span>
          ${rich && lamps.length > 1 && !lamp.gone ? `<button class="btn" data-key="more-${esc(lamp.id)}" data-more="${esc(lamp.id)}" aria-expanded="${open}" aria-label="Farbe und mehr für ${esc(this._name(lamp.id))}"><ha-icon icon="mdi:${open ? "chevron-up" : "palette-outline"}"></ha-icon></button>` : ""}</div>
        ${lamp.gone ? "" : open ? this._controls(lamp.id, [lamp]) : lamp.dims && lamp.on ? `<div class="ctl">${this._slider("bri", lamp.id, [lamp], `Helligkeit ${this._name(lamp.id)}`)}</div>` : ""}`,
      ]);
    }
    const manual = room.enabled && room.mode.startsWith("manual");
    const keep = this._admin && segment && segment.mode !== "off" && lamps.some((l) => l.on && l.dims);
    const facts = this._facts(room);
    panes.push([
      "auto",
      "box pad",
      `<div class="line"><div class="grow"><b style="font-size:16px;font-weight:500">Automatik</b><div class="soft">${segment ? `Jetzt ${esc(segment.name)}${this._next(room)}` : room.segments.length ? `Gerade nichts geplant${this._next(room)}` : "Ohne Zeitplan"}</div></div>
        <label class="sw"><input type="checkbox" data-key="enable" data-enable="${esc(room.entry_id)}" ${room.enabled ? "checked" : ""}><i></i><span class="sr">Automatik</span></label></div>
      ${facts ? `<div class="facts" style="margin-top:12px">${facts}</div>` : ""}
      ${manual || keep ? `<div class="row" style="margin-top:16px">
        ${manual ? `<button class="btn" data-key="resume" data-act="resume"><ha-icon icon="mdi:restore"></ha-icon>Zurück zur Automatik</button>` : ""}
        ${keep ? `<button class="btn" data-key="keep" data-act="keep"><ha-icon icon="mdi:calendar-check"></ha-icon>Licht so für „${esc(segment.name)}“ merken</button>` : ""}</div>` : ""}`,
    ]);
    return panes;
  }

  _next(room) {
    if (!room.next) return "";
    const time = new Date(room.next.start).toLocaleTimeString("de-DE", { timeZone: this._hass.config.time_zone, hour: "2-digit", minute: "2-digit" });
    return `, ab ${time} ${esc(room.next.name || "übrige Zeit")}`;
  }

  _facts(room) {
    const rows = [];
    const sensors = [...room.motion, ...room.hold_sensors];
    if (sensors.length) {
      const active = sensors.filter((s) => this._state(s)?.state === "on");
      const gone = sensors.filter((s) => !this._state(s) || this._state(s).state === "unavailable");
      rows.push(
        active.length
          ? `<div class="active"><ha-icon icon="mdi:motion-sensor"></ha-icon>Bewegung: ${esc(active.map((s) => this._short(s, room)).join(", "))}</div>`
          : `<div class="soft"><ha-icon icon="mdi:motion-sensor-off"></ha-icon>Keine Bewegung</div>`
      );
      if (gone.length)
        rows.push(`<div class="err"><ha-icon icon="mdi:alert-outline"></ha-icon>Nicht erreichbar: ${esc(gone.map((s) => this._short(s, room)).join(", "))}</div>`);
    }
    if (room.lux_sensor) {
      const lux = parseFloat(this._state(room.lux_sensor)?.state);
      rows.push(
        `<div class="soft"><ha-icon icon="mdi:brightness-6"></ha-icon>${
          Number.isFinite(lux) ? `${num(lux)} lx, ${lux < room.lux_threshold ? "dunkel genug" : "zu hell für die Automatik"}` : "Helligkeit unbekannt"
        }</div>`
      );
    }
    return rows.join("");
  }

  // Aktuelles Licht in den laufenden Zeitabschnitt übernehmen
  async _keep(room) {
    const segment = room.segments.find((s) => s.segment_id === room.segment_id);
    const lit = this._targets(room).filter((l) => l.on && l.dims);
    if (!segment || !lit.length) return;
    const { segment_id, name, from: _from, to: _to, ...data } = segment;
    const levels = lit.map((l) => l.bri || 100);
    data.brightness = Math.round(levels.reduce((a, b) => a + b, 0) / levels.length);
    const colored = lit.find((l) => l.colored && l.hs);
    const white = lit.find((l) => !l.colored && l.kelvin);
    delete data.color;
    if (colored) data.color = hsToRgb(colored.hs);
    if (colored || white) delete data.kelvin;
    if (!colored && white) data.kelvin = Math.min(6500, Math.max(1800, white.kelvin));
    if (await this._send("segment/save", { entry_id: room.entry_id, segment_id, name, data })) {
      this._toast(`„${name}“ gemerkt: ${data.brightness} %${data.color ? ", Farbe" : data.kelvin ? `, ${data.kelvin} K` : ""}`);
    }
  }

  // ------------------------------------------------------------ Reiter Zeitplan

  // Eine Zeile je Eintrag: von, bis, Einstellung
  _planPane(room) {
    const tag = this._admin ? "button" : "div";
    const plan = [...room.segments].sort((a, b) => (a.from || "").localeCompare(b.from || ""));
    const rows = plan
      .map((s) => {
        const now = room.enabled && s.segment_id === room.segment_id;
        return `<${tag} class="seg" data-key="seg-${esc(s.segment_id)}" data-edit="${esc(s.segment_id)}">
          <span class="sample${s.mode === "off" ? " off" : ""}" style="${blockStyle(s)}"></span>
          <span class="body"><b>${esc(spanText(s))}</b>${now ? `<em>Jetzt</em>` : ""}<br>${esc(lightText(s))}<br>
          <span class="soft">${esc(s.name)}, ${daysText(s.days)}</span></span>
          ${this._admin ? `<ha-icon class="soft" icon="mdi:chevron-right"></ha-icon>` : ""}</${tag}>`;
      })
      .join("");
    const motion = room.motion.length > 0;
    const rest = OUTSIDE[motion ? room.outside : "off"];
    const other = !plan.length || coversAll(plan)
      ? ""
      : `<div class="seg rest"><span class="sample off"></span><span class="body"><b>Übrige Zeit</b><br>${
          this._admin && motion
            ? `<select data-key="outside" data-outside aria-label="Übrige Zeit">${Object.entries(OUTSIDE)
                .map(([k, v]) => `<option value="${k}" ${k === room.outside ? "selected" : ""}>${v}</option>`)
                .join("")}</select>`
            : rest
        }</span></div>`;
    return [
      [
        "plan",
        "box pad",
        `${rows || `<p style="margin:0 0 12px">Noch nichts geplant. ${motion ? "Bewegung schaltet das Licht immer mit 100 % ein." : "Das Licht wird nur von Hand geschaltet."}</p>`}${other}
        ${overlaps(plan) ? `<p class="soft" style="margin:12px 0 0">Einige Zeiten überschneiden sich. Dann gilt, was später beginnt.</p>` : ""}
        ${this._admin ? `<div class="row" style="margin-top:16px"><button class="btn main" data-key="add" data-act="add"><ha-icon icon="mdi:plus"></ha-icon>Zeit hinzufügen</button>
          ${this._rooms.length > 1 && plan.length ? `<button class="btn" data-key="copy" data-act="copy"><ha-icon icon="mdi:content-copy"></ha-icon>Auf andere Räume übertragen</button>` : ""}</div>` : ""}`,
      ],
    ];
  }

  // ------------------------------------------------------------ Reiter Einstellungen

  _settingsPane(room) {
    const step = (label, key, value, unit) =>
      `<div class="set"><span>${label}</span><button class="btn" data-key="${key}-" data-step="${key}" data-dir="-1" aria-label="${label} verringern">−</button>
        ${key === "delay" ? `<button class="btn val" data-key="delay" data-act="delay" aria-label="${label}, ${delayText(value)}, ändern">${delayText(value)}</button>` : `<output>${num(value)} ${unit}</output>`}<button class="btn" data-key="${key}+" data-step="${key}" data-dir="1" aria-label="${label} erhöhen">+</button></div>`;
    const go = (act, icon, title, text) =>
      `<button class="go" data-key="${act}" data-act="${act}"><ha-icon icon="${icon}"></ha-icon><span class="grow">${title}<small>${text}</small></span><ha-icon class="soft" icon="mdi:chevron-right"></ha-icon></button>`;
    const steps = [
      room.delay === null ? "" : step("Licht aus nach letzter Bewegung", "delay", room.delay, "min"),
      room.lux_threshold === null ? "" : step("Nur einschalten unter", "lux_threshold", room.lux_threshold, "lx"),
    ].join("");
    const links = this._admin
      ? [
          room.area_id ? go("devices", "mdi:devices", "Geräte", "Lichter, Melder und Taster in diesem Raum") : "",
          room.switches.length ? go("buttons", "mdi:gesture-tap-button", "Tasten belegen", esc(room.switches.map((s) => s.name).join(", "))) : "",
          go("setup", "mdi:cog-outline", "Weitere Einstellungen", "Haustier-Filter, Personen, Handbetrieb"),
        ].join("")
      : "";
    const panes = [];
    if (steps) panes.push(["steps", "box pad", steps]);
    if (links) panes.push(["links", "box pad", links]);
    if (this._admin) panes.push(["remove", "", `<button class="btn danger" data-key="remove" data-act="remove"><ha-icon icon="mdi:delete-outline"></ha-icon>Raum löschen</button>`]);
    if (!panes.length) panes.push(["none", "box pad", `<p class="soft" style="margin:0">Hier kann nur ein Administrator etwas ändern.</p>`]);
    return panes;
  }

  // ------------------------------------------------------------ Bedienung

  // Danach denselben Weißton neu einstellen, damit man das Ergebnis sofort sieht
  async _swap(id, value) {
    const lamp = this._lamp(id);
    if (!(await this._send("swap_white", { entry_id: this._room().entry_id, light: id, value }))) return;
    for (const r of this._rooms) {
      if (r.lights.includes(id)) r.swap_white = [...(r.swap_white || []).filter((x) => x !== id), ...(value ? [id] : [])];
    }
    if (lamp.on && !lamp.colored && lamp.kelvin) this._apply([id], { kelvin: lamp.kelvin });
    else this._render();
  }

  // Beim Ziehen nur die Anzeige am Regler mitführen
  _slide(input) {
    if (input.type !== "range") return;
    const [min, max, value] = [input.min, input.max, input.value].map(Number);
    input.parentElement.style.setProperty("--v", `${((value - min) / (max - min)) * 100}%`);
    const output = input.closest("div")?.querySelector(".cap output");
    if (output) output.textContent = input.dataset.kind === "kelvin" ? `${value} K` : input.dataset.kind === "hue" ? "" : `${value} %`;
  }

  _changed(input) {
    if (input.dataset.enable) {
      this._send("settings", { entry_id: input.dataset.enable, enabled: input.checked });
    } else if (input.dataset.swap) {
      this._swap(input.dataset.swap, input.checked);
    } else if ("outside" in input.dataset) {
      this._send("outside", { entry_id: this._room().entry_id, value: input.value });
    } else if (input.dataset.effect) {
      if (input.value) this._apply([input.dataset.effect], { effect: input.value });
    } else if (input.type === "range") {
      this._dragging = false;
      const ids = input.dataset.ids.split(" ");
      const value = Number(input.value);
      const { kind } = input.dataset;
      if (kind === "bri" || kind === "kelvin") return this._apply(ids, { [kind]: value });
      const box = input.closest(".ctl");
      const [hue, sat] = ["hue", "sat"].map((k) => Number(box.querySelector(`[data-kind=${k}]`).value));
      this._apply(ids, { hs: [hue, sat] });
    }
  }

  _click(ev) {
    const hit = (sel) => ev.target.closest(sel);
    if (hit("dialog")) return;
    const act = hit("[data-act]")?.dataset.act;
    let el;
    if (act === "areas") return void this._areas();
    if (act === "back") return void this._go("/lichtsteuerung");
    if (act === "all-off") return void this._send("command", { command: "off" }).then((ok) => ok && this._toast("Alle Räume sind aus"));
    if (!this._rooms) return;
    if ((el = hit("[data-open]"))) return void this._go(`/lichtsteuerung/${el.dataset.open}`);
    if ((el = hit("[data-power]"))) {
      this._hold = {};
      return void this._send("command", { entry_id: el.dataset.power, command: el.getAttribute("aria-pressed") === "true" ? "off" : "on" });
    }
    const room = this._room();
    if (!room) return;
    const ids = (node) => node.dataset.ids.split(" ");
    if ((el = hit("[data-light]"))) {
      delete this._hold[el.dataset.light];
      this._service("homeassistant", el.getAttribute("aria-pressed") === "true" ? "turn_off" : "turn_on", { entity_id: el.dataset.light });
    } else if ((el = hit("[data-kelvin]"))) this._apply(ids(el), { kelvin: Number(el.dataset.kelvin) });
    else if ((el = hit("[data-hs]"))) this._apply(ids(el), { hs: el.dataset.hs.split(",").map(Number) });
    else if ((el = hit("[data-tone]"))) {
      this._tone[el.dataset.forKey] = el.dataset.tone;
      this._render();
    } else if ((el = hit("[data-more]"))) {
      if (!this._more.delete(el.dataset.more)) this._more.add(el.dataset.more);
      this._render();
    } else if ((el = hit("[data-tab]"))) {
      this._tab = el.dataset.tab;
      this._render();
    } else if ((el = hit("[data-step]"))) this._step(room, el.dataset.step, Number(el.dataset.dir));
    else if ((el = hit("button[data-edit]"))) this._edit(room, room.segments.find((s) => s.segment_id === el.dataset.edit));
    else if (act === "resume") this._send("command", { entry_id: room.entry_id, command: "resume" });
    else if (act === "keep") this._keep(room);
    else if (act === "add") this._edit(room, null);
    else if (act === "copy") this._copy(room);
    else if (act === "delay") this._delay(room);
    else if (act === "buttons") this._buttons(room);
    else if (act === "devices") this._devices(room);
    else if (act === "pick") this._pick(room);
    else if (act === "setup") this._go(SETUP_URL);
    else if (act === "remove") this._remove(room);
  }

  _step(room, key, dir) {
    const value = room[key];
    const low = dir < 0;
    let size;
    if (key === "delay") {
      // In Sekunden rechnen, unter einer Minute in feinen Schritten
      const now = Math.round(value * 60);
      const below = (limit) => now < limit || (low && now === limit);
      const by = below(60) ? 5 : below(300) ? 30 : below(900) ? 60 : 300;
      const next = Math.min(7200, Math.max(5, now + dir * by));
      if (next !== now) this._send("settings", { entry_id: room.entry_id, delay: next / 60 });
      return;
    }
    size = value < 20 || (low && value === 20) ? 1 : value < 100 || (low && value === 100) ? 5 : 25;
    const next = Math.min(5000, Math.max(1, value + dir * size));
    if (next !== value) this._send("settings", { entry_id: room.entry_id, [key]: next });
  }

  // ------------------------------------------------------------ Dialoge

  _delay(room) {
    const form = this._show(
      `<h2>Licht aus nach letzter Bewegung</h2>
      ${delayFields(room.delay)}
      <p class="soft" style="margin:0">Die Zeit beginnt, wenn der Melder keine Bewegung mehr meldet. Viele Melder warten damit selbst noch etwas.</p>
      <div class="err" role="alert"></div>
      <div class="foot"><span class="grow"></span><button type="button" class="btn" data-close>Abbrechen</button><button class="btn main">Speichern</button></div>`,
      async () => {
        const delay = readDelay(form);
        form.querySelector(".err").textContent = delay ? "" : DELAY_ERROR;
        if (delay && (await this._send("settings", { entry_id: room.entry_id, delay }))) this._dialog.close();
      }
    );
  }

  _show(html, onSubmit) {
    this._surfaces();
    this._dialog.innerHTML = `<form method="dialog" novalidate>${html}</form>`;
    const form = this._dialog.querySelector("form");
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      onSubmit(form);
    });
    form.querySelector("[data-close]")?.addEventListener("click", () => this._dialog.close());
    if (!this._dialog.open) this._dialog.showModal();
    this._dialog.scrollTop = 0;
    return form;
  }

  // Vorschlag für einen neuen Eintrag: die erste Lücke, sonst der Abend
  _free(room) {
    const spans = room.segments.filter((s) => s.from && s.to).sort((a, b) => a.from.localeCompare(b.from));
    const covered = (time) => spans.some((s) => (s.from < s.to ? time >= s.from && time < s.to : time >= s.from || time < s.to));
    const last = spans.find((s) => !covered(s.to));
    if (!last) return ["18:00", "22:00"];
    const next = spans.find((s) => s.from > last.to) || spans[0];
    return [last.to, next.from];
  }

  // Nur anbieten, was mindestens eine Lampe kann
  _tones(room, current) {
    const lamps = room.lights.map((id) => this._lamp(id));
    return [["none", "Nicht ändern"], ["white", "Weißton"], ["color", "Farbe"]].filter(
      ([k]) => k === "none" || k === current || lamps.some((l) => l.gone || (k === "white" ? l.canTemp : l.canColor))
    );
  }

  _edit(room, segment) {
    const [from, to] = this._free(room);
    const s = segment || {
      name: "", days: Object.keys(DAYS), start_type: "time", time: from, offset: 0, end_type: "time", end_time: to, end_offset: 0,
      mode: room.motion.length ? "motion" : "on", brightness: 100, kelvin: 2700,
    };
    const days = new Set(s.days);
    const preset = () => Object.keys(PRESETS).find((k) => daysText(PRESETS[k]) === daysText([...days])) || "own";
    let chosenDays = preset();
    const hs = s.color ? rgbToHs(s.color) : [30, 80];
    let tone = s.color ? "color" : s.kelvin ? "white" : "none";
    const tones = this._tones(room, tone);
    if (!segment && !tones.some(([k]) => k === "white")) tone = "none";
    const when = (label, prefix, type, time, offset) => {
      const steps = [...new Set([-120, -90, -60, -45, -30, -15, 0, 15, 30, 45, 60, 90, 120, offset])].sort((a, b) => a - b);
      const kinds = type ? START : { next: "Nächster Eintrag", ...START };
      return `<div class="when"><span class="lab">${label}</span>
        <select name="${prefix}type" aria-label="${label}">${Object.entries(kinds).map(([k, v]) => `<option value="${k}" ${k === (type || "next") ? "selected" : ""}>${v}</option>`).join("")}</select>
        <input type="time" name="${prefix}time" value="${esc(time.slice(0, 5))}" aria-label="${label} Uhrzeit">
        <select name="${prefix}offset" aria-label="${label} Versatz">${steps.map((m) => `<option value="${m}" ${m === offset ? "selected" : ""}>${m ? `${Math.abs(m)} min ${m < 0 ? "vorher" : "später"}` : "genau dann"}</option>`).join("")}</select></div>`;
    };
    const picked = s.lights?.length ? s.lights : room.lights;
    const form = this._show(
      `<h2>${segment ? "Zeit ändern" : "Neue Zeit"}</h2>
      <div class="whens">${when("Von", "s_", s.start_type, s.time, s.offset)}${when("Bis", "e_", s.end_type, s.end_time || "22:00", s.end_offset || 0)}</div>
      <fieldset><legend>An welchen Tagen</legend><div class="chips">${[["all", "Jeden Tag"], ["work", "Mo bis Fr"], ["weekend", "Sa und So"], ["own", "Eigene Auswahl"]]
        .map(([k, v]) => `<button type="button" class="chip" data-set="${k}">${v}</button>`).join("")}</div>
        <div class="chips" data-own style="margin-top:8px">${Object.entries(DAYS).map(([k, v]) => `<button type="button" class="chip" data-d="${k}">${v}</button>`).join("")}</div></fieldset>
      <label><div class="lab">Licht geht an</div><select name="mode" style="width:100%;max-width:none">
        ${Object.entries(MODES).filter(([k]) => k === s.mode || room.motion.length || !["motion", "hold"].includes(k)).map(([k, v]) => `<option value="${k}" ${k === s.mode ? "selected" : ""}>${v}</option>`).join("")}</select></label>
      <div data-light style="display:grid;gap:16px">
        ${lightFields(s, tones, hs)}
      </div>
      <details class="kind" ${s.delay || s.lights?.length ? "open" : ""}><summary>Mehr</summary><div style="display:grid;gap:16px;padding-top:8px">
        <label><div class="lab">Name</div><input type="text" name="name" maxlength="50" value="${esc(s.name)}"></label>
        <fieldset data-light ${room.lights.length < 2 ? "hidden" : ""}><legend>Nur diese Lichter</legend>
          ${room.lights.map((l) => `<label class="opt"><input type="checkbox" name="lights" value="${esc(l)}" ${picked.includes(l) ? "checked" : ""}>${esc(this._short(l, room))}</label>`).join("")}</fieldset>
        <div ${room.delay === null ? "hidden" : ""}><label class="opt"><input type="checkbox" name="use_delay" ${s.delay ? "checked" : ""}>Eigene Zeit bis zum Ausschalten</label>
          <div data-delay>${delayFields(s.delay || room.delay || 2)}</div></div></div></details>
      <p class="sum" aria-live="polite"></p>
      <div class="err" role="alert"></div>
      <div class="foot">${segment ? `<button type="button" class="btn danger" data-del>Löschen</button>` : ""}<span class="grow"></span>
        <button type="button" class="btn" data-close>Abbrechen</button><button class="btn main">Speichern</button></div>`,
      async () => {
        const f = form.elements;
        const lights = [...form.querySelectorAll("[name=lights]:checked")].map((x) => x.value);
        const error = !days.size
          ? "Bitte mindestens einen Wochentag wählen."
          : (f.s_type.value === "time" && !f.s_time.value) || (f.e_type.value === "time" && !f.e_time.value)
            ? "Bitte eine Uhrzeit eingeben."
            : f.mode.value !== "off" && !lights.length
              ? "Bitte mindestens ein Licht wählen."
              : f.use_delay.checked && !readDelay(form)
                ? DELAY_ERROR
                : "";
        form.querySelector(".err").textContent = error;
        if (error) return;
        const data = read();
        if (f.use_delay.checked) data.delay = readDelay(form);
        if (lights.length && lights.length < room.lights.length) data.lights = lights;
        const msg = { entry_id: room.entry_id, name: f.name.value.trim() || partOfDay(data), data };
        if (segment) msg.segment_id = segment.segment_id;
        if (await this._send("segment/save", msg)) this._dialog.close();
      }
    );
    const read = () => {
      const f = form.elements;
      const data = {
        days: Object.keys(DAYS).filter((d) => days.has(d)),
        start_type: f.s_type.value,
        time: f.s_time.value || "00:00",
        offset: Number(f.s_offset.value),
        mode: f.mode.value,
        brightness: Number(f.brightness.value),
      };
      if (f.e_type.value !== "next") Object.assign(data, { end_type: f.e_type.value, end_time: f.e_time.value || "00:00", end_offset: Number(f.e_offset.value) });
      Object.assign(data, readTone(form, tone));
      return data;
    };
    const update = () => {
      const f = form.elements;
      form.querySelectorAll("[data-d]").forEach((b) => b.setAttribute("aria-pressed", days.has(b.dataset.d)));
      form.querySelectorAll("[data-set]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.set === chosenDays));
      form.querySelector("[data-own]").hidden = chosenDays !== "own";
      for (const p of ["s_", "e_"]) {
        const type = f[`${p}type`].value;
        f[`${p}time`].hidden = type !== "time";
        f[`${p}offset`].hidden = !["sunrise", "sunset"].includes(type);
      }
      form.querySelectorAll("[data-light]").forEach((b) => (b.hidden = f.mode.value === "off" || (b.matches("fieldset") && room.lights.length < 2)));
      syncLight(form, tone);
      form.querySelector("[data-delay]").hidden = !f.use_delay.checked;
      const data = read();
      f.name.placeholder = partOfDay(data);
      form.querySelector(".sum").innerHTML = `<b>${esc(daysText(data.days))}, ${esc(spanText(data))}</b><br>${esc(lightText(data))}`;
    };
    form.addEventListener("input", update);
    form.addEventListener("click", (ev) => {
      const { d, set } = ev.target.dataset;
      if (ev.target.dataset.tone) tone = ev.target.dataset.tone;
      if (d && !days.delete(d)) days.add(d);
      if (set) {
        chosenDays = set;
        if (PRESETS[set]) {
          days.clear();
          PRESETS[set].forEach((x) => days.add(x));
        }
      }
      update();
    });
    const del = form.querySelector("[data-del]");
    del?.addEventListener("click", async () => {
      if (!del.dataset.sure) {
        del.dataset.sure = "1";
        del.textContent = "Wirklich löschen";
        return;
      }
      if (await this._send("segment/delete", { entry_id: room.entry_id, segment_id: segment.segment_id })) this._dialog.close();
    });
    update();
  }

  _remove(room) {
    const form = this._show(
      `<h2>${esc(room.title)} löschen?</h2>
      <p style="margin:0">Zeitplan, Tastenbelegung und Einstellungen dieses Raums gehen verloren. Lampen, Melder und Taster bleiben in Home Assistant und schalten hier nicht mehr automatisch.</p>
      ${room.area_id ? `<label class="opt"><input type="checkbox" name="area"><span>Auch den Bereich in Home Assistant löschen<small>Seine Geräte haben danach keinen Bereich mehr</small></span></label>` : ""}
      <div class="foot"><span class="grow"></span><button type="button" class="btn" data-close>Abbrechen</button><button class="btn danger">Raum löschen</button></div>`,
      async () => {
        const delete_area = Boolean(form.elements.area?.checked);
        if (!(await this._send("room/delete", { entry_id: room.entry_id, delete_area }))) return;
        this._dialog.close();
        this._tab = "light";
        this._go("/lichtsteuerung");
        this._toast(`${room.title} ist gelöscht`);
      }
    );
  }

  async _areas() {
    const result = await this._load("areas");
    if (!result) return;
    const count = (n, one, many) => (n ? [`${n} ${n === 1 ? one : many}`] : []);
    const rows = result.areas.map((a) => {
      const facts = [
        ...count(a.lights, "Licht", "Lichter"),
        ...count(a.motion, "Melder", "Melder"),
        ...count(a.switches, "Taster", "Taster"),
      ].join(", ");
      const note = a.used
        ? "Schon eingerichtet"
        : !a.lights
          ? "Kein Licht zugeordnet"
          : a.links
            ? `${facts}. Wird mit dem vorhandenen Raum verbunden`
            : facts;
      const free = !a.used && a.lights;
      return `<label class="opt"><input type="checkbox" name="a" value="${esc(a.area_id)}" ${a.used || free ? "checked" : ""} ${free ? "" : "disabled"}>
        <span>${esc(a.name)}<small>${note}</small></span></label>`;
    });
    const any = result.areas.some((a) => !a.used && a.lights);
    const loose = result.loose_lights;
    const form = this._show(
      `<h2>Räume aus Home Assistant</h2>
      <div>${rows.join("") || `<p class="soft">In Home Assistant gibt es noch keine Bereiche.</p>`}</div>
      ${loose.length ? `<details><summary>${loose.length === 1 ? "1 Licht hat" : `${loose.length} Lichter haben`} in Home Assistant noch keinen Bereich</summary><ul>${loose.map((l) => `<li>${esc(this._name(l))}</li>`).join("")}</ul></details>` : ""}
      <div class="row" style="margin:0"><button type="button" class="btn grow" data-new><ha-icon icon="mdi:plus"></ha-icon>Neuer Bereich</button>
        <button type="button" class="btn grow" data-assign><ha-icon icon="mdi:home-import-outline"></ha-icon>Geräte zuordnen</button></div>
      <div class="row" style="margin:0"><button type="button" class="btn" data-go="/config/areas/dashboard">Bereiche in Home Assistant</button>
        <button type="button" class="btn" data-go="${SETUP_URL}">Weitere Einstellungen</button></div>
      <div class="err" role="alert"></div>
      <div class="foot"><span class="grow"></span><button type="button" class="btn" data-close>${any ? "Abbrechen" : "Schließen"}</button>
        ${any ? `<button class="btn main">Übernehmen</button>` : ""}</div>`,
      async () => {
        const area_ids = [...form.querySelectorAll("[name=a]:checked:enabled")].map((x) => x.value);
        if (!area_ids.length) {
          form.querySelector(".err").textContent = "Bitte mindestens einen Raum wählen.";
          return;
        }
        if (await this._send("areas/setup", { area_ids })) this._dialog.close();
      }
    );
    form.querySelector("[data-new]").addEventListener("click", () => this._pick(null));
    form.querySelector("[data-assign]").addEventListener("click", () => this._assign());
    form.querySelectorAll("[data-go]").forEach((b) =>
      b.addEventListener("click", () => {
        this._dialog.close();
        this._go(b.dataset.go);
      })
    );
  }

  _devices(room) {
    const off = new Set(room.exclude);
    const group = (title, items) =>
      items.length
        ? `<fieldset><legend>${title}</legend>${items
            .map(([id, name]) => `<label class="opt"><input type="checkbox" name="d" value="${esc(id)}" ${off.has(id) ? "" : "checked"}>${esc(name)}</label>`)
            .join("")}</fieldset>`
        : "";
    const named = (ids) => ids.map((id) => [id, this._name(id)]);
    const { lights, motion, lux, switches } = room.found;
    const form = this._show(
      `<h2>Geräte in ${esc(room.title)}</h2>
      <p class="soft" style="margin:0">Aus Home Assistant gelesen. Was du abwählst, lässt die Lichtsteuerung in Ruhe.</p>
      ${group("Lichter", named(lights))}${group("Zusätzlich geschaltet", named(room.extra_lights.filter((l) => !lights.includes(l))))}${group("Bewegungsmelder", named(motion))}
      ${group("Helligkeit", named(lux))}${group("Taster", switches.map((s) => [s.device_id, s.name]))}
      <div class="foot"><button type="button" class="btn" data-go>Geräte ergänzen</button><span class="grow"></span>
        <button type="button" class="btn" data-close>Abbrechen</button><button class="btn main">Speichern</button></div>`,
      async () => {
        const off = [...form.querySelectorAll("[name=d]:not(:checked)")].map((x) => x.value);
        const extra = room.extra_lights.filter((l) => !off.includes(l));
        const exclude = off.filter((x) => lights.includes(x) || !room.extra_lights.includes(x));
        if (await this._send("exclude", { entry_id: room.entry_id, exclude, extra_lights: extra })) this._dialog.close();
      }
    );
    form.querySelector("[data-go]").addEventListener("click", () => this._pick(room));
  }

  async _load(type) {
    try {
      return await this._hass.callWS({ type: `lichtsteuerung/${type}` });
    } catch (err) {
      this._toast(`Hat nicht geklappt: ${err.message || err.code}`);
      return null;
    }
  }

  // Neuer Bereich (room = null) oder Geräte für einen vorhandenen Raum
  async _pick(room) {
    const result = await this._load("devices");
    if (!result) return;
    const areas = Object.fromEntries(result.areas.map((a) => [a.area_id, a.name]));
    const extra = new Set(room?.extra_lights);
    const items = result.items.filter((i) => !room || (i.area_id !== room.area_id && !extra.has(i.id)) || (i.kind === "relay" && !extra.has(i.id)));
    // Geräte ohne Bereich zuerst, sie werden am ehesten gesucht
    items.sort((a, b) => Boolean(a.area_id) - Boolean(b.area_id));
    const groups = Object.entries(KINDS)
      .map(([kind, title]) => {
        const rows = items
          .filter((i) => i.kind === kind)
          .map(
            (i) => `<label class="opt" data-name="${esc(`${i.name} ${areas[i.area_id] || ""}`.toLowerCase())}"><input type="checkbox" name="i" value="${esc(i.id)}" data-kind="${kind}">
              <span>${esc(i.name)}<small>${i.area_id ? `Jetzt in ${esc(areas[i.area_id])}` : "Ohne Bereich"}</small></span></label>`
          );
        return rows.length ? `<details class="kind" ${kind === "light" ? "open" : ""}><summary>${title} (${rows.length})<span class="n"></span></summary>${rows.join("")}</details>` : "";
      })
      .join("");
    const form = this._show(
      `<h2>${room ? `Geräte zu ${esc(room.title)} hinzufügen` : "Neuer Bereich"}</h2>
      ${room ? "" : `<label><div class="lab">Name</div><input type="text" name="name" maxlength="50" placeholder="z. B. Hobbyraum"></label>`}
      <p class="soft" style="margin:0">Die Zuordnung gilt in ganz Home Assistant. Geräte aus einem anderen Bereich ziehen um.</p>
      <input type="text" name="search" placeholder="Gerät suchen" aria-label="Gerät suchen">
      <div>${groups || `<p class="soft">Keine weiteren Geräte gefunden</p>`}</div>
      <div class="err" role="alert"></div>
      <div class="foot"><span class="grow"></span><button type="button" class="btn" data-close>Abbrechen</button>
        <button class="btn main">${room ? "Hinzufügen" : "Bereich erstellen"}</button></div>`,
      async () => {
        const chosen = [...form.querySelectorAll("[name=i]:checked")];
        const ids = chosen.map((x) => x.value);
        const name = form.elements.name?.value?.trim?.();
        const error =
          !room && !name
            ? "Bitte einen Namen eingeben."
            : !ids.length
              ? "Bitte mindestens ein Gerät wählen."
              : !room && !chosen.some((x) => ["light", "relay"].includes(x.dataset.kind))
                ? "Bitte mindestens ein Licht oder eine Steckdose wählen."
                : "";
        form.querySelector(".err").textContent = error;
        if (error) return;
        const ok = room
          ? await this._send("assign", { items: Object.fromEntries(ids.map((id) => [id, room.area_id])) })
          : await this._send("areas/create", { name, items: ids });
        if (!ok) return;
        this._dialog.close();
        this._toast(room ? "Geräte hinzugefügt" : `${name} ist angelegt`);
      }
    );
    let searched = "";
    const update = () => {
      const query = form.elements.search.value.trim().toLowerCase();
      form.querySelectorAll(".kind").forEach((box) => {
        const rows = [...box.querySelectorAll(".opt")];
        rows.forEach((row) => (row.hidden = !row.dataset.name.includes(query)));
        box.hidden = rows.every((row) => row.hidden);
        const n = box.querySelectorAll("input:checked").length;
        if (query !== searched) box.open = query ? !box.hidden : n > 0 || box === form.querySelector(".kind");
        box.querySelector(".n").textContent = n ? `, ${n} gewählt` : "";
      });
      searched = query;
    };
    form.addEventListener("input", update);
    // Enter im Suchfeld soll nicht speichern
    form.elements.search.addEventListener("keydown", (ev) => ev.key === "Enter" && ev.preventDefault());
  }

  // Alle Geräte ohne Bereich auf einmal verteilen
  async _assign() {
    const result = await this._load("devices");
    if (!result) return;
    const items = result.items.filter((i) => !i.area_id && ["light", "motion", "remote"].includes(i.kind));
    const guess = (name) => {
      const text = ` ${name.toLowerCase()} `;
      return result.areas
        .filter((a) => text.includes(` ${a.name.toLowerCase()} `))
        .sort((a, b) => b.name.length - a.name.length)[0]?.area_id;
    };
    let guessed = 0;
    const row = (i) => {
      const area = guess(i.name);
      if (area) guessed += 1;
      return `<label class="press"><span>${esc(i.name)}<small class="soft" style="display:block">${area ? "Vorschlag" : ""}</small></span>
        <select data-item="${esc(i.id)}"><option value="">Kein Bereich</option>${result.areas
          .map((a) => `<option value="${esc(a.area_id)}" ${a.area_id === area ? "selected" : ""}>${esc(a.name)}</option>`)
          .join("")}</select></label>`;
    };
    const groups = ["light", "motion", "remote"]
      .map((kind) => {
        const mine = items.filter((i) => i.kind === kind);
        return mine.length ? `<h3>${KINDS[kind]}</h3>${mine.map(row).join("")}` : "";
      })
      .join("");
    const form = this._show(
      `<h2>Geräte zuordnen</h2>
      <p class="soft" style="margin:0">${
        items.length
          ? `Diese Geräte haben noch keinen Bereich. ${guessed ? "Wo der Name passt, ist schon einer vorgeschlagen, bitte kurz prüfen. " : ""}Die Zuordnung gilt in ganz Home Assistant.`
          : "Alle Lichter, Melder und Taster haben schon einen Bereich."
      }</p>
      ${guessed ? `<div><button type="button" class="btn" data-clear>Vorschläge verwerfen</button></div>` : ""}
      <div>${groups}</div>
      <div class="foot"><button type="button" class="btn" data-back>Zurück</button><span class="grow"></span>
        <button type="button" class="btn" data-close>${items.length ? "Abbrechen" : "Schließen"}</button>${items.length ? `<button class="btn main">Zuordnen</button>` : ""}</div>`,
      async () => {
        const chosen = Object.fromEntries([...form.querySelectorAll("[data-item]")].filter((x) => x.value).map((x) => [x.dataset.item, x.value]));
        const count = Object.keys(chosen).length;
        if (!count) return this._areas();
        if (!(await this._send("assign", { items: chosen }))) return;
        this._toast(count === 1 ? "1 Gerät zugeordnet" : `${count} Geräte zugeordnet`);
        // Dort lassen sich Bereiche übernehmen, die jetzt Lichter haben
        this._areas();
      }
    );
    form.querySelector("[data-back]").addEventListener("click", () => this._areas());
    form.querySelector("[data-clear]")?.addEventListener("click", (ev) => {
      form.querySelectorAll("[data-item]").forEach((x) => (x.value = ""));
      form.querySelectorAll(".press small").forEach((x) => (x.textContent = ""));
      ev.target.remove();
    });
  }

  _buttons(room) {
    this._buttonRoom = room.entry_id;
    this._buttonHtml = "";
    this._pressed = room.last_press?.at;
    const form = this._show(
      `<h2>Tasten in ${esc(room.title)}</h2>
      <p class="soft" style="margin:0">Drücke jetzt eine Taste am Schalter. Sie erscheint hier und du kannst sie belegen. Der Tastendruck schaltet dabei auch das Licht.</p>
      <div id="buttons"></div>
      <div class="foot"><span class="grow"></span><button type="button" class="btn main" data-close>Fertig</button></div>`,
      () => this._dialog.close()
    );
    form.addEventListener("change", (ev) => {
      const { device, action } = ev.target.dataset;
      if (action && ev.target.value === "preset") return void this._preset(this._rooms.find((x) => x.entry_id === room.entry_id) || room, device, action);
      if (action) this._send("button", { entry_id: this._buttonRoom, device_id: device, action, command: ev.target.value });
    });
    form.addEventListener("click", (ev) => {
      const button = ev.target.closest("[data-preset]");
      if (button) this._preset(this._rooms.find((x) => x.entry_id === room.entry_id) || room, button.dataset.device, button.dataset.preset);
    });
    this._dialog.addEventListener("close", () => (this._buttonRoom = null), { once: true });
    this._renderButtons();
  }

  // Eigene Einstellung für eine Taste
  _preset(room, device_id, action) {
    const old = room.switches.find((x) => x.device_id === device_id)?.actions.find((x) => x.action === action)?.command;
    const s = typeof old === "object" ? old : { light: "on", brightness: 100, kelvin: 4000, pause: true, again: "auto" };
    const hs = s.color ? rgbToHs(s.color) : [30, 80];
    let tone = s.color ? "color" : s.kelvin ? "white" : "none";
    const tones = this._tones(room, s === old ? tone : "none");
    if (!tones.some(([k]) => k === tone)) tone = "none";
    const picked = s.lights?.length ? s.lights : room.lights;
    const select = (name, label, options, value) =>
      `<label><div class="lab">${label}</div><select name="${name}" style="width:100%;max-width:none">${options
        .map(([k, v]) => `<option value="${k}" ${k === value ? "selected" : ""}>${v}</option>`)
        .join("")}</select></label>`;
    const form = this._show(
      `<h2>${esc(pressName(action))}</h2>
      ${select("light", "Beim Drücken", [["on", "Licht an mit dieser Einstellung"], ["off", "Licht ausschalten"], ["keep", "Licht nicht ändern"]], s.light)}
      <div data-light style="display:grid;gap:16px">
        ${lightFields(s, tones, hs)}
        <fieldset ${room.lights.length < 2 ? "hidden" : ""}><legend>Welche Lichter</legend>
          ${room.lights.map((l) => `<label class="opt"><input type="checkbox" name="lights" value="${esc(l)}" ${picked.includes(l) ? "checked" : ""}>${esc(this._short(l, room))}</label>`).join("")}</fieldset>
      </div>
      <label class="sw"><input type="checkbox" name="pause" ${s.pause ? "checked" : ""}><i></i><span>Automatik ausschalten</span></label>
      ${select("again", "Beim nächsten Drücken", [["auto", "Zurück zur Automatik"], ["off", "Licht aus"], ["repeat", "Dasselbe noch einmal"]], s.again)}
      <p class="sum" aria-live="polite"></p>
      <div class="err" role="alert"></div>
      <div class="foot"><button type="button" class="btn" data-back>Zurück</button><span class="grow"></span><button class="btn main">Speichern</button></div>`,
      async () => {
        const lights = [...form.querySelectorAll("[name=lights]:checked")].map((x) => x.value);
        const command = read();
        const error =
          command.light === "on" && !lights.length
            ? "Bitte mindestens ein Licht wählen."
            : command.light === "keep" && !command.pause
              ? "So würde die Taste nichts tun. Bitte Licht oder Automatik ändern."
              : "";
        form.querySelector(".err").textContent = error;
        if (error) return;
        if (command.light === "on" && lights.length < room.lights.length) command.lights = lights;
        if (await this._send("button", { entry_id: room.entry_id, device_id, action, command })) this._buttons(room);
      }
    );
    const read = () => {
      const f = form.elements;
      return { light: f.light.value, brightness: Number(f.brightness.value), pause: f.pause.checked, again: f.again.value, ...readTone(form, tone) };
    };
    const update = () => {
      const command = read();
      form.querySelector("[data-light]").hidden = command.light !== "on";
      syncLight(form, tone);
      form.querySelector(".sum").innerHTML = `<b>1. Druck:</b> ${esc(presetText(command))}<br><b>2. Druck:</b> ${esc(againText(command))}`;
    };
    form.addEventListener("input", update);
    form.addEventListener("click", (ev) => {
      if (ev.target.dataset.tone) {
        tone = ev.target.dataset.tone;
        update();
      }
    });
    form.querySelector("[data-back]").addEventListener("click", () => this._buttons(room));
    update();
  }

  _renderButtons() {
    const room = this._buttonRoom && this._rooms.find((r) => r.entry_id === this._buttonRoom);
    const box = this._dialog?.querySelector("#buttons");
    if (!room || !box) return;
    const last = room.last_press;
    if (last && last.at !== this._pressed) this._hot = `${last.device_id} ${last.action}`;
    const html = room.switches
      .map((sw) => {
        const rows = sw.actions
          .map((a) => {
            const lights = room.lights.map((l) => [`light:${l}`, `Nur ${this._name(l)}`]);
            const own = typeof a.command === "object";
            const options = [["preset", own ? "Eigene Einstellung" : "Eigene Einstellung …"], ...Object.entries(COMMANDS), ...lights]
              .map(([k, v]) => `<option value="${esc(k)}" ${k === (own ? "preset" : a.command) ? "selected" : ""}>${esc(v)}</option>`)
              .join("");
            const hot = this._hot === `${sw.device_id} ${a.action}`;
            return `<label class="press${hot ? " hot" : ""}"><span>${esc(pressName(a.action))}</span>
              <select data-key="${esc(sw.device_id + a.action)}" data-device="${esc(sw.device_id)}" data-action="${esc(a.action)}">${options}</select></label>
              ${own ? `<div class="own"><span class="grow">${esc(presetText(a.command))}<br><span class="soft">Nächster Druck: ${esc(againText(a.command))}</span></span>
                <button type="button" class="btn" data-key="own-${esc(sw.device_id + a.action)}" data-device="${esc(sw.device_id)}" data-preset="${esc(a.action)}">Ändern</button></div>` : ""}`;
          })
          .join("");
        return `<h3>${esc(sw.name)}</h3>${rows || `<p class="soft">Noch keine Taste gedrückt</p>`}`;
      })
      .join("");
    if (html === this._buttonHtml) return;
    this._buttonHtml = html;
    const key = this.shadowRoot.activeElement?.dataset?.key;
    box.innerHTML = html;
    if (key) box.querySelector(`[data-key="${window.CSS.escape(key)}"]`)?.focus();
  }

  _copy(room) {
    const others = this._rooms.filter((r) => r !== room);
    const form = this._show(
      `<h2>Plan von ${esc(room.title)} übertragen</h2>
      <p class="soft" style="margin:0">Der bisherige Zeitplan der gewählten Räume wird ersetzt. Dort gelten danach alle Lichter des Raums.</p>
      <div>${others.map((r) => `<label class="opt"><input type="checkbox" name="t" value="${esc(r.entry_id)}">${esc(r.title)}</label>`).join("")}</div>
      <div class="err" role="alert"></div>
      <div class="foot"><span class="grow"></span><button type="button" class="btn" data-close>Abbrechen</button><button class="btn main">Plan ersetzen</button></div>`,
      async () => {
        const targets = [...form.querySelectorAll("[name=t]:checked")].map((x) => x.value);
        if (!targets.length) {
          form.querySelector(".err").textContent = "Bitte mindestens einen Raum wählen.";
          return;
        }
        if (await this._send("segment/copy", { entry_id: room.entry_id, targets })) {
          this._dialog.close();
          this._toast("Plan übertragen");
        }
      }
    );
  }
}

if (!customElements.get("lichtsteuerung-panel")) customElements.define("lichtsteuerung-panel", LichtsteuerungPanel);

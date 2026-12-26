// Seite "Lichtsteuerung" in der Seitenleiste. Ohne Build-Schritt, nutzt die Farben des HA-Themas.
const DAYS = { mon: "Mo", tue: "Di", wed: "Mi", thu: "Do", fri: "Fr", sat: "Sa", sun: "So" };
const WORK = ["mon", "tue", "wed", "thu", "fri"];
const WEEKEND = ["sat", "sun"];
const STATUS = {
  off: "Aus",
  auto: "An durch Automatik",
  dim: "Geht gleich aus",
  manual_on: "Von Hand an",
  manual_off: "Von Hand aus",
};
const MODES = {
  motion: ["Bewegung schaltet ein", "Normalfall"],
  hold: ["Nur per Schalter ein", "Bewegung hält das Licht an. Gut mit Haustier"],
  on: ["Dauerhaft an", "Zum Beispiel Außenlicht"],
  off: ["Automatik schaltet nicht ein", "Pause"],
};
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
const clock = (min) =>
  `${String(Math.floor(min / 60)).padStart(2, "0")}:${String(min % 60).padStart(2, "0")}`;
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
const blockStyle = (s) =>
  s.mode === "off"
    ? ""
    : `background:color-mix(in srgb, ${tint(s.kelvin)} ${25 + s.brightness * 0.75}%, var(--night))`;

const CSS = `
:host { display:block; min-height:100vh; background:var(--primary-background-color); color:var(--primary-text-color);
  font-family:var(--ha-font-family-body, Roboto, sans-serif); font-size:14px; line-height:1.4;
  --line:var(--divider-color); --soft:var(--secondary-text-color); --accent:var(--primary-color); --night:#2b3140; }
* { box-sizing:border-box; }
header { position:sticky; top:0; z-index:2; display:flex; align-items:center; gap:8px; height:var(--header-height,56px); padding:0 12px;
  background:var(--header-surface,var(--app-header-background-color,var(--primary-color))); color:var(--app-header-text-color,#fff); }
header h1 { flex:1; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; margin:0 0 0 4px; font-size:20px; font-weight:400; }
button { font:inherit; color:inherit; cursor:pointer; }
button:focus-visible, a:focus-visible, select:focus-visible, input:focus-visible, .sw input:focus-visible + i { outline:2px solid var(--accent); outline-offset:2px; }
header button, header a { display:flex; align-items:center; gap:6px; min-height:40px; padding:0 12px; border:1px solid currentColor; border-radius:20px;
  background:none; color:inherit; text-decoration:none; white-space:nowrap; }
header button:focus-visible, header a:focus-visible { outline-color:currentColor; }
main { display:grid; grid-template-columns:repeat(auto-fill,minmax(min(100%,360px),1fr)); gap:16px; align-items:start; max-width:1400px; margin:0 auto; padding:16px; }
.card { background:var(--ha-card-background,var(--card-background-color)); border:1px solid var(--ha-card-border-color,var(--line));
  border-radius:var(--ha-card-border-radius,12px); box-shadow:var(--ha-card-box-shadow,none); backdrop-filter:var(--ha-card-backdrop-filter,none); padding:16px; }
:host(.glass) { --line:color-mix(in srgb, var(--primary-text-color) 22%, transparent); }
:host(.glass) .card { border:1px solid color-mix(in srgb, var(--primary-text-color) 18%, transparent); }
.head { display:flex; align-items:flex-start; gap:12px; }
.head h2 { margin:0; font-size:18px; font-weight:500; overflow-wrap:anywhere; }
.head > div { flex:1; min-width:0; }
.bulb { display:grid; place-items:center; width:40px; height:40px; border-radius:50%; background:var(--secondary-background-color); color:var(--soft); }
.lit .bulb { background:var(--glow); color:#3a2a10; }
.soft { color:var(--soft); }
.sw { display:flex; flex-direction:column; align-items:center; gap:2px; font-size:12px; color:var(--soft); cursor:pointer; }
.sw input { position:absolute; opacity:0; }
.sw i { width:44px; height:26px; border-radius:13px; background:var(--soft); position:relative; transition:background .15s; }
.sw i::after { content:""; position:absolute; top:3px; left:3px; width:20px; height:20px; border-radius:50%; background:#fff; transition:left .15s; }
.sw input:checked + i { background:var(--accent); } .sw input:checked + i::after { left:21px; }
.row { display:flex; flex-wrap:wrap; gap:8px; margin-top:12px; align-items:center; }
.btn { display:inline-flex; align-items:center; justify-content:center; gap:6px; min-height:40px; min-width:44px; padding:0 14px; border:1px solid var(--line);
  border-radius:10px; background:none; }
.btn:hover { background:var(--secondary-background-color); }
.btn.main { background:var(--accent); border-color:var(--accent); color:var(--text-primary-color,#fff); }
.btn.danger { color:var(--error-color); }
.grow { flex:1; }
.light { display:flex; align-items:center; gap:8px; width:100%; min-height:40px; padding:4px 10px; border:0; border-radius:8px; background:none; text-align:left; }
.light:hover { background:var(--secondary-background-color); }
.light .dot { width:12px; height:12px; border-radius:50%; border:2px solid var(--soft); flex:none; }
.light.on .dot { background:#ffbe69; border-color:#ffbe69; }
.light span:nth-child(2) { flex:1; overflow-wrap:anywhere; }
.lights { margin-top:8px; }
.facts { margin-top:8px; padding-top:12px; border-top:1px solid var(--line); display:grid; gap:4px; }
.facts div { display:flex; align-items:center; gap:8px; }
.active { color:var(--accent); font-weight:500; }
ha-icon { --mdc-icon-size:20px; flex:none; }
.plan { width:100%; margin-top:12px; padding:0; border:0; background:none; text-align:left; }
.plan .top { display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:6px; }
.bar { position:relative; display:flex; height:28px; border-radius:6px; overflow:hidden; background:var(--secondary-background-color); }
.bar b { display:block; height:100%; border-right:2px solid var(--ha-card-background,var(--card-background-color)); min-width:3px; }
.bar b:last-of-type { border:0; }
.bar b.off, .sample.off { background:repeating-linear-gradient(45deg,var(--line) 0 4px,transparent 4px 9px); }
.now { position:absolute; top:0; bottom:0; width:3px; margin-left:-1px; background:var(--error-color); }
.scale { display:flex; justify-content:space-between; font-size:12px; color:var(--soft); margin-top:2px; }
.chips { display:flex; flex-wrap:wrap; gap:6px; }
.chip { min-width:40px; min-height:36px; padding:0 10px; border:1px solid var(--line); border-radius:18px; background:none; }
.chip[aria-pressed=true] { background:var(--accent); border-color:var(--accent); color:var(--text-primary-color,#fff); }
.seg { display:flex; align-items:center; gap:10px; width:100%; min-height:48px; padding:6px 8px; border:0; border-radius:8px; background:none; text-align:left; }
button.seg:hover { background:var(--secondary-background-color); }
.seg .t { width:44px; font-variant-numeric:tabular-nums; }
.seg .body { flex:1; min-width:0; }
.sample { width:16px; height:32px; border-radius:4px; flex:none; }
.step { display:flex; align-items:center; gap:4px; margin-top:8px; }
.step span:first-child { flex:1; }
.step output { min-width:72px; text-align:center; font-variant-numeric:tabular-nums; }
.empty { grid-column:1/-1; text-align:center; padding:48px 16px; }
.empty a { color:var(--accent); }
dialog { width:min(520px,calc(100vw - 24px)); max-height:calc(100dvh - 24px); padding:0; border:0; border-radius:16px; color:var(--primary-text-color);
  background:var(--surface); overflow:auto; }
dialog::backdrop { background:rgba(0,0,0,.5); }
dialog form { padding:20px; display:grid; gap:16px; }
dialog h2 { margin:0; font-size:20px; font-weight:500; }
fieldset { border:0; margin:0; padding:0; min-width:0; } legend, .lab { padding:0; margin-bottom:6px; font-weight:500; }
input[type=text], input[type=time], input[type=number] { font:inherit; width:100%; min-height:44px; padding:0 12px; border:1px solid var(--soft); border-radius:8px;
  background:transparent; color:inherit; color-scheme:light dark; }
input[type=range] { width:100%; height:32px; accent-color:var(--accent); }
.opt { display:flex; gap:10px; align-items:center; min-height:40px; cursor:pointer; }
.opt input { width:20px; height:20px; margin:0; accent-color:var(--accent); flex:none; }
details summary { cursor:pointer; min-height:32px; color:var(--soft); }
.kind { border-top:1px solid var(--line); padding:4px 0; } .kind summary { padding:10px 0; font-weight:500; color:inherit; }
details ul { margin:4px 0 0; padding-left:20px; color:var(--soft); columns:2; }
@media (max-width:600px) { details ul { columns:1; } }
.opt:has(input:disabled) { opacity:.6; cursor:default; }
.opt small { display:block; color:var(--soft); font-size:12px; }
.press { display:flex; align-items:center; gap:12px; min-height:52px; padding:4px 8px; border-radius:8px; }
.press span { flex:1; } .press.hot { background:color-mix(in srgb, var(--accent) 18%, transparent); }
select { font:inherit; min-height:44px; max-width:60%; padding:0 10px; border:1px solid var(--soft); border-radius:8px; color:inherit; background:var(--surface); }
h3 { margin:12px 0 4px; font-size:16px; font-weight:500; }
.foot { position:sticky; bottom:0; display:flex; gap:8px; padding:12px 0; margin-bottom:-20px; background:inherit; }
dialog form, .foot { background:var(--surface); }
.err { color:var(--error-color); } .err:empty { display:none; }
[hidden] { display:none !important; }
#toast { position:fixed; left:50%; bottom:24px; transform:translateX(-50%); padding:12px 20px; border-radius:8px; background:#323232; color:#fff; z-index:9; }
@media (max-width:600px) { main { padding:8px; gap:8px; } header .txt { display:none; } header button, header a { padding:0 10px; } }
@media (prefers-reduced-motion:reduce) { * { transition:none !important; } }
`;

class LichtsteuerungPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._rooms = null;
    this._open = new Set();
    this._day = {};
    this._html = {};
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

  connectedCallback() {
    if (!this._built) this._build();
    if (this._hass) this._start();
    this._surfaces();
    this._tick = setInterval(() => this._everySecond(), 1000);
  }

  disconnectedCallback() {
    clearInterval(this._tick);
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
      <header><ha-menu-button></ha-menu-button><h1>Lichtsteuerung</h1>
        <button data-act="all-off" aria-label="Alles aus"><ha-icon icon="mdi:lightbulb-off-outline"></ha-icon><span class="txt">Alles aus</span></button>
        <button data-act="areas" aria-label="Räume einrichten" hidden><ha-icon icon="mdi:cog-outline"></ha-icon><span class="txt">Räume einrichten</span></button>
      </header><main></main><dialog></dialog><div id="toast" role="status" hidden></div>`;
    this._menu = this.shadowRoot.querySelector("ha-menu-button");
    this._menu.hass = this._hass;
    this._menu.narrow = this._narrow;
    this._main = this.shadowRoot.querySelector("main");
    this._dialog = this.shadowRoot.querySelector("dialog");
    this.shadowRoot.addEventListener("click", (ev) => this._click(ev));
    this._main.addEventListener("change", (ev) => {
      const box = ev.target.closest("[data-enable]");
      if (box) this._send("settings", { entry_id: box.dataset.enable, enabled: box.checked });
    });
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
      this._html = {};
      this._render();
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
    for (const el of this._main.querySelectorAll("[data-ends]")) {
      el.textContent = this._countdown(el.dataset.ends);
    }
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

  // ------------------------------------------------------------ Anzeige

  _render() {
    if (!this._built || !this._rooms || !this._hass) return;
    this.shadowRoot.querySelector("[data-act=areas]").hidden = !this._admin;
    if (!this._rooms.length) {
      this._html = {};
      this._main.innerHTML = `<div class="empty"><h2>Noch kein Raum</h2>
        <p>Übernimm deine Räume mit Lichtern, Meldern und Tastern aus Home Assistant.</p>
        ${this._admin ? `<button class="btn main" data-act="areas">Räume übernehmen</button>` : ""}</div>`;
      return;
    }
    const ids = this._rooms.map((r) => r.entry_id);
    if ([...this._main.children].map((c) => c.dataset.room).join() !== ids.join()) {
      this._html = {};
      this._main.innerHTML = ids.map((id) => `<section data-room="${esc(id)}"></section>`).join("");
    }
    this._rooms.forEach((room, i) => {
      const html = this._card(room);
      if (this._html[room.entry_id] === html) return;
      this._html[room.entry_id] = html;
      const el = this._main.children[i];
      const focus = el.contains(this.shadowRoot.activeElement) && this.shadowRoot.activeElement.dataset.key;
      const lit = room.lights.some((l) => this._state(l)?.state === "on");
      el.className = `card${lit ? " lit" : ""}`;
      el.innerHTML = html;
      if (focus) el.querySelector(`[data-key="${window.CSS.escape(focus)}"]`)?.focus();
    });
  }

  _card(room) {
    const segment = room.segments.find((s) => s.segment_id === room.segment_id);
    const open = this._open.has(room.entry_id);
    const manual = room.mode.startsWith("manual") && room.enabled;
    const ends = room.timer_ends
      ? `, ${room.mode === "manual_off" ? "Automatik in" : "aus in"} <span data-ends="${room.timer_ends}">${this._countdown(room.timer_ends)}</span>`
      : "";
    return `
      <div class="head" style="--glow:${tint(segment?.kelvin)}">
        <div class="bulb" style="flex:none"><ha-icon icon="mdi:lightbulb"></ha-icon></div>
        <div><h2>${esc(room.title)}</h2><div class="soft">${STATUS[room.mode]}${ends}</div></div>
        <label class="sw"><input type="checkbox" data-key="enable" data-enable="${esc(room.entry_id)}" ${room.enabled ? "checked" : ""}><i></i>Automatik</label>
      </div>
      <div class="lights">${room.lights.map((l) => this._light(l)).join("") || `<p class="soft">Kein Licht in diesem Bereich</p>`}</div>
      <div class="row">
        <button class="btn grow" data-key="on" data-cmd="on">An</button>
        <button class="btn grow" data-key="off" data-cmd="off">Aus</button>
        <button class="btn" data-key="darker" data-cmd="darker" aria-label="Dunkler"><ha-icon icon="mdi:brightness-5"></ha-icon></button>
        <button class="btn" data-key="brighter" data-cmd="brighter" aria-label="Heller"><ha-icon icon="mdi:brightness-7"></ha-icon></button>
      </div>
      ${manual ? `<div class="row"><button class="btn grow" data-key="resume" data-cmd="resume"><ha-icon icon="mdi:restore"></ha-icon>Zurück zur Automatik</button></div>` : ""}
      ${this._facts(room)}
      <button class="plan" data-key="plan" data-act="toggle" aria-expanded="${open}">
        <span class="top"><span>${segment ? `Jetzt <strong>${esc(segment.name)}</strong>` : "Kein Zeitplan"}${this._next(room)}</span>
        <ha-icon icon="mdi:chevron-${open ? "up" : "down"}"></ha-icon></span>
        ${open ? "" : this._bar(room, 0)}
      </button>
      ${open ? this._plan(room) : ""}`;
  }

  _next(room) {
    if (!room.next) return "";
    const time = new Date(room.next.start).toLocaleTimeString("de-DE", {
      timeZone: this._hass.config.time_zone,
      hour: "2-digit",
      minute: "2-digit",
    });
    return `<span class="soft">, ab ${time} ${esc(room.next.name)}</span>`;
  }

  _light(id) {
    const state = this._state(id);
    const on = state?.state === "on";
    const gone = !state || state.state === "unavailable";
    const level = on && state.attributes.brightness ? `${Math.max(1, Math.round(state.attributes.brightness / 2.55))} %` : on ? "An" : "Aus";
    return `<button class="light${on ? " on" : ""}" data-key="${esc(id)}" data-light="${esc(id)}" aria-pressed="${on}" ${gone ? "disabled" : ""}>
      <span class="dot"></span><span>${esc(this._name(id))}</span><span class="soft">${gone ? "Nicht erreichbar" : level}</span></button>`;
  }

  _facts(room) {
    const rows = [];
    const sensors = [...room.motion, ...room.hold_sensors];
    if (sensors.length) {
      const active = sensors.filter((s) => this._state(s)?.state === "on");
      const gone = sensors.filter((s) => !this._state(s) || this._state(s).state === "unavailable");
      rows.push(
        active.length
          ? `<div class="active"><ha-icon icon="mdi:motion-sensor"></ha-icon>Bewegung: ${esc(active.map((s) => this._name(s)).join(", "))}</div>`
          : `<div class="soft"><ha-icon icon="mdi:motion-sensor-off"></ha-icon>Keine Bewegung</div>`
      );
      if (gone.length)
        rows.push(`<div class="err"><ha-icon icon="mdi:alert-outline"></ha-icon>Nicht erreichbar: ${esc(gone.map((s) => this._name(s)).join(", "))}</div>`);
    }
    if (room.lux_sensor) {
      const lux = parseFloat(this._state(room.lux_sensor)?.state);
      rows.push(
        `<div class="soft"><ha-icon icon="mdi:brightness-6"></ha-icon>${
          Number.isFinite(lux) ? `${num(lux)} lx, ${lux < room.lux_threshold ? "dunkel genug" : "zu hell für die Automatik"}` : "Helligkeit unbekannt"
        }</div>`
      );
    }
    return rows.length ? `<div class="facts">${rows.join("")}</div>` : `<div class="facts"></div>`;
  }

  _bar(room, day) {
    const byId = Object.fromEntries(room.segments.map((s) => [s.segment_id, s]));
    const blocks = room.week[day].blocks
      .filter((b) => byId[b.segment_id])
      .map((b) => {
        const s = byId[b.segment_id];
        return `<b class="${s.mode === "off" ? "off" : ""}" title="${clock(b.start)} ${esc(s.name)}" style="width:${((b.end - b.start) / 1440) * 100}%;${blockStyle(s)}"></b>`;
      })
      .join("");
    const now = day === 0 ? `<span class="now" style="left:${(this._nowMinutes() / 1440) * 100}%"></span>` : "";
    return `<span class="bar" aria-hidden="true">${blocks}${now}</span>
      <span class="scale" aria-hidden="true"><span>0</span><span>6</span><span>12</span><span>18</span><span>24 Uhr</span></span>`;
  }

  _plan(room) {
    const day = this._day[room.entry_id] || 0;
    const byId = Object.fromEntries(room.segments.map((s) => [s.segment_id, s]));
    const tag = this._admin ? "button" : "div";
    const rows = room.week[day].blocks
      .filter((b) => byId[b.segment_id])
      .map((b) => {
        const s = byId[b.segment_id];
        const facts = s.mode === "off" ? MODES.off[0] : `${s.brightness} %${s.kelvin ? `, ${s.kelvin} K` : ""}, ${MODES[s.mode][0]}`;
        return `<${tag} class="seg" data-key="seg-${esc(b.segment_id)}-${b.start}" data-edit="${esc(b.segment_id)}">
          <span class="t">${b.begins ? clock(b.start) : "bis"}${b.begins ? "" : `<br>${clock(b.end)}`}</span>
          <span class="sample${s.mode === "off" ? " off" : ""}" style="${blockStyle(s)}"></span>
          <span class="body"><strong>${esc(s.name)}</strong><br><span class="soft">${facts}</span></span>
          ${this._admin ? `<ha-icon class="soft" icon="mdi:pencil-outline"></ha-icon>` : ""}</${tag}>`;
      })
      .join("");
    const shown = new Set(room.week.flatMap((d) => d.blocks.map((b) => b.segment_id)));
    const lost = room.segments.filter((s) => !shown.has(s.segment_id));
    const step = (label, key, value, unit) =>
      `<div class="step"><span>${label}</span>
        <button class="btn" data-key="${key}-" data-step="${key}" data-dir="-1" aria-label="${label} verringern">−</button>
        <output>${num(value)} ${unit}</output>
        <button class="btn" data-key="${key}+" data-step="${key}" data-dir="1" aria-label="${label} erhöhen">+</button></div>`;
    return `
      <div class="chips" style="margin-bottom:10px">${room.week
        .map((d, i) => `<button class="chip" data-key="day${i}" data-day="${i}" aria-pressed="${i === day}">${i === 0 ? "Heute" : DAYS[d.day]}</button>`)
        .join("")}</div>
      ${this._bar(room, day)}
      <div style="margin-top:8px">${rows || `<p class="soft">Ohne Zeitplan schaltet Bewegung immer auf 100 %.</p>`}
      ${lost
        .map((s) => `<${tag} class="seg" data-key="seg-${esc(s.segment_id)}" data-edit="${esc(s.segment_id)}"><span class="body"><strong>${esc(s.name)}</strong><br>
          <span class="soft">Kommt nie dran, weil gleichzeitig ein anderer Abschnitt beginnt</span></span></${tag}>`)
        .join("")}</div>
      ${this._admin ? `<div class="row"><button class="btn grow" data-key="add" data-act="add"><ha-icon icon="mdi:plus"></ha-icon>Zeitabschnitt</button>
        ${this._rooms.length > 1 && room.segments.length ? `<button class="btn grow" data-key="copy" data-act="copy"><ha-icon icon="mdi:content-copy"></ha-icon>Plan übertragen</button>` : ""}</div>` : ""}
      ${this._admin ? `<div class="row">${room.switches.length ? `<button class="btn grow" data-key="buttons" data-act="buttons"><ha-icon icon="mdi:gesture-tap-button"></ha-icon>Tasten belegen</button>` : ""}
        ${room.area_id ? `<button class="btn grow" data-key="devices" data-act="devices"><ha-icon icon="mdi:devices"></ha-icon>Geräte</button>` : ""}</div>` : ""}
      ${room.delay === null ? "" : step("Nachlaufzeit", "delay", room.delay, "min")}
      ${room.lux_threshold === null ? "" : step("Ein unter", "lux_threshold", room.lux_threshold, "lx")}`;
  }

  // ------------------------------------------------------------ Bedienung

  _click(ev) {
    const hit = (sel) => ev.target.closest(sel);
    const act = hit("[data-act]")?.dataset.act;
    if (act === "areas") {
      this._areas();
      return;
    }
    if (act === "all-off") {
      this._send("command", { command: "off" }).then((ok) => ok && this._toast("Alle Räume sind aus"));
      return;
    }
    const room = this._rooms?.find((r) => r.entry_id === hit("[data-room]")?.dataset.room);
    if (!room) return;
    const entry_id = room.entry_id;
    let el;
    if ((el = hit("[data-cmd]"))) this._send("command", { entry_id, command: el.dataset.cmd });
    else if ((el = hit("[data-light]"))) {
      this._hass.callService("homeassistant", "toggle", { entity_id: el.dataset.light });
    } else if ((el = hit("[data-step]"))) this._step(room, el.dataset.step, Number(el.dataset.dir));
    else if ((el = hit("[data-day]"))) {
      this._day[entry_id] = Number(el.dataset.day);
      this._render();
    } else if ((el = hit("button[data-edit]"))) this._edit(room, room.segments.find((s) => s.segment_id === el.dataset.edit));
    else if (act === "add") this._edit(room, null);
    else if (act === "copy") this._copy(room);
    else if (act === "buttons") this._buttons(room);
    else if (act === "devices") this._devices(room);
    else if (act === "toggle") {
      if (!this._open.delete(entry_id)) this._open.add(entry_id);
      this._render();
    }
  }

  _step(room, key, dir) {
    const value = room[key];
    const low = dir < 0;
    let size;
    if (key === "delay") size = value < 5 || (low && value === 5) ? 0.5 : value < 15 || (low && value === 15) ? 1 : 5;
    else size = value < 20 || (low && value === 20) ? 1 : value < 100 || (low && value === 100) ? 5 : 25;
    const [min, max] = key === "delay" ? [0.5, 120] : [1, 5000];
    const next = Math.min(max, Math.max(min, value + dir * size));
    if (next !== value) this._send("settings", { entry_id: room.entry_id, [key]: next });
  }

  // ------------------------------------------------------------ Dialoge

  _show(html, onSubmit) {
    this._surfaces();
    this._dialog.innerHTML = `<form method="dialog" novalidate>${html}</form>`;
    const form = this._dialog.querySelector("form");
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      onSubmit(form);
    });
    form.querySelector("[data-close]").addEventListener("click", () => this._dialog.close());
    if (!this._dialog.open) this._dialog.showModal();
    this._dialog.scrollTop = 0;
    return form;
  }

  _edit(room, segment) {
    const s = segment || { name: "", days: Object.keys(DAYS), start_type: "time", time: "07:00:00", offset: 0, mode: "motion", brightness: 100, kelvin: 3000 };
    const days = new Set(s.days);
    const form = this._show(
      `<h2>${segment ? "Zeitabschnitt ändern" : "Neuer Zeitabschnitt"}</h2>
      <label><div class="lab">Name</div><input type="text" name="name" maxlength="50" value="${esc(s.name)}" placeholder="z. B. Morgen"></label>
      <fieldset><legend>Wochentage</legend><div class="chips">
        ${Object.entries(DAYS).map(([k, v]) => `<button type="button" class="chip" data-d="${k}">${v}</button>`).join("")}</div>
        <div class="chips" style="margin-top:8px"><button type="button" class="chip" data-set="all">Jeden Tag</button>
        <button type="button" class="chip" data-set="work">Mo bis Fr</button><button type="button" class="chip" data-set="weekend">Sa und So</button></div></fieldset>
      <fieldset><legend>Beginn</legend>
        ${Object.entries(START).map(([k, v]) => `<label class="opt"><input type="radio" name="start_type" value="${k}" ${k === s.start_type ? "checked" : ""}>${v}</label>`).join("")}
        <label data-for="time"><input type="time" name="time" value="${esc(s.time.slice(0, 5))}" aria-label="Uhrzeit"></label>
        <label data-for="sun"><div class="soft">Minuten danach, negativ = davor</div><input type="number" name="offset" min="-240" max="240" value="${s.offset}"></label>
      </fieldset>
      <fieldset><legend>Verhalten</legend>
        ${Object.entries(MODES).map(([k, [v, d]]) => `<label class="opt"><input type="radio" name="mode" value="${k}" ${k === s.mode ? "checked" : ""}><span>${v}<small>${d}</small></span></label>`).join("")}</fieldset>
      <div data-for="light" style="display:grid;gap:16px">
        <label><div class="lab">Helligkeit <output name="b"></output></div><input type="range" name="brightness" min="1" max="100" value="${s.brightness}"></label>
        <div><label class="opt"><input type="checkbox" name="use_kelvin" ${s.kelvin ? "checked" : ""}><span>Farbtemperatur <output name="k"></output></span></label>
          <input type="range" name="kelvin" min="1800" max="6500" step="50" value="${s.kelvin || 3000}" aria-label="Farbtemperatur"></div>
        <fieldset ${room.lights.length < 2 ? "hidden" : ""}><legend>Lichter</legend>
          ${room.lights.map((l) => `<label class="opt"><input type="checkbox" name="lights" value="${esc(l)}" ${!s.lights?.length || s.lights.includes(l) ? "checked" : ""}>${esc(this._name(l))}</label>`).join("")}</fieldset>
        <div ${room.delay === null ? "hidden" : ""}><label class="opt"><input type="checkbox" name="use_delay" ${s.delay ? "checked" : ""}>Eigene Nachlaufzeit in Minuten</label>
          <input type="number" name="delay" min="0.5" max="120" step="0.5" value="${s.delay || room.delay || 2}" aria-label="Nachlaufzeit in Minuten"></div>
      </div>
      <div class="err" role="alert"></div>
      <div class="foot">${segment ? `<button type="button" class="btn danger" data-del>Löschen</button>` : ""}<span class="grow"></span>
        <button type="button" class="btn" data-close>Abbrechen</button><button class="btn main">Speichern</button></div>`,
      async () => {
        const f = form.elements;
        const lights = [...form.querySelectorAll("[name=lights]:checked")].map((x) => x.value);
        const error = !f.name.value.trim()
          ? "Bitte einen Namen eingeben."
          : !days.size
            ? "Bitte mindestens einen Wochentag wählen."
            : f.start_type.value === "time" && !f.time.value
              ? "Bitte eine Uhrzeit eingeben."
              : !f.offset.value || !f.offset.validity.valid
                ? "Der Versatz muss zwischen -240 und 240 Minuten liegen."
                : f.mode.value !== "off" && !lights.length
                  ? "Bitte mindestens ein Licht wählen."
                  : f.use_delay.checked && (!f.delay.value || !f.delay.validity.valid)
                    ? "Die Nachlaufzeit muss zwischen 0,5 und 120 Minuten liegen, in halben Schritten."
                    : "";
        form.querySelector(".err").textContent = error;
        if (error) return;
        const data = {
          days: Object.keys(DAYS).filter((d) => days.has(d)),
          start_type: f.start_type.value,
          time: f.time.value || "00:00",
          offset: Number(f.offset.value),
          mode: f.mode.value,
          brightness: Number(f.brightness.value),
        };
        if (f.use_kelvin.checked) data.kelvin = Number(f.kelvin.value);
        if (f.use_delay.checked) data.delay = Number(f.delay.value);
        if (lights.length && lights.length < room.lights.length) data.lights = lights;
        const msg = { entry_id: room.entry_id, name: f.name.value.trim(), data };
        if (segment) msg.segment_id = segment.segment_id;
        if (await this._send("segment/save", msg)) this._dialog.close();
      }
    );
    const update = () => {
      const f = form.elements;
      form.querySelectorAll("[data-d]").forEach((b) => b.setAttribute("aria-pressed", days.has(b.dataset.d)));
      const time = f.start_type.value === "time";
      form.querySelector("[data-for=time]").hidden = !time;
      form.querySelector("[data-for=sun]").hidden = time;
      form.querySelector("[data-for=light]").hidden = f.mode.value === "off";
      f.b.value = `${f.brightness.value} %`;
      f.kelvin.hidden = !f.use_kelvin.checked;
      f.k.value = f.use_kelvin.checked ? `${f.kelvin.value} K` : "";
      f.delay.hidden = !f.use_delay.checked;
    };
    form.addEventListener("input", update);
    form.addEventListener("click", (ev) => {
      const { d, set } = ev.target.dataset;
      if (d && !days.delete(d)) days.add(d);
      if (set) {
        days.clear();
        ({ all: Object.keys(DAYS), work: WORK, weekend: WEEKEND })[set].forEach((x) => days.add(x));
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

  _go(url) {
    history.pushState(null, "", url);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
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
      if (action) this._send("button", { entry_id: this._buttonRoom, device_id: device, action, command: ev.target.value });
    });
    this._dialog.addEventListener("close", () => (this._buttonRoom = null), { once: true });
    this._renderButtons();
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
            const options = [...Object.entries(COMMANDS), ...lights]
              .map(([k, v]) => `<option value="${esc(k)}" ${k === a.command ? "selected" : ""}>${esc(v)}</option>`)
              .join("");
            const hot = this._hot === `${sw.device_id} ${a.action}`;
            return `<label class="press${hot ? " hot" : ""}"><span>${esc(pressName(a.action))}</span>
              <select data-key="${esc(sw.device_id + a.action)}" data-device="${esc(sw.device_id)}" data-action="${esc(a.action)}">${options}</select></label>`;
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

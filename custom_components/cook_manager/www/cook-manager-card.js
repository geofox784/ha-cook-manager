/* Cook Manager card. No dependencies, no build step. One layout that adapts to its own width. */
const WINDOWS = [[10, "10 min"], [30, "30 min"], [60, "1 h"], [120, "2 h"], [240, "4 h"], [480, "8 h"], [720, "12 h"]];
const COLORS = { red: "#e53935", blue: "#1e88e5", green: "#43a047", black: "var(--primary-text-color)", yellow: "#e0a800", orange: "#f4711f", purple: "#8e4ec6", teal: "#00897b" };
const STORE = "cook-manager-card-window";
const COOK_STORE = "cook-manager-card-cook-window";
/* The dropout modes, for the info window: how often a probe reports at a steady temperature, how
   long it may be silent, and how many failed reports that allows. Keep in step with engine.py. */
const MODES = { rfx_1: ["1°", "30 s", "75 s", "0"], rfx_1_5: ["1.5°", "60 s", "2 min", "0"], rfx_3: ["3°", "3 min", "4 min", "0"], custom: ["Custom", "", "Your choice", ""] };
const NS = "http://www.w3.org/2000/svg";

const el = (tag, props = {}, ...kids) => {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (k in node && k !== "list") node[k] = v;
    else node.setAttribute(k, v);
  }
  node.append(...kids.filter((k) => k != null));
  return node;
};
const svg = (tag, attrs, text) => {
  const node = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (text != null) node.textContent = text;
  return node;
};
const icon = (name) => el("ha-icon", { icon: `mdi:${name}` });
const num = (state) => {
  const v = state ? parseFloat(state.state) : NaN;
  return Number.isFinite(v) ? v : null;
};
const read = (key) => { try { return JSON.parse(localStorage.getItem(key)); } catch { return null; } };
const save = (key, value) => { try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* not remembered */ } };
const setText = (node, text) => { if (node.textContent !== text) node.textContent = text; };
const duration = (ms) => {
  const m = Math.max(0, Math.floor(ms / 60000));
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`;
};

const CSS = `
:host { display: block; container-type: inline-size; }
ha-card { padding: 16px; display: grid; gap: 16px; color: var(--primary-text-color); }
button, input { font: inherit; color: inherit; }
button { cursor: pointer; border: 0; background: none; padding: 0; touch-action: manipulation; }
button:focus-visible, input:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
.head { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; }
.status { flex: 1 1 160px; min-width: 0; }
.status b { display: block; font-size: 20px; font-weight: 600; line-height: 1.25; }
.status span { color: var(--secondary-text-color); font-size: 14px; }
.sub { display: flex; flex-wrap: wrap; align-items: center; column-gap: 4px; }
.link { min-height: 44px; padding: 0 8px; border-radius: 10px; color: var(--primary-color); font-size: 14px; font-weight: 600; }
.sub .link { margin: -10px 0 -10px -8px; }
.sub span { margin-right: 8px; }
.edit { flex: 1 1 100%; display: flex; flex-wrap: wrap; gap: 8px; align-items: center; font-size: 14px; }
.edit input, .drop select, .drop input { height: 44px; box-sizing: border-box; border: 1px solid var(--divider-color); border-radius: 10px; padding: 0 10px; background: var(--card-background-color, none); color: inherit; font: inherit; font-size: 16px; }
.hint { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; font-size: 14px; color: var(--secondary-text-color); }
.drop { position: relative; }
.drop summary { min-height: 44px; display: flex; align-items: center; gap: 8px; cursor: pointer; font-size: 14px; color: var(--secondary-text-color); }
.rows { display: grid; gap: 10px; padding-top: 4px; max-width: 600px; }
.row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 10px; font-size: 14px; }
.row .name { flex: 1 1 90px; }
.row select { flex: 1 1 280px; min-width: 0; max-width: 340px; }
.row input { width: 76px; }
.info { min-width: 44px; min-height: 44px; color: var(--secondary-text-color); }
.tip { display: none; position: absolute; z-index: 5; bottom: calc(100% + 4px); left: 0; width: min(420px, 100%); box-sizing: border-box; padding: 12px 14px; border-radius: 12px; border: 1px solid var(--divider-color); background: var(--card-background-color, #fff); box-shadow: 0 4px 16px rgba(0,0,0,.25); color: var(--primary-text-color); font-size: 14px; line-height: 1.4; }
.tip.open { display: block; }
@media (hover: hover) { .info:hover ~ .tip { display: block; } }
.tip table { width: 100%; border-collapse: collapse; margin: 0 0 8px; }
.tip th, .tip td { text-align: left; padding: 4px 6px 4px 0; vertical-align: top; }
.tip th { font-weight: 600; }
.warn { color: var(--error-color) !important; }
.main { min-height: 48px; padding: 0 20px; border-radius: 12px; font-weight: 600; background: var(--primary-color); color: var(--text-primary-color, #fff); }
.main.end { background: var(--secondary-background-color); color: var(--primary-text-color); }
.main.sure { background: var(--error-color); color: #fff; }
.probes { display: grid; gap: 12px; grid-template-columns: repeat(auto-fit, minmax(min(100%, 270px), 1fr)); align-content: start; }
.probe { border: 1px solid var(--divider-color); border-radius: 14px; padding: 12px 14px; display: grid; gap: 10px; }
.probe.hit { border-color: var(--error-color); box-shadow: inset 0 0 0 1px var(--error-color); }
.top { display: flex; align-items: center; gap: 10px; }
.dot { width: 14px; height: 14px; border-radius: 50%; flex: none; }
.name { flex: 1; min-width: 0; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.off { min-height: 44px; margin: -8px -8px -8px 0; padding: 0 10px; color: var(--secondary-text-color); font-size: 14px; border-radius: 10px; }
.read { display: flex; align-items: baseline; gap: 12px; text-align: left; width: 100%; min-height: 44px; flex-wrap: wrap; }
.temp { font-size: 38px; line-height: 1; font-weight: 600; font-variant-numeric: tabular-nums; }
.old .temp { color: var(--secondary-text-color); }
.rate { color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
.alarm { display: flex; align-items: center; gap: 6px; }
.bell { flex: 1; display: flex; align-items: center; gap: 8px; min-height: 44px; text-align: left; border-radius: 10px; color: var(--secondary-text-color); font-size: 14px; }
.bell[aria-pressed="true"] { color: var(--primary-text-color); font-weight: 600; }
.bell[aria-pressed="true"] ha-icon { color: var(--primary-color); }
.step { width: 44px; height: 44px; border-radius: 10px; background: var(--secondary-background-color); font-size: 22px; line-height: 1; flex: none; }
.target { width: 62px; height: 44px; box-sizing: border-box; text-align: center; border: 1px solid var(--divider-color); border-radius: 10px; background: none; font-size: 16px; font-variant-numeric: tabular-nums; appearance: textfield; -moz-appearance: textfield; }
.target::-webkit-inner-spin-button, .target::-webkit-outer-spin-button { -webkit-appearance: none; margin: 0; }
.idle, .foot { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; color: var(--secondary-text-color); font-size: 14px; }
.idle { grid-column: 1 / -1; }
.chip { display: flex; align-items: center; gap: 8px; min-height: 44px; padding: 0 14px; border: 1px solid var(--divider-color); border-radius: 22px; color: var(--primary-text-color); }
.windows { display: flex; gap: 6px; overflow-x: auto; scrollbar-width: none; margin: 0 -16px; padding: 2px 16px; }
.windows::-webkit-scrollbar { display: none; }
.windows button { flex: none; min-height: 44px; padding: 0 14px; border-radius: 22px; background: var(--secondary-background-color); font-size: 14px; }
.windows button[aria-pressed="true"] { background: var(--primary-color); color: var(--text-primary-color, #fff); font-weight: 600; }
.charts { display: grid; gap: 16px; align-content: start; min-width: 0; }
.chart h3 { margin: 0 0 4px; font-size: 14px; font-weight: 600; display: flex; gap: 12px; justify-content: space-between; }
.chart h3 span { font-weight: 400; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; text-align: right; }
.plot { height: 200px; touch-action: pan-y; }
.plot svg { display: block; width: 100%; height: 100%; overflow: visible; }
.plot text { fill: var(--secondary-text-color); font-size: 12px; }
.body { display: grid; gap: 16px; min-width: 0; }
.body > * { min-width: 0; }
.foot { justify-content: space-between; border-top: 1px solid var(--divider-color); padding-top: 12px; }
.foot div { display: flex; align-items: center; gap: 6px; }
.apply { min-height: 44px; padding: 0 14px; border-radius: 10px; background: var(--secondary-background-color); color: var(--primary-text-color); }
@container (max-width: 480px) {
  .foot > * { flex: 1 1 100%; }
  .foot .bell { flex: 1; }
}
@container (min-width: 700px) { .plot { height: 260px; } }
@container (min-width: 1000px) {
  .body { grid-template-columns: minmax(300px, 1fr) 2fr; }
  .plot { height: 290px; }
}
[hidden] { display: none !important; }
`;

class CookManagerCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._history = {};
    this._minutes = read(STORE) ?? 120;
    this._cookChoice = read(COOK_STORE); // the time range picked during a cook: { cook, value }
  }

  setConfig(config) { this._config = config; }
  getCardSize() { return 12; }
  getGridOptions() { return { columns: "full", min_columns: 6 }; }
  static getStubConfig() { return {}; }

  connectedCallback() {
    this._timer = setInterval(() => { this._load(); this._update(); }, 60000);
    this._resize = new ResizeObserver(() => this._draw());
    for (const c of Object.values(this._charts ?? {})) this._resize.observe(c.plot);
  }
  disconnectedCallback() { clearInterval(this._timer); this._resize?.disconnect(); }

  set hass(hass) {
    const old = this._hass;
    this._hass = hass;
    if (!old || old.entities !== hass.entities || old.devices !== hass.devices || !this._ids) this._discover();
    if (old && !Object.values(this._ids.all).some((id) => old.states[id] !== hass.states[id])) return;
    for (const p of this._ids.probes) this._append(p.temperature);
    const { cook_active: active, start_time: start } = this._ids.hub;
    // Another start time can need older readings
    if (old && [active, start].some((id) => old.states[id]?.state !== hass.states[id]?.state)) this._load();
    this._update();
  }

  /* Find our entities by what they are, so renaming them is fine. */
  _discover() {
    const mine = Object.values(this._hass.entities).filter((e) => e.platform === "cook_manager");
    const byDevice = {};
    for (const e of mine) (byDevice[e.device_id] ??= {})[e.translation_key] = e.entity_id;
    const hub = Object.values(byDevice).find((d) => d.cook_active) ?? {};
    const probes = Object.entries(byDevice).filter(([, d]) => d.rate_of_rise).map(([id, d]) => {
      const a = this._hass.states[d.rate_of_rise]?.attributes ?? {};
      const device = this._hass.devices[id];
      return { id, ...d, name: device?.name_by_user || device?.name || "Probe", temperature: a.temperature_entity, role: a.role, color: COLORS[a.color] ?? a.color };
    }).filter((p) => p.temperature)
      .sort((a, b) => (a.role === "ambient") - (b.role === "ambient") || a.name.localeCompare(b.name));
    const key = JSON.stringify([hub, probes]);
    if (this._ids && key === this._key) return;
    this._key = key;
    this._ids = { hub, probes, all: [...Object.values(hub), ...probes.flatMap((p) => Object.values(p))] };
    this._build();
    this._load();
  }

  _state(id) { return id ? this._hass.states[id] : undefined; }
  _on(id) { return this._state(id)?.state === "on"; }
  _call(id, service, data) { this._hass.callService(id.split(".")[0], service, { entity_id: id, ...data }); }
  _toggle(id) { this._call(id, this._on(id) ? "turn_off" : "turn_on"); }
  _info(id) { this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: id }, bubbles: true, composed: true })); }

  /* Building: once per set of probes. After that only text and attributes change,
     so typing in a box or pressing a button is never interrupted. */
  _build() {
    const { hub, probes } = this._ids;
    const root = this.shadowRoot;
    this._resize?.disconnect();
    if (!hub.cook_active) {
      root.replaceChildren(el("style", { textContent: CSS }), el("ha-card", {}, "Add the Cook Manager integration first, under Settings, Devices & services."));
      this._ui = null;
      return;
    }
    const ui = this._ui = { probes: {}, steppers: [], drops: [] };
    ui.title = el("b"); ui.sub = el("span");
    ui.change = el("button", { className: "link", textContent: "Change", ariaLabel: "Change the start time", onclick: () => this._editStart(ui.edit.hidden) });
    ui.start = el("input", { type: "datetime-local", ariaLabel: "Start time" });
    ui.edit = el("div", { className: "edit", hidden: true }, "Started", ui.start,
      el("button", { className: "link", textContent: "Now", onclick: () => { ui.start.value = this._local(Date.now()); } }),
      el("button", { className: "link", textContent: "Save", onclick: () => this._saveStart() }),
      el("button", { className: "link", textContent: "Cancel", onclick: () => this._editStart(false) }));
    ui.undo = el("button", { className: "link", textContent: "Undo end of cook", onclick: () => this._call(hub.undo_end, "press") });
    ui.main = el("button", { className: "main", onclick: () => this._startOrEnd() });
    ui.idle = el("div", { className: "idle" }, "Not in use:");
    const tiles = probes.map((p) => this._buildProbe(p));
    ui.windows = {};
    const windows = el("div", { className: "windows", role: "group", ariaLabel: "Time shown" },
      ...[["cook", "This cook"], ...WINDOWS].map(([value, label]) => ui.windows[value] = el("button", {
        textContent: label,
        onclick: () => {
          if (this._on(hub.cook_active)) save(COOK_STORE, this._cookChoice = { cook: this._cook(), value });
          else save(STORE, this._minutes = value);
          this._load(); this._update();
        },
      })));
    this._charts = {};
    const charts = ["meat", "ambient"].filter((r) => probes.some((p) => p.role === r)).map((role) => {
      const c = this._charts[role] = { probes: probes.filter((p) => p.role === role), note: el("span"), plot: el("div", { className: "plot" }) };
      const point = (e) => { c.hover = e.clientX - c.plot.getBoundingClientRect().left; this._draw(role); };
      c.plot.addEventListener("pointerdown", point);
      c.plot.addEventListener("pointermove", point);
      c.plot.addEventListener("pointerleave", () => { c.hover = null; this._draw(role); });
      this._resize?.observe(c.plot);
      return el("div", { className: "chart" }, el("h3", {}, role === "meat" ? "Meat" : "Ambient", c.note), c.plot);
    });

    ui.critical = el("button", { className: "bell", onclick: () => this._toggle(hub.critical_alerts) }, icon("volume-high"), ui.criticalText = el("span"));
    const foot = el("div", { className: "foot" }, ui.critical, el("div", {}, "All meat to", ...this._stepper(hub.master_target, "Target for all meat probes"),
      el("button", { className: "apply", textContent: "Apply", onclick: () => this._call(hub.apply_to_all, "press") })));

    root.replaceChildren(el("style", { textContent: CSS }), el("ha-card", {},
      el("div", { className: "head" }, el("div", { className: "status" }, ui.title, el("div", { className: "sub" }, ui.sub, ui.change)), ui.undo, ui.main, ui.edit),
      el("div", { className: "body" },
        el("div", { className: "probes" }, ...tiles, ui.idle),
        el("div", { className: "charts" }, windows, ...charts)),
      this._buildDrops(probes), foot));
    this._update();
  }

  _buildProbe(p) {
    const dot = () => el("span", { className: "dot", style: `background:${p.color}` });
    const t = this._ui.probes[p.id] = {};
    const alarm = (sw, target, triggered, label) => {
      const text = el("span");
      const bell = el("button", { className: "bell", onclick: () => this._toggle(sw) }, el("ha-icon"), text);
      (t.alarms ??= []).push({ sw, triggered, label, bell, text });
      return el("div", { className: "alarm" }, bell, ...this._stepper(target, `${p.name} ${label.toLowerCase()} target`));
    };
    t.temp = el("span", { className: "temp" }); t.rate = el("span", { className: "rate" });
    t.looks = el("span");
    t.hint = el("div", { className: "hint", hidden: true }, t.looks, el("button", {
      className: "link", textContent: "Switch",
      onclick: () => this._call(p.dropout_alert, "select_option", { option: this._suggested(p) }),
    }));
    t.tile = el("div", { className: "probe" },
      el("div", { className: "top" }, dot(), el("span", { className: "name", textContent: p.name }),
        el("button", { className: "off", textContent: "Remove", title: "Leave this probe out of the cook", onclick: () => this._call(p.in_use, "turn_off") })),
      el("button", { className: "read", onclick: () => this._info(p.temperature) }, t.temp, t.rate), t.hint,
      alarm(p.high_alarm, p.high_target, p.high_alarm_triggered, "High alarm"),
      p.low_alarm && alarm(p.low_alarm, p.low_target, p.low_alarm_triggered, "Low alarm"));
    t.chip = el("button", { className: "chip", title: `Use ${p.name}`, onclick: () => this._call(p.in_use, "turn_on") }, dot(), p.name);
    this._ui.idle.append(t.chip);
    return t.tile;
  }

  /* How long each probe may be silent. */
  _buildDrops(probes) {
    const rows = probes.filter((p) => p.dropout_alert).map((p) => {
      const d = { p };
      d.select = el("select", { ariaLabel: `${p.name} dropout alert`, onchange: () => this._call(p.dropout_alert, "select_option", { option: d.select.value }) });
      d.input = el("input", { type: "number", inputMode: "decimal", min: 0.5, max: 120, step: 0.25, ariaLabel: `${p.name} dropout time in minutes` });
      d.input.addEventListener("change", () => {
        const v = parseFloat(d.input.value);
        if (v >= 0.5 && v <= 120) this._call(p.dropout_time, "set_value", { value: v });
        else this._update();
      });
      d.custom = el("label", {}, d.input, " min");
      this._ui.drops.push(d);
      return el("div", { className: "row" }, el("span", { className: "name", textContent: p.name }), d.select, d.custom);
    });
    const tip = el("div", { className: "tip", role: "note" },
      el("table", {}, el("tr", {}, ...["Mode", "Reports when steady", "Alerts after", "Failed reports allowed"].map((h) => el("th", {}, h))),
        ...Object.values(MODES).map((m) => el("tr", {}, ...m.map((v) => el("td", {}, v))))),
      "Choose the mode that the probe is set to in the ThermoWorks app. A probe also reports sooner when its temperature changes. To allow failed reports, use Custom with a longer time. Only probes with an armed alarm alert.");
    const info = el("button", { className: "info", ariaLabel: "About dropout alerts", onclick: () => tip.classList.toggle("open") }, icon("information-outline"));
    info.addEventListener("blur", () => tip.classList.remove("open"));
    return el("details", { className: "drop", hidden: !rows.length }, el("summary", {}, icon("signal-off"), "Dropout alerts"),
      el("div", { className: "rows drop" }, el("div", { className: "row" }, "Alert when a probe stops reporting", info, tip), ...rows));
  }
  _suggested(p) { return this._state(p.dropout_alert)?.attributes.suggested; }

  /* The start time, shown and typed in this device's own time zone. */
  _local(at) { return new Date(at - new Date(at).getTimezoneOffset() * 60000).toISOString().slice(0, 16); }
  _start() { return Date.parse(this._state(this._ids.hub.start_time)?.state); }
  _editStart(open) {
    const ui = this._ui;
    if (open) ui.start.value = this._local(this._start());
    ui.edit.hidden = !open;
  }
  _saveStart() {
    const at = Date.parse(this._ui.start.value);
    if (!Number.isFinite(at)) return;
    this._call(this._ids.hub.start_time, "set_value", { datetime: new Date(at).toISOString() });
    this._editStart(false);
  }
  _cook() { return this._state(this._ids.hub.cook_active)?.attributes.cook; }
  /* A cook shows all of itself until another range is picked. Between cooks, the last pick stays. */
  _range() {
    if (!this._on(this._ids.hub.cook_active)) return this._minutes;
    return this._cookChoice?.cook === this._cook() ? this._cookChoice.value : "cook";
  }
  _clock(at) {
    const locale = this._hass.locale;
    const hour12 = locale?.time_format === "12" ? true : locale?.time_format === "24" ? false : undefined;
    return new Date(at).toLocaleTimeString(locale?.language, { hour: "numeric", minute: "2-digit", hour12 });
  }

  /* Minus, box, plus. Quick taps are added up and sent once. */
  _stepper(id, label) {
    const s = { id, input: el("input", { className: "target", type: "number", inputMode: "numeric", ariaLabel: label }) };
    const send = (wait) => {
      clearTimeout(s.timer);
      s.timer = setTimeout(() => {
        s.timer = null;
        const v = parseFloat(s.input.value);
        const a = this._state(id)?.attributes ?? {};
        if (Number.isFinite(v) && v >= a.min && v <= a.max) this._call(id, "set_value", { value: v });
        else this._update();
      }, wait);
    };
    const step = (by) => { s.input.value = Math.round((parseFloat(s.input.value) || 0) + by); send(600); };
    s.input.addEventListener("change", () => send(0));
    s.input.addEventListener("focus", () => s.input.select());
    s.input.addEventListener("keydown", (e) => { if (e.key === "Enter") s.input.blur(); });
    this._ui.steppers.push(s);
    return [el("button", { className: "step", textContent: "−", ariaLabel: `Lower ${label}`, onclick: () => step(-1) }), s.input,
      el("button", { className: "step", textContent: "+", ariaLabel: `Raise ${label}`, onclick: () => step(1) })];
  }

  _startOrEnd() {
    const { hub } = this._ids;
    if (!this._on(hub.cook_active)) return this._call(hub.start_cook, "press");
    if (this._sure) { clearTimeout(this._sure); this._sure = null; this._call(hub.end_cook, "press"); }
    else this._sure = setTimeout(() => { this._sure = null; this._update(); }, 4000);
    this._update();
  }

  _update() {
    const ui = this._ui;
    if (!ui || !this._hass) return;
    const { hub, probes } = this._ids;
    const active = this._on(hub.cook_active);
    const start = this._start();
    setText(ui.title, active ? "Cooking" : "No cook running");
    const lost = active && hub.gateway_connected && this._state(hub.gateway_connected)?.state === "off";
    setText(ui.sub, lost ? "No contact with the gateway" : active && start ? `Started ${this._clock(start)} · ${duration(Date.now() - start)}` : "Set a target or press Start cook");
    ui.sub.classList.toggle("warn", !!lost);
    ui.change.hidden = !active || !start;
    if (!active) ui.edit.hidden = true;
    ui.undo.hidden = active || (this._state(hub.undo_end)?.state ?? "unavailable") === "unavailable";
    if (!active && this._sure) { clearTimeout(this._sure); this._sure = null; }
    setText(ui.main, !active ? "Start cook" : this._sure ? "Tap again to end" : "End cook");
    ui.main.classList.toggle("end", active); ui.main.classList.toggle("sure", !!this._sure);
    for (const [w, b] of Object.entries(ui.windows)) b.ariaPressed = String(w === String(this._range()));
    ui.critical.ariaPressed = String(this._on(hub.critical_alerts));
    setText(ui.criticalText, this._on(hub.critical_alerts) ? "Alarms sound even when silenced" : "Alarms respect silent mode");

    let idle = 0;
    for (const p of probes) {
      const t = ui.probes[p.id];
      const used = this._on(p.in_use);
      t.tile.hidden = !used; t.chip.hidden = used;
      if (!used) { idle++; continue; }
      const temp = num(this._state(p.temperature)), last = this._last(p.temperature);
      const fresh = this._on(p.connected);
      const shown = temp ?? last?.[1];
      setText(t.temp, shown == null ? "–" : `${shown.toFixed(1)}°`);
      t.tile.classList.toggle("old", !fresh);
      const rate = num(this._state(p.rate_of_rise));
      const unit = this._state(p.rate_of_rise)?.attributes.unit_of_measurement ?? "";
      const hot = this._on(p.too_hot);
      t.rate.classList.toggle("warn", hot);
      setText(t.rate, hot ? "Too hot for the probe" : !fresh ? (shown == null ? "No reading yet" : "Not reporting")
        : rate == null ? "Working out the rate" : `${rate > 1 ? "▲" : rate < -1 ? "▼" : "▬"} ${Math.abs(rate).toFixed(0)} ${unit}`);
      const looks = this._suggested(p);
      t.hint.hidden = !looks;
      if (looks) setText(t.looks, `Reports like ${MODES[looks][0]} mode`);
      t.tile.classList.toggle("hit", hot || t.alarms.some((a) => this._on(a.triggered)));
      for (const a of t.alarms) {
        const on = this._on(a.sw), ringing = this._on(a.triggered);
        a.bell.ariaPressed = String(on);
        a.bell.firstChild.setAttribute("icon", ringing ? "mdi:bell-ring" : on ? "mdi:bell" : "mdi:bell-off-outline");
        setText(a.text, `${a.label} ${ringing ? "triggered" : on ? "armed" : "disarmed"}`);
      }
    }
    ui.idle.hidden = !idle;
    for (const s of ui.steppers) {
      const v = num(this._state(s.id));
      if (!s.timer && this.shadowRoot.activeElement !== s.input && v != null) s.input.value = Math.round(v);
    }
    for (const d of ui.drops) {
      const state = this._state(d.p.dropout_alert);
      const options = state?.attributes.options ?? [];
      if (d.select.length !== options.length) {
        d.select.replaceChildren(...options.map((o) => el("option", { value: o }, this._hass.formatEntityState?.(state, o) ?? o)));
      }
      if (this.shadowRoot.activeElement !== d.select) d.select.value = state?.state;
      d.custom.hidden = state?.state !== "custom";
      const v = num(this._state(d.p.dropout_time));
      if (this.shadowRoot.activeElement !== d.input && v != null) d.input.value = v;
    }
    this._draw();
  }

  /* History */
  _from() {
    const now = Date.now();
    const range = this._range();
    if (range !== "cook") return now - range * 60000;
    const start = this._start();
    return start ? Math.min(start, now - 600000) : now - 7200000;
  }
  _last(id) { return this._history[id]?.at(-1); }
  _append(id) {
    const v = num(this._state(id)), list = this._history[id];
    if (v == null || !list) return;
    const at = Date.now();
    if (!list.length || at > list.at(-1)[0]) list.push([at, v]);
  }
  async _load() {
    const ids = this._ids?.probes.map((p) => p.temperature) ?? [];
    if (!ids.length || !this._hass) return;
    const turn = this._turn = (this._turn ?? 0) + 1;
    try {
      const result = await this._hass.callWS({
        type: "history/history_during_period", start_time: new Date(this._from()).toISOString(),
        entity_ids: ids, minimal_response: true, no_attributes: true, significant_changes_only: false,
      });
      if (turn !== this._turn) return; // a newer request is on its way
      for (const id of ids) {
        this._history[id] = (result[id] ?? []).map((s) => [(s.lu ?? s.lc) * 1000, parseFloat(s.s)]).filter(([, v]) => Number.isFinite(v));
        if (num(this._state(id)) != null && this._history[id].length) this._append(id);
      }
      this._update();
    } catch (err) { console.warn("Cook Manager card: no history", err); }
  }

  /* Charts */
  _draw(only) {
    if (!this._ui || !this._hass) return;
    for (const [role, c] of Object.entries(this._charts)) if (!only || only === role) this._drawOne(c);
  }
  _drawOne(c) {
    const W = c.plot.clientWidth, H = c.plot.clientHeight;
    if (!W || !H) return;
    const from = this._from(), to = Date.now();
    const L = 36, R = 8, T = 8, B = 22;
    const lines = c.probes.filter((p) => this._on(p.in_use)).map((p) => ({
      p,
      points: (this._history[p.temperature] ?? []).filter(([t]) => t >= from),
      targets: [[p.high_alarm, p.high_target], [p.low_alarm, p.low_target]].filter(([sw]) => sw && this._on(sw)).map(([, n]) => num(this._state(n))).filter((v) => v != null),
    }));
    const values = lines.flatMap((l) => l.points.map(([, v]) => v)), targets = lines.flatMap((l) => l.targets);
    const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Temperature chart" });
    c.plot.replaceChildren(root);
    if (!values.length) {
      setText(c.note, "");
      root.append(svg("text", { x: W / 2, y: H / 2, "text-anchor": "middle" }, "No readings in this time"));
      return;
    }
    let lo = Math.min(...values, ...targets) - 5, hi = Math.max(...values.map((v) => v + 5), ...targets.map((v) => v + 15));
    if (hi - lo < 20) { const mid = (hi + lo) / 2; lo = mid - 10; hi = mid + 10; }
    const x = (t) => L + (t - from) / (to - from) * (W - L - R), y = (v) => T + (hi - v) / (hi - lo) * (H - T - B);

    const step = [5, 10, 20, 25, 50, 100, 200].find((s) => (hi - lo) / s <= H / 45) ?? 200;
    for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) {
      root.append(svg("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: "var(--divider-color)" }),
        svg("text", { x: L - 6, y: y(v) + 4, "text-anchor": "end" }, v));
    }
    const mins = [1, 2, 5, 10, 15, 30, 60, 120, 180, 240, 360].find((m) => (to - from) / 60000 / m <= W / 85) ?? 720;
    const clock = (t) => this._clock(t);
    const first = new Date(from); first.setHours(0, 0, 0, 0);
    for (let t = first.getTime(); t <= to; t += mins * 60000) {
      if (t < from || x(t) < L + 24 || x(t) > W - R - 24) continue;
      root.append(svg("text", { x: x(t), y: H - 4, "text-anchor": "middle" }, clock(t)));
    }
    for (const { p, targets: own } of lines) for (const v of own) {
      root.append(svg("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), style: `stroke:${p.color}`, "stroke-width": 1.5, "stroke-dasharray": "6 5" }));
    }
    for (const { p, points } of lines) {
      let d = "", px = -9, pt = 0;
      points.forEach(([t, v], i) => {
        if (i && i < points.length - 1 && x(t) - px < 1) return;
        const gap = !d || t - pt > 900000 && t - points[i - 1][0] > 900000; // don't draw across an outage
        d += `${gap ? "M" : "L"}${x(t).toFixed(1)} ${y(v).toFixed(1)}`;
        px = x(t); pt = t;
      });
      if (d) root.append(svg("path", { d, fill: "none", style: `stroke:${p.color}`, "stroke-width": 2.5, "stroke-linejoin": "round", "stroke-linecap": "round" }));
    }
    let note = "";
    if (c.hover != null && c.hover >= L && c.hover <= W - R) {
      const at = from + (c.hover - L) / (W - L - R) * (to - from);
      root.append(svg("line", { x1: c.hover, x2: c.hover, y1: T, y2: H - B, stroke: "var(--secondary-text-color)" }));
      const parts = [];
      for (const { p, points } of lines) {
        const near = points.reduce((best, q) => (!best || Math.abs(q[0] - at) < Math.abs(best[0] - at) ? q : best), null);
        if (!near) continue;
        parts.push(`${p.name} ${near[1].toFixed(0)}°`);
        root.append(svg("circle", { cx: x(near[0]), cy: y(near[1]), r: 4.5, style: `fill:${p.color}` }));
      }
      note = [clock(at), ...parts].join("  ·  ");
    }
    setText(c.note, note);
  }
}

/* Home Assistant replaces the element registry while it starts, and anything registered
   before that is lost. So wait until its own root element is there. */
const register = () => {
  if (!customElements.get("home-assistant")) return void setTimeout(register, 50);
  if (!customElements.get("cook-manager-card")) customElements.define("cook-manager-card", CookManagerCard);
};
register();
window.customCards ??= [];
if (!window.customCards.some((c) => c.type === "cook-manager-card")) {
  window.customCards.push({ type: "cook-manager-card", name: "Cook Manager", description: "Probes, alarms and charts for a cook." });
}

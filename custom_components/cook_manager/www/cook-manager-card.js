/* Cook Manager card. No dependencies, no build step. One layout that adapts to its own width. */
const WINDOWS = [[10, "10 min"], [30, "30 min"], [60, "1 h"], [120, "2 h"], [240, "4 h"], [480, "8 h"], [720, "12 h"]];
const COLORS = { red: "#e53935", blue: "#1e88e5", green: "#43a047", black: "var(--cook-manager-black)", yellow: "#e0a800", orange: "#f4711f", purple: "#8e4ec6", teal: "#00897b" };
const STORE = "cook-manager-card-times";
/* The dropout modes, for the info window: how often a probe reports at a steady temperature, how
   long it may be silent, and how many failed reports that allows. Keep in step with engine.py. */
const MODES = { rfx_1: ["1°", "30 s", "75 s", "0"], rfx_1_5: ["1.5°", "60 s", "2 min", "0"], rfx_3: ["3°", "3 min", "4 min", "0"], custom: ["Custom", "", "Your choice", ""] };
/* The settings behind the gear and the probes' cog: names and explanations. What they may be, their values and their
   defaults come from settings.py, which has every one of these keys. */
const TEXT = {
  alert_meat: ["Food reaches its target", "Also covers its reminders. Off means that only this card and Home Assistant show it."],
  alert_ambient: ["Ambient temp too high or too low", "The high and low alarms of ambient probes, and their reminders. Off means that only this card and Home Assistant show them."],
  alert_almost_done: ["Almost done alert", "Comes a few degrees before a food probe's target. Choose Off if you don't want it."],
  almost_degrees: ["Almost done alert, before target", "How far before a food probe's target the almost done alert comes."],
  alert_hot_no_alarm: ["Probe warming up with no alarm set", "Comes when a food probe is heating up and has no alarm, and offers to set one."],
  reminders: ["Alarm triggered reminders", "Repeats the alert of a triggered alarm until you deal with it. This covers food and ambient alarms."],
  reminder_every: ["Food reminders, every", "The time between reminders about food that reached its target."],
  ambient_reminder_every: ["Ambient reminders, every", "The time between reminders while the ambient temp is out of range. They stop when it's back in range."],
  raise_by: ["Raise button", "How much the raise button on a food alert adds to the target."],
  alert_probe_silent: ["Probe stopped reporting", "Only for probes with an armed alarm. Lost contact, behind the cog above the probes, sets how long a probe may be silent."],
  alert_gateway: ["Gateway lost", "Also covers all probes going silent at once. Alarms can't sound until contact is back."],
  alert_mode: ["Probe seems to be in another mode", "Sent when a probe's reports don't fit its dropout setting. This card shows it too."],
  alert_battery: ["Low battery", "Sent once when the battery of a probe or the gateway gets low, and again only after it was charged."],
  battery_low: ["Battery is low at", "From here down you get the alert, and a red battery appears on the probe's tile."],
  alert_cook_ended: ["Cook automatically ended", "Sent when a cook ends by itself, or when you end it from one alert while other alarms are armed. Turning this off doesn't stop cooks from ending. This card also has Undo."],
  alert_cook_resumed: ["Cook came back", "Sent when a cook ended because its probes went silent, and one returns still hot."],
  critical_volume: ["Critical volume on iPhone", "How loud critical alerts are. Android uses the phone's own alarm volume."],
  warn_phones: ["Warn when nobody gets alerts", "A line at the top of this card when no phone is chosen, every phone is turned off, or food or ambient alarms are set to Off. Its × turns this off."],
  warn_polling: ["Warn about the polling interval", "A line at the top of this card when ThermoWorks Cloud isn't set to fetch readings every 30 seconds. Its × turns this off."],
  gateway_after: ["Gateway alert after", "How long the gateway may be silent. Automatic works it out from how often your gateway reports. A longer time also holds back alerts about its probes, because their silence can't be told apart from the gateway's."],
  auto_start: ["Start cooks automatically", "If this is off, only Start cook starts one. Alarms work either way."],
  start_armed: ["Start when an alarm is armed", "Arming any alarm starts a cook: with its bell, a new target, a preset or Apply."],
  start_meat_hot: ["Start when food gets hot", "Starts a cook when a food probe with an armed alarm goes above the temperature below."],
  meat_hot: ["Food counts as cooking at", "Starts a cook if a probe goes above this temperature. If the probe has no armed alarm, you're asked first."],
  start_ambient_hot: ["Start when the ambient temp gets hot", "Starts a cook when an ambient probe goes above the temperature below."],
  ambient_hot: ["Ambient temp counts as cooking at", "Starts a cook if an ambient probe goes above this temperature. Keep it above what the probe reaches just by sitting in the sun."],
  auto_end: ["End cooks automatically", "A cook that ends disarms every alarm. If this is off, only you can end one."],
  end_cold: ["End when the probes cool down", "For probes that still report. Every food probe that got hot has to be cool, or silent, for the cook to end. Ambient probes only count when no food probe is in use."],
  cold: ["All probes cooled down below", "How cool they have to be."],
  cold_for: ["All probes cooled down for", "How long they have to stay that cool. Choose longer if you rinse a probe and use it again."],
  end_silent: ["End when the probes go silent", "For probes that were docked or switched off. They stop reporting, often while their last reading is still hot, so cooling down can't tell. The gateway has to be reporting."],
  silent_end: ["All probes silent for", "Choose longer if you dock probes partway through a cook."],
  end_outage: ["End when the gateway goes silent", "For an internet or power outage. The cook goes on for as long as any probe still reports. Without a gateway, this goes by the probes."],
  outage_end: ["Gateway silent for", "The cook may well still be going during an outage, so this is longer than for silent probes."],
  end_no_alarm: ["End when all alarms are disarmed", "Only if an alarm was armed during the cook."],
  no_alarm_end: ["All alarms disarmed for", "Counts from when the last alarm of any kind is disarmed. Choose longer if you disarm one well before arming the next."],
  rate_window: ["Rate of rise averages over", "Short follows burgers and steak quickly. Long is steadier for brisket. Almost half of this time is needed before anything displays. Until then the probe says that it's waiting."],
  show_rate: ["Show rate of rise", "The arrow and number under each probe's name."],
  rate_per: ["Rate of rise per", "What this card shows. Home Assistant has a sensor for each: Rate of rise, and Rate of rise per minute."],
  fine_steps: ["1° steps for − and +", "One tap of the − or + beside a target goes to the next multiple of 5°. Turn this on to change targets by 1° instead. You can type any target either way."],
  max_target: ["Highest target", "The most you can enter as a target. Raise it for a pizza oven."],
  show_battery: ["Always show battery level", "Off: the battery only appears beside the temperature when it's low. Settings, under Alerts, has the level that counts as low."],
  whole_degrees: ["Whole degrees", "Shows 201° instead of 201.3°. A food probe shows its target only once it has really reached it, so 202.9° is still 202°."],
  layout: ["Charts on a wide screen", "To the right of the probes, which are then stacked on the left, or above them. Phones always have the charts above."],
  ambient_margin: ["Alarms on each side, by", "For all ambient presets, yours and the built-in ones. A preset sets the high alarm this far above its temperature and the low alarm this far below it. The warning zone is the last part before each alarm."],
  warning_zone: ["Ambient temp warning zones", "Also alerts when the ambient temp stays close to a limit for a few minutes. If this is off, an ambient alarm only triggers at its limit. The button next to each ambient alarm sets its zone."],
};
/* Settings that do nothing, and are hidden, unless these are on. */
const NEEDS = {
  start_armed: ["auto_start"], start_meat_hot: ["auto_start"], start_ambient_hot: ["auto_start"], ambient_hot: ["auto_start", "start_ambient_hot"],
  end_cold: ["auto_end"], cold: ["auto_end", "end_cold"], cold_for: ["auto_end", "end_cold"],
  end_silent: ["auto_end"], silent_end: ["auto_end", "end_silent"], end_outage: ["auto_end"], outage_end: ["auto_end", "end_outage"],
  end_no_alarm: ["auto_end"], no_alarm_end: ["auto_end", "end_no_alarm"], rate_per: ["show_rate"],
};
const OUTAGE = 900000; // a longer time between two readings isn't drawn across
/* Each chart has its own of these, behind its cog. */
const CHART_TEXT = {
  range: ["Temperatures shown", "Fit all shows every reading and alarm. Near alarms goes from just below the low alarm to just above the high one. Fixed range is what you enter."],
  margin: ["Past the alarms by", "How far below the low alarm and above the high one the chart goes. Without an armed alarm on one side, that side fits the readings."],
  low: ["From", "Leave it empty to fit the readings and alarms on this side."],
  high: ["To", "Leave it empty to fit the readings and alarms on this side."],
  step: ["Temperature lines, every", "Leave it empty to fit the chart's height."],
};
/* These apply to both charts, and are behind the cog of each. */
const CHARTS_TEXT = {
  chart_time: ["Show time as", "Clock time, or the time since the cook started. Without a cook the charts show clock time."],
  chart_time_every: ["Times along the bottom, every", "Leave it empty to fit the width. If they would overlap, some are left out."],
  chart_lines: ["Vertical lines", "Lines that mark the time."],
  chart_line_every: ["Vertical lines, every", "Leave it empty to draw one at each time along the bottom."],
};
/* Settings of one probe. The last four are behind the button next to an ambient alarm. */
const PROBE_TEXT = {
  role: ["Measures", "Food probes have a target. Ambient probes measure the air around the food, and have a high and a low alarm. Check the probe's targets after changing this."],
  color: ["Color", "The probe's color on this card and in the charts."],
  notifications: ["All alerts about this probe", "Off stops every alert about this probe on all phones: its alarms and reminders, almost done, warming up with no alarm, max temperature exceeded, stopped reporting and another mode. This card still shows them. For example, turn it off for a spare probe that you only use to check the fridge or a water pan, while the other probes still alert you."],
  limit: ["Max device temperature", "The highest temperature that doesn't damage the probe. Leave it empty if you don't want to be warned about that."],
  limit_alert: ["Max temperature exceeded", "Sent once when the probe reaches its max device temperature, so it needs that filled in above. Alerts about its high and low alarms are behind the gear at the top, under Alerts."],
  high_window: ["High alarm: zone starts before it by", "How far below the high alarm the warning zone starts."],
  high_delay: ["High alarm: alert in the zone after", "How long in a row it can be in the warning zone before an alert."],
  low_window: ["Low alarm: zone starts before it by", "How far above the low alarm the warning zone starts."],
  low_delay: ["Low alarm: alert in the zone after", "How long in a row it can be in the warning zone before an alert. It lets you open the lid."],
};
const LEVELS_HELP = "Each alert can be turned off. Regular follows the phone's own sound settings. Critical sounds even when the phone is silenced or in Do Not Disturb.";
const PRESETS_HELP = "Tap the fork and knife beside a food probe's alarm to pick one. Your own come first in that list. Meat keeps warming a little after you take it off the heat, so you may want a target a few degrees lower.";
const AMBIENT_HELP = "Tap the star on an ambient probe's tile to pick one. That sets and arms its high and low alarms around it. Your own come first in that list.";
const CHARTED_HELP = "Hiding a probe only takes its line and its alarms' lines out of the chart. Its alarms still work. It's shown again if you remove the probe and add it back.";
const LEVELS = ["off", "regular", "critical"];
const CHOICES = { off: "Off", regular: "Regular", critical: "Critical", hour: "Hour", minute: "Minute", meat: "Food", ambient: "Ambient", fit: "Fit all", alarms: "Near alarms", fixed: "Fixed range", clock: "Clock time", elapsed: "Time since start", above: "Above the probes", beside: "Beside the probes" };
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
const dot = (color) => el("span", { className: "dot", style: `background:${color}` });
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
ha-card { padding: 16px; display: flex; flex-direction: column; gap: 16px; color: var(--primary-text-color); }
:host([panel]) ha-card { box-sizing: border-box; min-height: calc(100vh - var(--header-height, 56px)); min-height: calc(100dvh - var(--header-height, 56px) - var(--safe-area-inset-top, 0px) - var(--safe-area-inset-bottom, 0px)); }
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
.edit input, .drop select, .drop input, .set select, .set input { height: 44px; box-sizing: border-box; border: 1px solid var(--divider-color); border-radius: 10px; padding: 0 10px; background: var(--card-background-color, none); color: inherit; font: inherit; font-size: 16px; }
.gear { min-width: 44px; min-height: 44px; border-radius: 10px; color: var(--secondary-text-color); }
.notes { display: grid; gap: 8px; }
.note > span { flex: 1 1 200px; padding: 6px 0; }
.note .bad { flex: 1 1 100%; color: var(--error-color); }
.note .gear { margin-right: -10px; }
.note { display: flex; flex-wrap: wrap; align-items: center; gap: 0 8px; padding: 0 14px; border: 1px solid var(--error-color); border-radius: 12px; font-size: 14px; min-height: 44px; }
.presets { cursor: pointer; }
.pick { position: relative; width: 36px; height: 44px; display: grid; place-items: center; flex: none; border-radius: 10px; color: var(--secondary-text-color); }
.pick.step { width: 44px; margin: auto 0 0 -6px; color: inherit; --mdc-icon-size: 22px; }
.zone { width: 44px; height: 44px; flex: none; box-sizing: border-box; border: solid transparent; border-width: 3px 0; border-radius: 12px; background: var(--secondary-background-color) padding-box; color: var(--secondary-text-color); font-size: 12px; line-height: 1.2; }
.zone b { display: block; font-size: 14px; color: var(--primary-text-color); font-variant-numeric: tabular-nums; }
.pick select { position: absolute; inset: 0; width: 100%; opacity: 0; }
.pick:focus-within { outline: 2px solid var(--primary-color); }
.presets option, .presets optgroup { color: var(--primary-text-color); background: var(--card-background-color, #fff); }
dialog { width: min(560px, 100vw); max-width: 100vw; max-height: min(860px, 100dvh); box-sizing: border-box; padding: 0; border: 0; border-radius: 16px; background: var(--card-background-color, #fff); color: var(--primary-text-color); }
dialog::backdrop { background: rgba(0,0,0,.5); }
dialog[open] { display: flex; flex-direction: column; }
.bar { display: flex; align-items: center; justify-content: space-between; padding: 8px 8px 8px 20px; border-bottom: 1px solid var(--divider-color); font-size: 18px; font-weight: 600; }
.sheet { overflow-y: auto; overscroll-behavior: contain; padding: 4px 20px 20px; }
.sheet > details { border-bottom: 1px solid var(--divider-color); }
.sheet > details > summary { min-height: 52px; display: flex; align-items: center; gap: 12px; cursor: pointer; font-weight: 600; }
.sheet > details > summary::after { content: "▾"; margin-left: auto; color: var(--secondary-text-color); }
.sheet > details[open] > summary::after { transform: rotate(180deg); }
.group { padding-bottom: 12px; }
.group h4 { margin: 12px 0 0; font-size: 14px; display: flex; align-items: center; gap: 8px; }
.group > p { margin: 0 0 4px; font-size: 14px; color: var(--secondary-text-color); }
.set { position: relative; display: flex; flex-wrap: wrap; align-items: center; min-height: 52px; font-size: 14px; }
.set .label { flex: 1 1 110px; min-width: 0; }
.set .value { display: flex; align-items: center; gap: 6px; min-width: 0; }
.set .value input { width: 104px; }
.set .value input::placeholder { font-size: 14px; }
.set .value.wide { flex: 1 1 100%; }
.set .value.wide input:first-child { flex: 1 1 60px; min-width: 0; }
.set.named { gap: 10px; }
.set.named .battery { margin-right: 4px; }
.search { position: sticky; top: 0; z-index: 2; display: flex; align-items: center; gap: 8px; margin: 0 0 4px; padding: 4px 0 8px; background: var(--card-background-color, #fff); color: var(--secondary-text-color); }
.search input { flex: 1; min-width: 0; min-height: 44px; box-sizing: border-box; padding: 0 10px; border: 1px solid var(--divider-color); border-radius: 10px; background: none; color: var(--primary-text-color); font: inherit; font-size: 16px; }
.miss { display: none !important; }
.nothing { color: var(--secondary-text-color); }
.note a[href] { color: var(--primary-color); font-weight: 600; }
.set.named input { flex: 1; min-width: 0; }
.set .value span { min-width: 24px; color: var(--secondary-text-color); }
.set .bad { flex: 1 1 100%; color: var(--error-color); padding-bottom: 6px; }
.switch { width: 48px; height: 28px; margin: 8px 0; border-radius: 14px; background: var(--disabled-color, #9e9e9e); position: relative; flex: none; }
.switch::before { content: ""; position: absolute; inset: -8px 0; }
.switch::after { content: ""; position: absolute; width: 22px; height: 22px; border-radius: 50%; top: 3px; left: 3px; background: #fff; transition: left .15s; }
.switch[aria-checked="true"] { background: var(--primary-color); }
.switch[aria-checked="true"]::after { left: 23px; }
.small { width: min(420px, 100vw - 32px); }
.plain .info, .bare .info { display: none; }
.set.bare { gap: 10px; min-height: 44px; }
.small h5 { margin: 12px 0 0; font-size: 14px; }
.small h5 + p { font-size: 14px; color: var(--secondary-text-color); }
.small .sheet { padding-top: 12px; }
.small p { margin: 0 0 8px; }
.small h4 { margin: 0; font-size: 14px; }
.small .set + h4 { margin-top: 12px; padding-top: 16px; border-top: 1px solid var(--divider-color); }
@media (max-width: 600px) { dialog:not(.small) { width: 100vw; height: 100dvh; max-height: 100dvh; margin: 0; border-radius: 0; }
  /* clear of the phone's clock and home bar */
  dialog:not(.small) .bar { padding-top: calc(8px + max(var(--safe-area-inset-top, 0px), env(safe-area-inset-top, 0px))); }
  dialog:not(.small) .sheet { padding-bottom: calc(20px + max(var(--safe-area-inset-bottom, 0px), env(safe-area-inset-bottom, 0px))); } }
.hint { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; font-size: 14px; color: var(--secondary-text-color); }
.drop { position: relative; }
.rows { display: grid; grid-template-columns: minmax(0, 1fr); gap: 10px; padding-top: 4px; max-width: 600px; }
.row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 10px; font-size: 14px; }
.row .name { flex: 1 1 72px; }
.row select { flex: 1 1 0; min-width: 0; max-width: 340px; }
.pair { flex-wrap: nowrap; }
.pair .name { flex: 0 0 auto; width: 30%; max-width: 160px; }
.row label { flex: none; width: 96px; }
.row input { width: 64px; }
.info { min-width: 44px; min-height: 44px; color: var(--secondary-text-color); }
.tip { display: none; position: fixed; z-index: 5; pointer-events: none; box-sizing: border-box; padding: 12px 14px; border-radius: 12px; border: 1px solid var(--divider-color); background: var(--card-background-color, #fff); box-shadow: 0 4px 16px rgba(0,0,0,.25); color: var(--primary-text-color); font-size: 14px; line-height: 1.4; }
.tip.open { display: block; }
.tip table { width: 100%; border-collapse: collapse; margin: 0 0 8px; }
.tip th, .tip td { text-align: left; padding: 4px 6px 4px 0; vertical-align: top; }
.tip th { font-weight: 600; }
.zones { display: grid; gap: 2px; margin-top: 10px; border-radius: 8px; overflow: hidden; }
.zones div { padding: 8px 10px; border-left: 4px solid; }
.zones b { display: block; }
.zones .now { border-color: var(--error-color); background: color-mix(in srgb, var(--error-color) 18%, transparent); }
.zones .soon { border-color: var(--warning-color, #ffa600); background: color-mix(in srgb, var(--warning-color, #ffa600) 18%, transparent); }
.zones .fine { border-color: var(--success-color, #43a047); background: color-mix(in srgb, var(--success-color, #43a047) 14%, transparent); }
.warn { color: var(--error-color) !important; }
.main { min-height: 48px; padding: 0 20px; border-radius: 12px; font-weight: 600; background: var(--primary-color); color: var(--text-primary-color, #fff); }
.main.end { background: var(--secondary-background-color); color: var(--primary-text-color); }
.main.sure { background: var(--error-color); color: #fff; }
.probes { display: grid; gap: 8px; grid-template-columns: repeat(auto-fit, minmax(min(100%, 340px), 1fr)); align-content: start; }
.probe { border: 1px solid var(--divider-color); border-radius: 12px; padding: 4px 6px 6px 12px; display: grid; grid-template-columns: minmax(0, 1fr) 184px; gap: 0 6px; align-content: start; }
.probe .dot { width: 24px; height: 24px; }
.probe .hint { grid-column: 1 / -1; }
.probe.hit { border-color: var(--error-color); box-shadow: inset 0 0 0 1px var(--error-color); background: color-mix(in srgb, var(--error-color) 9%, transparent); }
.dot { display: block; width: 18px; height: 18px; border-radius: 50%; flex: none; box-sizing: border-box; }
.probe { position: relative; cursor: grab; -webkit-user-select: none; user-select: none; -webkit-touch-callout: none; }
.probe.drag { z-index: 3; cursor: grabbing; background: var(--card-background-color, #fff); box-shadow: 0 6px 20px rgba(0,0,0,.45); }
.probe .bad { grid-column: 1 / -1; color: var(--error-color); font-size: 14px; }
.extra { margin-top: auto; display: flex; align-items: center; gap: 6px; }
.count { color: var(--error-color); font-size: 13px; font-weight: 600; line-height: 1.25; font-variant-numeric: tabular-nums; }
.left { min-width: 0; display: flex; flex-direction: column; align-items: start; }
.read { min-width: 0; padding-top: 8px; display: flex; align-items: flex-start; gap: 8px; text-align: left; }
/* Beside the temperature and under the dot. The level fills it from the left */
.line { position: relative; display: block; margin-top: 10px; }

.line .battery { position: absolute; left: -32px; top: calc(50% - 5.5px); }
.battery { --ink: var(--primary-text-color); --on: var(--card-background-color, #fff); --rest: 55%; position: relative; flex: none; width: 22px; height: 11px; border-radius: 4px; display: flex; align-items: center; justify-content: center; color: var(--on); font-size: 9.5px; font-weight: 700; line-height: 11px;
  background: linear-gradient(to right, var(--ink) var(--level, 0%), color-mix(in srgb, var(--ink) var(--rest), var(--on)) var(--level, 0%)); }
.battery::after { content: ""; position: absolute; left: calc(100% + 1px); top: 3.5px; width: 1.5px; height: 4px; border-radius: 0 1.5px 1.5px 0; background: color-mix(in srgb, var(--ink) var(--rest), var(--on)); }
/* On a layer of its own, box and digits are rounded to the same pixels, at any zoom */
.battery { will-change: transform; }
.battery[hidden] { display: none; }
/* Centers the digits themselves, not the line with its room for descenders */
.battery span { display: block; text-box: trim-both cap alphabetic; translate: 0 -.1px; }
.battery.low { --ink: var(--error-color); --rest: 82%; color: #fff; }
.who { flex: 1; min-width: 0; display: grid; grid-template-columns: minmax(0, 1fr); line-height: 1.3; }
.name { min-width: 0; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.who .name { white-space: normal; display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; }
.more { display: grid; grid-template-columns: minmax(0, 1fr); line-height: 1.3; text-align: left; }
.temp { display: block; font-size: 32px; line-height: 1; font-weight: 600; font-variant-numeric: tabular-nums; }
.hit .temp { color: var(--error-color); }
.old .temp { color: var(--secondary-text-color); }
.rate { display: flex; align-items: center; gap: 4px; color: var(--secondary-text-color); font-size: 13px; font-variant-numeric: tabular-nums; }
.rate ha-icon { --mdc-icon-size: 18px; transition: transform .3s; }
.off { flex: none; min-width: 36px; min-height: 44px; color: var(--secondary-text-color); font-size: 14px; border-radius: 10px; --mdc-icon-size: 18px; }
.off span, .off.sure ha-icon { display: none; }
.off.sure { padding: 0 8px; color: var(--error-color); font-weight: 600; }
.off.sure span { display: inline; }
.alarm:has(.sure) > :is(.zone, .pick) { display: none; }
.alarm { display: flex; align-items: center; gap: 4px; }
.alarm .target { flex: 1; min-width: 0; }
.alarm .zone:last-child { margin-right: 40px; }
.bell { flex: 1; min-width: 0; display: flex; align-items: center; gap: 6px; min-height: 44px; text-align: left; border-radius: 10px; color: var(--secondary-text-color); font-size: 14px; line-height: 1.25; --mdc-icon-size: 20px; }
.bell small { display: block; font-size: 13px; font-weight: 400; }
.bell[aria-pressed="true"] { color: var(--primary-text-color); font-weight: 600; }
.bell.ringing, .bell.ringing small, .bell.soon small { color: var(--error-color); font-weight: 600; }
.step { width: 44px; height: 44px; border-radius: 10px; background: var(--secondary-background-color); font-size: 22px; line-height: 1; flex: none; }
.target { width: 62px; height: 44px; box-sizing: border-box; text-align: center; border: 1px solid var(--divider-color); border-radius: 10px; background: none; font-size: 16px; font-variant-numeric: tabular-nums; appearance: textfield; -moz-appearance: textfield; }
.target::-webkit-inner-spin-button, .target::-webkit-outer-spin-button { -webkit-appearance: none; margin: 0; }
.idle, .foot { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; color: var(--secondary-text-color); font-size: 14px; }
.idle { grid-column: 1 / -1; order: 1000; }
.chip { display: flex; align-items: center; gap: 8px; min-height: 44px; padding: 0 14px; border: 1px solid var(--divider-color); border-radius: 22px; color: var(--primary-text-color); }
.charts { display: grid; gap: 8px 24px; grid-template-columns: repeat(auto-fit, minmax(min(100%, 420px), 1fr)); align-content: start; min-width: 0; }
.chead { display: flex; align-items: center; gap: 4px; min-height: 44px; font-size: 14px; }
.chead h3 { margin: 0 auto 0 0; font-size: 14px; font-weight: 600; }
.chead .at { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 0 12px; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
.at span { display: flex; align-items: center; gap: 9px; }
.at .dot { width: 10px; height: 10px; }
.chead .at:not(:empty) ~ * { display: none; }
.quick { position: relative; min-width: 0; height: 44px; display: flex; align-items: center; gap: 4px; padding: 0 4px; border-radius: 10px; color: var(--secondary-text-color); --mdc-icon-size: 18px; }
.quick span { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.quick select { position: absolute; inset: 0; width: 100%; opacity: 0; font-size: 16px; cursor: pointer; }
.quick:focus-within { outline: 2px solid var(--primary-color); }
.now-row { grid-column: 1 / -1; display: flex; justify-content: space-between; gap: 4px; overflow-x: auto; }
.now-row button { flex: none; display: flex; align-items: center; gap: 5px; min-height: 44px; font-size: 16px; font-weight: 600; font-variant-numeric: tabular-nums; }
.now-row .dot { width: 14px; height: 14px; }
.now-row .hit { color: var(--error-color); }
.now-row .old { color: var(--secondary-text-color); }
@container (min-width: 600px) { .now-row { display: none; } }
.plot { height: 170px; touch-action: pan-y; }
.plot svg { display: block; width: 100%; height: 100%; overflow: visible; }
.plot text { fill: var(--secondary-text-color); font-size: 12px; }
.body { flex: 1 0 auto; display: grid; gap: 16px; min-width: 0; align-content: start; }
.swap { display: none; }
.body > * { min-width: 0; }
.foot > span { margin-right: 4px; }
.foot { flex-wrap: nowrap; justify-content: flex-end; gap: 4px; border-top: 1px solid var(--divider-color); padding-top: 12px; }
.apply { min-height: 44px; padding: 0 14px; border-radius: 10px; background: var(--secondary-background-color); color: var(--primary-text-color); }
@container (max-width: 374px) { .foot { flex-wrap: wrap; } .foot > span { flex-basis: 100%; } .probe .dot { width: 18px; height: 18px; } .read { gap: 6px; } .who .name { -webkit-line-clamp: 3; } .temp { font-size: 26px; } .line .battery { left: -26px; } }
@container (max-width: 339px) { .line .battery { display: none; } .temp { margin-left: -24px; } }
@container (min-width: 700px) { .plot { height: 220px; } }
@container (min-width: 1000px) { .plot { height: 260px; } }
@container (min-width: 900px) { .beside { grid-template-columns: minmax(340px, 400px) minmax(0, 1fr); gap: 24px; } .beside .side { order: -1; } .beside .probes { grid-template-columns: minmax(0, 1fr); } .beside .charts { grid-template-columns: minmax(0, 1fr); } .beside .plot { height: 260px; } .beside .alone .plot { height: 572px; } /* as tall as two */ .swap { display: block; } }
@container (min-width: 900px) { @media (min-height: 800px) { .beside .charts { position: sticky; top: calc(var(--header-height, 56px) + 16px); align-self: start; } } } /* stays in view beside many probes */
.side { display: grid; gap: 4px; align-content: start; }
[hidden] { display: none !important; }
`;

class CookManagerCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._history = {}; // the readings of each temperature sensor: [time, value]
    this._silent = {}; // when its probe wasn't reporting: [from, to]
    this._sources = {}; // what each probe reads, kept while Home Assistant restarts
    this._time = read(STORE) ?? {}; // the time range picked for the charts: { idle, cook, value }
  }

  /* Home Assistant says when the card has a page to itself. Then it reaches the bottom of it. */
  set layout(layout) { this.toggleAttribute("panel", layout === "panel"); }

  setConfig(config) { this._config = config; }
  getCardSize() { return 12; }
  getGridOptions() { return { columns: "full", min_columns: 6 }; }
  static getStubConfig() { return {}; }

  connectedCallback() {
    this._timer = setInterval(() => { this._load(); this._update(); }, 60000);
    this._resize = new ResizeObserver(() => this._draw());
    for (const c of Object.values(this._charts ?? {})) this._resize.observe(c.plot);
    this._follow();
  }
  disconnectedCallback() { clearInterval(this._timer); clearTimeout(this._second); this._resize?.disconnect(); this._unfollow(); }

  /* Settings that aren't entities. The subscription is lost with the connection, and while Home
     Assistant starts it can fail because Cook Manager isn't there yet, so keep trying. */
  async _follow() {
    const connection = this._hass?.connection;
    if (!connection || !this.isConnected || this._hass.connected === false || this._followed) return;
    const mine = this._followed = {};
    clearTimeout(this._retry);
    try {
      mine.stop = await connection.subscribeMessage((settings) => {
        if (this._followed !== mine || !settings) return; // null while Cook Manager restarts
        this._settings = settings;
        this._update();
      }, { type: "cook_manager/settings/subscribe" }, { resubscribe: false });
      if (this._followed !== mine) mine.stop()?.catch?.(() => {});
    } catch {
      if (this._followed !== mine) return;
      this._followed = null;
      this._retry = setTimeout(() => this._follow(), 5000);
    }
  }
  _unfollow() {
    const old = this._followed;
    this._followed = null;
    clearTimeout(this._retry);
    if (this._hass?.connected !== false) old?.stop?.()?.catch?.(() => {});
  }
  _setting(key) { return this._settings?.settings[key]?.value; }

  set hass(hass) {
    const old = this._hass;
    this._hass = hass;
    // Black can't be seen on a dark card, so it is gray there
    this.style.setProperty("--cook-manager-black", hass.themes?.darkMode ? "#666666" : "#111111");
    if (hass.connected === false) this._unfollow(); else this._follow();
    if (!old || old.entities !== hass.entities || old.devices !== hass.devices || !this._ids || this._moved()) this._discover();
    if (old && !Object.values(this._ids.all).some((id) => old.states[id] !== hass.states[id])) return;
    for (const p of this._ids.probes) this._append(p);
    const { cook_active: active, start_time: start } = this._ids.hub;
    // Another start time can need older readings
    if (old && [active, start].some((id) => old.states[id]?.state !== hass.states[id]?.state)) this._load();
    this._update();
  }

  _source(id) {
    const a = this._hass.states[id]?.attributes;
    return a?.temperature_entity ? { temperature: a.temperature_entity, role: a.role, color: a.color } : null;
  }
  /* Whether a probe has turned up, or reads something else. While Home Assistant starts, the
     entities are listed before they have attributes. */
  _moved() {
    return this._rates.some((id) => {
      const now = this._source(id), was = this._sources[id];
      return now && (!was || Object.keys(now).some((k) => now[k] !== was[k]));
    });
  }
  /* Find our entities by what they are, so renaming them is fine. */
  _discover() {
    const mine = Object.values(this._hass.entities).filter((e) => e.platform === "cook_manager");
    const byDevice = {};
    for (const e of mine) (byDevice[e.device_id] ??= {})[e.translation_key] = e.entity_id;
    const hub = Object.values(byDevice).find((d) => d.cook_active) ?? {};
    const phones = mine.filter((e) => e.translation_key === "phone").map((e) => e.entity_id).sort();
    delete hub.phone; // there can be several
    const rows = Object.entries(byDevice).filter(([, d]) => d.rate_of_rise);
    const demo = (p) => p.temperature.startsWith("sensor.cook_manager_demo_probe_"); // after the real ones
    this._rates = rows.map(([, d]) => d.rate_of_rise);
    const probes = rows.map(([id, d]) => {
      const now = this._source(d.rate_of_rise);
      if (now) this._sources[d.rate_of_rise] = now;
      const a = this._sources[d.rate_of_rise] ?? {};
      const device = this._hass.devices[id];
      return { id, ...d, name: device?.name_by_user || device?.name || "Probe", temperature: a.temperature, role: a.role, color: COLORS[a.color] ?? a.color };
    }).filter((p) => p.temperature)
      .sort((a, b) => (a.role === "ambient") - (b.role === "ambient") || demo(a) - demo(b) || (a.rate_of_rise < b.rate_of_rise ? -1 : 1)); // their ids stay the same when they're renamed
    const key = JSON.stringify([hub, probes, phones]);
    if (this._ids && key === this._key) return;
    this._key = key;
    this._ids = { hub, probes, phones, all: [...phones, ...Object.values(hub), ...probes.flatMap((p) => Object.values(p))] };
    this._build();
    this._load();
  }

  _state(id) { return id ? this._hass.states[id] : undefined; }
  _on(id) { return this._state(id)?.state === "on"; }
  /* With `bad`, the reason is shown there if it isn't allowed, and not in Home Assistant's own way. */
  _call(id, service, data, bad) {
    const work = this._hass.callService(id.split(".")[0], service, { entity_id: id, ...data }, undefined, !bad);
    return bad ? this._save(work, bad) : work;
  }
  _toggle(id, bad) { return this._call(id, this._on(id) ? "turn_off" : "turn_on", {}, bad); }
  _info(id) { this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: id }, bubbles: true, composed: true })); }

  /* Building: once per set of probes. After that only text and attributes change,
     so typing in a box or pressing a button is never interrupted. */
  _build() {
    const { hub, probes } = this._ids;
    const root = this.shadowRoot;
    const open = this._ui?.sheets.filter((s) => s.dialog.open).map((s) => ({
      title: s.title, section: s.sheet.querySelector("details[open]")?.dataset.title, top: s.sheet.scrollTop,
    }))[0];
    // Renaming a probe rebuilds the card, maybe while the next name is being typed
    const typing = this.shadowRoot.activeElement, name = typing?.dataset.probe && { id: typing.dataset.probe, value: typing.value, from: typing.selectionStart, to: typing.selectionEnd };
    this._resize?.disconnect();
    if (!hub.cook_active) {
      root.replaceChildren(el("style", { textContent: CSS }), el("ha-card", {}, "Add the Cook Manager integration first, under Settings, Devices & services."));
      this._ui = null;
      return;
    }
    const ui = this._ui = { probes: {}, steppers: [], drops: [], rows: [], presets: [], own: [], zones: [], dialogs: [], sheets: [], names: [], batteries: [], searches: [] };
    ui.title = el("b"); ui.sub = el("span");
    ui.change = el("button", { className: "link", textContent: "Change", ariaLabel: "Change the start time", onclick: () => this._editStart(ui.edit.hidden) });
    ui.start = el("input", { type: "datetime-local", ariaLabel: "Start time" });
    ui.edit = el("div", { className: "edit", hidden: true }, "Started", ui.start,
      el("button", { className: "link", textContent: "Now", onclick: () => { ui.start.value = this._local(Date.now()); } }),
      el("button", { className: "link", textContent: "Save", onclick: () => this._saveStart() }),
      el("button", { className: "link", textContent: "Cancel", onclick: () => this._editStart(false) }));
    ui.undo = el("button", { className: "link", textContent: "Undo end of cook", onclick: () => this._call(hub.undo_end, "press") });
    ui.main = el("button", { className: "main", onclick: () => this._startOrEnd() });
    ui.gear = el("button", { className: "gear", ariaLabel: "Settings", title: "Settings", onclick: () => this._open(ui.settings) }, icon("cog"));
    ui.swap = el("button", { className: "gear swap", onclick: () => this._change({ layout: this._setting("layout") === "beside" ? "above" : "beside" }, ui.bad) }, el("ha-icon"));
    ui.bad = el("div", { className: "bad", hidden: true });
    ui.noPhone = this._note("warn_phones", "Open settings", () => this._open(ui.settings));
    ui.polling = this._note("warn_polling", "Set to 30 seconds", () => this._call(this._settings.polling.entity_id, "set_value", { value: this._settings.polling.expected }, ui.polling.bad));
    ui.gateway = this._note();
    ui.gatewayLink = el("a", { textContent: "gateway", onclick: (e) => {
      if (!ui.gatewayLink.href || e.ctrlKey || e.metaKey || e.shiftKey) return;
      e.preventDefault(); // without loading Home Assistant again
      history.pushState(null, "", ui.gatewayLink.href);
      window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
    } });
    ui.gateway.text.append("No contact with the ", ui.gatewayLink, ", so alarms can't sound until it's back. Check its power and Wi-Fi.");
    ui.none = this._note(null, "Show demo probes", () => this._demo(true, ui.none.bad));
    ui.idle = el("div", { className: "idle" }, "Not in use:");
    const tiles = probes.map((p) => this._buildProbe(p));
    ui.now = el("div", { className: "now-row" }, ...probes.map((p) => {
      const t = ui.probes[p.id];
      t.brief = el("span");
      return t.now = el("button", { ariaLabel: `Go to ${p.name}`, onclick: () => t.tile.scrollIntoView({ behavior: "smooth", block: "center" }) }, dot(p.color), t.brief);
    }));
    this._charts = {};
    const charts = ["meat", "ambient"].filter((r) => probes.some((p) => p.role === r)).map((role) => {
      const c = this._charts[role] = { probes: probes.filter((p) => p.role === role), note: el("span", { className: "at" }), plot: el("div", { className: "plot" }) };
      const name = role === "meat" ? "Food" : "Ambient", bad = el("div", { className: "bad", hidden: true });
      const settings = this._chartDialog(role, name, c.probes);
      // In the first chart's heading only, but it sets the time shown in both
      c.time = this._quick("clock-outline", "Time shown in the charts", [["cook", "This cook"], ...WINDOWS], (value) => {
        const active = this._on(hub.cook_active), picked = value === "cook" ? value : Number(value);
        Object.assign(this._time, active ? { cook: this._cook(), value: picked } : { idle: picked });
        save(STORE, this._time);
        this._load(); this._update();
      });
      c.range = this._quick("arrow-expand-vertical", `Temperatures shown in the ${name.toLowerCase()} chart`, this._ranges(role).map((value) => [value, CHOICES[value]]), (range) => {
        this._change({ [`${role}_chart_range`]: range }, bad).then((saved) => { if (saved && range === "fixed") settings.showModal(); });
      });
      c.cog = el("button", { className: "gear", ariaLabel: `${name} chart settings`, title: "Chart settings", onclick: () => { this._update(); settings.showModal(); } }, icon("cog"));
      const point = (e) => { c.hover = e.clientX - c.plot.getBoundingClientRect().left; this._draw(role); };
      c.plot.addEventListener("pointerdown", point);
      c.plot.addEventListener("pointermove", point);
      c.plot.addEventListener("pointerleave", () => { c.hover = null; this._draw(role); });
      this._resize?.observe(c.plot);
      return c.node = el("div", { className: "chart" }, el("div", { className: "chead" }, el("h3", {}, name), c.note, c.time.node, c.range.node, c.cog), bad, c.plot);
    });

    const foot = el("div", { className: "foot" }, el("span", {}, "All food probes to"), this._presetPicker(hub.master_target, "Preset for all food probes"), ...this._stepper(hub.master_target, "target for all food probes"),
      el("button", { className: "apply", textContent: "Apply", onclick: () => this._call(hub.apply_to_all, "press") }));

    this._buildSettings();
    this._buildSetup(probes);
    root.replaceChildren(el("style", { textContent: CSS }), el("ha-card", {},
      el("div", { className: "head" }, el("div", { className: "status" }, ui.title, el("div", { className: "sub" }, ui.sub, ui.change)), ui.undo, ui.main, ui.swap, ui.gear, ui.edit, ui.bad), ui.notes = el("div", { className: "notes" }, ui.gateway.node, ui.noPhone.node, ui.polling.node),
      ui.body = el("div", { className: "body" },
        ui.charts = el("div", { className: "charts" }, ui.now, ...charts),
        el("div", { className: "side" },
          el("div", { className: "chead" }, el("h3", {}, "Probes"), ui.cog = el("button", { className: "gear", ariaLabel: "Probe settings", title: "Probe settings", onclick: () => this._open(ui.setup) }, icon("cog"))),
          el("div", { className: "probes" }, ui.none.node, ...tiles, ui.idle))),
      foot), ...ui.dialogs);
    const again = open && ui.sheets.find((s) => s.title === open.title);
    if (again) {
      for (const d of again.sheet.querySelectorAll("details")) d.open = d.dataset.title === open.section;
      again.dialog.showModal();
      requestAnimationFrame(() => { again.sheet.scrollTop = open.top; });
      const input = name && ui.names.find((n) => n.p.id === name.id)?.input;
      if (input) { input.value = name.value; input.focus(); input.setSelectionRange(name.from, name.to); }
    }
    this._update();
  }

  /* A line at the top of the card. Its × turns off the setting that shows it. */
  _note(key, action, act) {
    const text = el("span"), bad = el("div", { className: "bad", hidden: true });
    const open = action && el("button", { className: "link", textContent: action, onclick: act });
    const close = key && el("button", { className: "gear", ariaLabel: "Don't show this warning", title: "Don't show this warning. It's under Alerts in Settings.", onclick: () => this._change({ [key]: false }, bad) }, icon("close"));
    return { node: el("div", { className: "note", hidden: true }, text, open, close, bad), text, bad, open, close };
  }

  _buildProbe(p) {
    const t = this._ui.probes[p.id] = { bad: el("div", { className: "bad", hidden: true }) };
    const alarm = (sw, target, triggered, label, extra, off = null) => {
      const text = el("small");
      const bell = el("button", { className: "bell", onclick: () => this._toggle(sw, t.bad) }, el("ha-icon"), el("span", {}, label, text));
      (t.alarms ??= []).push({ sw, target, triggered, bell, text });
      return [el("div", { className: "alarm" }, bell, extra, off),
        el("div", { className: "alarm" }, ...this._stepper(target, `${p.name} ${label.toLowerCase()} target`, t.bad))];
    };
    t.temp = el("span", { className: "temp" });
    const battery = this._battery(p);
    battery.addEventListener("click", (e) => { e.stopPropagation(); this._info(this._settings.probes[p.id].battery); });
    t.arrow = icon("arrow-right"); t.rate = el("span");
    t.status = el("span", { className: "rate" }, t.arrow, t.rate);
    t.looks = el("span");
    t.hint = el("div", { className: "hint", hidden: true }, t.looks, el("button", {
      className: "link", textContent: "Switch",
      onclick: () => this._call(p.dropout_alert, "select_option", { option: this._suggested(p) }),
    }));
    // Leaving a probe out also silences its alarms, so it takes a second tap
    t.off = el("button", { className: "off", ariaLabel: `Remove ${p.name}`, title: "Leave this probe out of the cook", onclick: () => {
      if (t.sure) { clearTimeout(t.sure); t.sure = null; this._call(p.in_use, "turn_off"); }
      else t.sure = setTimeout(() => { t.sure = null; this._update(); }, 4000);
      this._update();
    } }, icon("close"), el("span", {}, "Remove?"));
    const food = p.role === "meat";
    const info = () => this._info(p.temperature);
    t.tile = el("div", { className: "probe" },
      el("div", { className: "left" }, el("div", { className: "read" }, el("button", { ariaLabel: `History of ${p.name}`, onclick: info }, dot(p.color)),
        el("div", { className: "who" }, el("button", { className: "more", onclick: info }, el("span", { className: "name", textContent: p.name }), t.status, el("span", { className: "line" }, battery, t.temp)))), food ? null : el("div", { className: "extra" }, this._ambientPicker(p), t.zone = el("span", { className: "count", role: "timer", hidden: true }))),
      el("div", {},
        ...alarm(p.high_alarm, p.high_target, p.high_alarm_triggered, "High alarm", food ? this._presetPicker(p.high_target, `${p.name} preset`) : this._zoneButton(p, "high"), t.off),
        ...(!food && p.low_alarm && p.low_target ? alarm(p.low_alarm, p.low_target, p.low_alarm_triggered, "Low alarm", this._zoneButton(p, "low")) : [])),
      t.hint, t.bad);
    this._draggable(p, t);
    t.chip = el("button", { className: "chip", title: `Use ${p.name}`, onclick: () => this._call(p.in_use, "turn_on") }, dot(p.color), p.name);
    this._ui.idle.append(t.chip);
    return t.tile;
  }

  /* Tiles are placed with CSS, so moving one never interrupts what it's doing. */
  _sorted() {
    const order = this._order ?? this._setting("probe_order") ?? [], { probes } = this._ids;
    const place = (p) => { const i = order.indexOf(p.id); return i < 0 ? order.length + probes.indexOf(p) : i; };
    return [...probes].sort((a, b) => place(a) - place(b));
  }
  _place() { this._sorted().forEach((p, i) => { this._ui.probes[p.id].tile.style.order = i; }); }
  /* Drag with a mouse, or hold a finger on the tile first so that scrolling still works. */
  _draggable(p, t) {
    const { tile } = t;
    let press = null, held = false, over = null, moved = false;
    const begin = () => {
      const box = tile.getBoundingClientRect();
      held = moved = true; over = null;
      press.dx = press.x - box.left; press.dy = press.y - box.top;
      tile.setPointerCapture(press.id);
      tile.classList.add("drag");
      this._order = this._sorted().map((q) => q.id);
      press.was = this._order.join();
    };
    const follow = (x, y) => {
      tile.style.transform = "";
      const under = this._ids.probes.find((q) => {
        const other = this._ui.probes[q.id].tile, r = other.getBoundingClientRect();
        return q !== p && !other.hidden && x >= r.left && x <= r.right && y >= r.top && y <= r.bottom;
      });
      if (under && under !== over) { // once per visit, or tiles of different heights keep trading places
        const to = this._order.indexOf(under.id);
        this._order.splice(this._order.indexOf(p.id), 1);
        this._order.splice(to, 0, p.id);
        this._place();
      }
      over = under;
      const box = tile.getBoundingClientRect();
      tile.style.transform = `translate(${x - press.dx - box.left}px, ${y - press.dy - box.top}px)`;
    };
    const stop = async (keep) => {
      clearTimeout(press?.timer);
      const was = press?.was, dropped = held;
      press = null; held = false;
      if (!dropped) return;
      tile.classList.remove("drag");
      tile.style.transform = "";
      const order = this._order;
      if (keep && order.join() !== was) await this._change({ probe_order: order }, t.bad);
      if (this._order === order) this._order = null;
      this._place();
    };
    tile.addEventListener("pointerdown", (e) => {
      moved = false;
      if (e.button || press || e.target.closest("input, select, .step")) return;
      press = { id: e.pointerId, x: e.clientX, y: e.clientY, touch: e.pointerType !== "mouse" };
      if (press.touch) press.timer = setTimeout(begin, 350);
    });
    tile.addEventListener("pointermove", (e) => {
      if (press?.id !== e.pointerId) return;
      if (!held) {
        if (Math.hypot(e.clientX - press.x, e.clientY - press.y) < 8) return;
        if (press.touch) return void stop(false); // it's a scroll
        begin();
      }
      follow(e.clientX, e.clientY);
    });
    tile.addEventListener("pointerup", () => stop(true));
    tile.addEventListener("pointercancel", () => stop(false));
    tile.addEventListener("touchmove", (e) => { if (held) e.preventDefault(); }, { passive: false });
    tile.addEventListener("contextmenu", (e) => { if (press?.touch) e.preventDefault(); });
    tile.addEventListener("click", (e) => { if (moved) { e.stopPropagation(); e.preventDefault(); moved = false; } }, true);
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
      d.fixed = el("span"); // a ThermoWorks mode has its own time, which can't be changed
      d.custom = el("label", {}, d.input, d.fixed);
      this._ui.drops.push(d);
      return el("div", { className: "row pair" }, el("span", { className: "name", textContent: p.name }), d.select, d.custom);
    });
    const tip = el("div", { className: "tip", role: "note" },
      el("table", {}, el("tr", {}, ...["Mode", "Reports when temp is steady", "Alerts after", "Failed reports allowed"].map((h) => el("th", {}, h))),
        ...Object.values(MODES).map((m) => el("tr", {}, ...m.map((v) => el("td", {}, v))))),
      "Choose the mode that the probe is set to in the ThermoWorks app. A probe also reports sooner when its temperature changes. To allow failed reports, use Custom with a longer time. Only probes with an armed alarm alert.");
    return el("div", { className: "rows drop", hidden: !rows.length },
      el("div", { className: "row" }, "Alert when a probe stops reporting (when an alarm is set)", this._infoButton("dropout alerts", tip), tip), ...rows);
  }
  _infoButton(about, tip) {
    // Placed by hand over everything else, so that it never changes how far the page scrolls
    const show = (open) => {
      tip.classList.toggle("open", open);
      if (!open) return;
      const at = info.getBoundingClientRect(), row = info.parentNode.getBoundingClientRect(), { style } = tip;
      style.left = `${row.left}px`; style.width = `${Math.min(420, row.width)}px`;
      const height = tip.offsetHeight, below = at.bottom + 4;
      style.top = `${below + height <= innerHeight - 8 ? below : Math.max(8, at.top - 4 - height)}px`;
    };
    let over = false;
    const info = el("button", { className: "info", ariaLabel: `About ${about}`, onclick: () => show(over || !tip.classList.contains("open")) }, icon("information-outline"));
    info.addEventListener("pointerenter", (e) => { if (e.pointerType === "mouse") show(over = true); });
    info.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse") show(over = false); });
    info.addEventListener("blur", () => show(over));
    return info;
  }

  /* The gear. Every control saves at once, in the integration, so it applies on all devices. */
  _open(sheet) { this._update(); sheet.dialog.showModal(); }
  _sheet(title, ...kids) {
    const dialog = this._dialog(title, "", ...kids), one = { title, dialog, sheet: dialog.lastChild };
    this._ui.sheets.push(one);
    return one;
  }
  _section(title, image, ...kids) { return el("details", { name: "cook-manager-settings", "data-title": title }, el("summary", {}, icon(image), title), el("div", { className: "group" }, ...kids)); }
  _all(...keys) { return keys.map((k) => this._settingRow(k)); }
  _buildSettings() {
    const ui = this._ui;
    const all = (...keys) => this._all(...keys);
    const phones = this._ids.phones.map((id) => this._entityRow(id, [null, "Automations can turn this on and off too. To take a phone off or add a phone, use Configure, in Settings, Devices & services."]));
    const more = el("select", { ariaLabel: "Add a phone", onchange: () => {
      const service = more.value;
      more.value = "";
      if (service) this._save(this._hass.callWS({ type: "cook_manager/phone/add", service }), ui.more.bad);
    } });
    ui.more = { select: more, bad: el("div", { className: "bad", hidden: true }) };
    ui.more.node = el("div", { className: "set" }, el("span", { className: "label" }, "Add a phone"), el("div", { className: "value" }, more), ui.more.bad);
    ui.noPhones = el("p");
    const title = (text) => el("h4", {}, text);
    ui.settings = this._sheet("Settings",
      el("div", { className: "group" }, ...all("layout"), el("p", {}, "Each chart and the probes have their own settings, behind the cog above them.")),
      this._section("Alerts", "bell-outline",
        title("Phones that get alerts"), ...phones, ui.noPhones, ui.more.node,
        title("Temperature"), el("p", {}, LEVELS_HELP), ...all("alert_meat", "alert_ambient", "alert_almost_done", "almost_degrees", "raise_by", "alert_hot_no_alarm"),
        title("Reminders"), ...all("reminders", "reminder_every", "ambient_reminder_every"),
        title("Connection"), ...all("alert_probe_silent", "alert_gateway", "gateway_after", "alert_mode"),
        title("Battery"), ...all("alert_battery", "battery_low"),
        title("Cook"), ...all("alert_cook_ended", "alert_cook_resumed"),
        title("Sound"), ...all("critical_volume"),
        title("Warnings on this card"), ...all("warn_phones", "warn_polling")),
      this._section("Cooks starting and ending", "clock-outline", title("Starting"), ...all("auto_start", "start_armed", "start_meat_hot", "meat_hot", "start_ambient_hot", "ambient_hot"),
        title("Ending"), ...all("auto_end", "end_cold", "cold", "cold_for", "end_silent", "silent_end", "end_outage", "outage_end", "end_no_alarm", "no_alarm_end")),
      this._section("Demo probes", "flask-outline", this._row(["Show 5 demo probes", "Made-up probes with readings that go up and down, to try this card before you set up your own, or with more of them. Their alarms work, but they only alert phones if you turn that on behind the probes' cog. Arming one of their alarms starts a cook like any other. Turning this off removes them."],
        () => (this._settings?.demo_probes == null ? null : { what: "switch", value: this._settings.demo_probes }),
        (v, bad) => this._demo(v, bad)), el("p", { className: "stay" }, "They take a moment to load. This window may close while they do.")));
    ui.settings.sheet.querySelector("details").open = true;
  }
  _demo(on, bad) { return this._save(this._hass.callWS({ type: "cook_manager/demo_probes", on }), bad); }
  /* The cog above the probes. */
  _buildSetup(probes) {
    const ui = this._ui, ambient = probes.some((p) => p.role === "ambient");
    const title = (text) => el("h4", {}, text), all = (...keys) => this._all(...keys);
    ui.setup = this._sheet("Probes",
      el("div", { className: "group" }, title("Names"), ...probes.map((p) => this._nameRow(p)),
        el("p", {}, "Clear a name to get the first one back. To move a probe, drag its tile. On a touchscreen, hold it for a moment first.")),
      this._section("Type, color and alerts", "thermometer-probe", ...probes.flatMap((p) => [el("h4", {}, dot(p.color), p.name), this._probeRow(p, "role", ["meat", "ambient"]), this._probeRow(p, "color", Object.keys(COLORS)),
        this._entityRow(p.notifications, PROBE_TEXT.notifications), this._limitRow(p), this._probeRow(p, "limit_alert", LEVELS, "critical")])),
      this._section("Presets", "star", title("Food"), el("p", {}, PRESETS_HELP), ...this._ownPresets("presets", "Target"),
        ...(ambient ? [title("Ambient"), el("p", {}, AMBIENT_HELP), ...this._ownPresets("ambient_presets", "Temp"), ...all("ambient_margin")] : [])),
      this._section("Lost contact", "signal-off", this._buildDrops(probes)),
      this._section("Rate of rise", "trending-up", ...all("show_rate", "rate_per", "rate_window")),
      this._section("Display and targets", "tune", ...all("show_battery", "whole_degrees", "fine_steps", "max_target"), ...(ambient ? all("warning_zone") : [])));
  }
  /* A probe's battery. On its tile it may only show when it's low. */
  _battery(p, always = false) {
    const charge = el("span"), node = el("span", { className: "battery", hidden: true }, charge);
    this._ui.batteries.push({ p, always, charge, node });
    return node;
  }
  _updateBatteries() {
    const { hub } = this._ids, setup = this._settings?.probes ?? {};
    const any = Object.values(setup).some((one) => one.battery);
    for (const b of this._ui.batteries) {
      const { battery, wired } = setup[b.p.id] ?? {}, charge = num(this._state(battery));
      // Like the temperature, the level is only current while the probe, or the gateway it's wired to, reports
      const known = charge != null && this._on(wired && hub.gateway_connected || b.p.connected);
      const low = known && charge <= this._setting("battery_low");
      b.node.hidden = b.always ? !any : !battery || !low && !this._setting("show_battery");
      b.node.style.visibility = battery ? "" : "hidden"; // the names stay in line
      if (!battery) continue;
      setText(b.charge, known ? String(Math.round(charge)) : "?");
      b.node.style.setProperty("--level", `${known ? charge : 0}%`);
      b.node.classList.toggle("low", low);
      b.node.title = `${wired ? "Gateway battery" : "Battery"}: ${charge == null ? "unknown" : `${Math.round(charge)}%${known ? "" : " when last seen"}`}`;
    }
  }
  _nameRow(p) {
    const bad = el("div", { className: "bad", hidden: true });
    const input = el("input", { value: p.name, maxLength: 50, ariaLabel: `Name of ${p.name}`, enterKeyHint: "done", "data-probe": p.id });
    input.addEventListener("change", () => {
      const name = input.value.trim();
      if (name !== p.name) this._save(this._hass.callWS({ type: "cook_manager/probe/change", device_id: p.id, name }), bad);
    });
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") input.blur(); });
    this._ui.names.push({ p, input });
    return el("div", { className: "set named" }, dot(p.color), input, this._battery(p, true), bad);
  }
  /* Save, and show the reason if it isn't allowed. */
  async _save(work, bad) {
    bad.hidden = true;
    try { await work; return true; } catch (err) {
      bad.textContent = (err?.message ?? "That couldn't be saved").replace(/^Validation error: /, "");
      bad.hidden = false;
      this._update();
      return false;
    }
  }
  _change(changes, bad) { return this._save(this._hass.callWS({ type: "cook_manager/settings/change", changes }), bad); }

  /* One line: name, ⓘ, control. `now` returns what to show, or null if it isn't known. */
  _row([label, help], now, set) {
    const row = { now, help, label: el("span", { className: "label" }, label ?? ""), value: el("div", { className: "value" }), tip: el("div", { className: "tip", role: "note" }) };
    const bad = el("div", { className: "bad", hidden: true });
    row.set = (v) => set(v, bad);
    row.node = el("div", { className: "set" }, row.label, this._infoButton(label ?? "this phone", row.tip), row.tip, row.value, bad);
    this._ui.rows.push(row);
    return row.node;
  }
  _settingRow(key) {
    return this._row(TEXT[key], () => (key === "almost_degrees" && this._setting("alert_almost_done") === "off" || NEEDS[key]?.some((k) => this._setting(k) === false) ? null : this._settings?.settings[key]), (v, bad) => this._change({ [key]: v }, bad));
  }
  /* Near alarms needs a low and a high one, which only ambient probes have. */
  _ranges(role) { return ["fit", ...(role === "ambient" ? ["alarms"] : []), "fixed"]; }
  _chartSetting(role, key) { return this._setting(`${role}_chart_${key}`); }
  _chartDialog(role, name, probes) {
    const only = { margin: "alarms", low: "fixed", high: "fixed" };
    const rows = Object.keys(CHART_TEXT).map((key) => this._row(CHART_TEXT[key], () => {
      if (only[key] && this._chartSetting(role, "range") !== only[key]) return null;
      const s = this._settings?.settings[`${role}_chart_${key}`];
      return key === "range" && s ? { ...s, choices: this._ranges(role) } : s;
    }, (v, bad) => this._change({ [`${role}_chart_${key}`]: v }, bad)));
    const shared = Object.keys(CHARTS_TEXT).map((key) => this._row(CHARTS_TEXT[key],
      () => (key === "chart_line_every" && !this._setting("chart_lines") ? null : this._settings?.settings[key]), (v, bad) => this._change({ [key]: v }, bad)));
    const shown = probes.map((p) => {
      const node = this._row([p.name], () => {
        const value = this._on(p.in_use) ? this._settings?.probes[p.id]?.charted : null;
        return value == null ? null : { what: "switch", value };
      }, (v, bad) => this._save(this._hass.callWS({ type: "cook_manager/probe/change", device_id: p.id, charted: v }), bad));
      node.classList.add("bare");
      node.prepend(dot(p.color));
      return node;
    });
    return this._dialog(`${name} chart`, "small", el("h4", {}, "This chart"), ...rows, el("h5", {}, "Probes shown"), el("p", {}, CHARTED_HELP), ...shown, el("h4", {}, "Both charts"), ...shared);
  }
  _dialog(title, className, ...kids) {
    const dialog = el("dialog", { className, ariaLabel: title },
      el("div", { className: "bar" }, title, el("button", { className: "link", textContent: "Done", onclick: () => dialog.close() })),
      el("div", { className: "sheet" }, ...kids));
    if (!className.includes("plain")) this._searchable(dialog.lastChild);
    dialog.addEventListener("click", (e) => { if (e.target === dialog) dialog.close(); });
    dialog.lastChild.addEventListener("scroll", () => { for (const tip of dialog.querySelectorAll(".tip.open")) tip.classList.remove("open"); });
    this._ui.dialogs.push(dialog);
    return dialog;
  }
  /* A box at the top of a settings window. Only rows with every word, in their name, explanation,
     heading or section, are shown. Sections with any are open, and go back to how they were. */
  _searchable(sheet) {
    const input = el("input", { type: "search", placeholder: "Search settings", ariaLabel: "Search settings", enterKeyHint: "search" });
    const none = el("p", { className: "nothing", hidden: true }, "No settings found");
    const kids = [...sheet.children];
    sheet.prepend(el("div", { className: "search" }, icon("magnify"), input), none);
    let before = null; // the section that was open
    const text = (node) => [node.textContent, ...[...node.querySelectorAll("input")].map((i) => `${i.value} ${i.ariaLabel}`)].join(" ");
    const filter = () => {
      const words = input.value.toLowerCase().split(/\s+/).filter(Boolean), details = [...sheet.querySelectorAll("details")];
      if (!words.length && !before) return;
      before ??= { open: details.find((d) => d.open) };
      sheet.classList.toggle("searching", !!words.length);
      let found = 0;
      const look = (nodes, section) => {
        let heads = [], any = 0;
        for (const node of nodes) {
          node.classList.remove("miss");
          if (!words.length || node.classList.contains("search") || node === none) continue;
          if (/^H\d$/.test(node.tagName)) { heads = [...(node.tagName === "H5" ? heads.slice(0, 1) : []), node]; node.classList.add("miss"); continue; }
          if (node.tagName === "P" && !(node.className === "stay" && any)) { node.classList.add("miss"); continue; }
          const about = [section, ...heads.map((h) => h.textContent), text(node)].join(" ").toLowerCase();
          const hit = !node.hidden && node.textContent && words.every((w) => about.includes(w));
          node.classList.toggle("miss", !hit);
          if (hit) { any++; for (const h of heads) h.classList.remove("miss"); }
        }
        found += any;
        return any;
      };
      for (const d of details) {
        if (words.length) d.removeAttribute("name"); // so that several can be open
        const any = look([...d.lastChild.children], d.dataset.title);
        d.classList.toggle("miss", !!words.length && !any);
        d.open = words.length ? any > 0 : d === before.open;
        if (!words.length) d.setAttribute("name", "cook-manager-settings");
      }
      for (const g of kids) if (g.matches(".group")) look([...g.children], "");
      look(kids.filter((k) => !k.matches(".group, details")), "");
      none.hidden = !words.length || found > 0;
      if (!words.length) before = null;
    };
    input.addEventListener("input", () => { filter(); sheet.scrollTop = 0; });
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") input.blur(); });
    this._ui.searches.push(() => { if (input.value) filter(); });
  }
  /* What is kept with a probe's setup. */
  _probeRow(p, key, choices, usual) {
    return this._row(PROBE_TEXT[key], () => {
      const value = this._settings?.probes[p.id]?.[key];
      return value ? { value, default: usual, choices } : null;
    }, (v, bad) => this._save(this._hass.callWS({ type: "cook_manager/probe/change", device_id: p.id, [key]: v }), bad));
  }
  _limitRow(p) {
    return this._row(PROBE_TEXT.limit, () => {
      const one = this._settings?.probes[p.id];
      return one ? { what: "temperature", value: one.limit, empty: true, none: "None" } : null;
    }, (v, bad) => this._save(this._hass.callWS({ type: "cook_manager/probe/change", device_id: p.id, max_temperature: v }), bad));
  }
  /* How far before an ambient alarm its warning zone starts. */
  _zone(p, side) { return p.role === "ambient" && this._setting("warning_zone") !== false && num(this._state(p[`${side}_window`])) || 0; }
  /* How long until an alarm triggers, while the reading is in its warning zone. */
  _countdown() {
    clearTimeout(this._second);
    let any = false;
    for (const p of this._ids.probes) {
      const t = this._ui?.probes[p.id];
      if (!t?.zone) continue;
      const texts = ["high", "low"].map((side) => {
        const until = Date.parse(this._state(p[`${side}_alarm_triggered`])?.attributes.zone_until);
        if (!Number.isFinite(until) || !this._on(p.connected)) return null;
        const left = Math.max(0, Math.ceil((until - Date.now()) / 1000));
        return `In ${side} warning zone ${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`;
      }).filter(Boolean);
      t.zone.hidden = !texts.length;
      if (texts.length) { setText(t.zone, texts[0]); any = true; }
    }
    if (any && this.isConnected) this._second = setTimeout(() => this._countdown(), 1000);
  }
  _zoneRow(p, key) { return this._entityRow(p[key], PROBE_TEXT[key], () => this._setting("warning_zone") !== false); }
  /* Beside an ambient alarm: how wide its warning zone is. */
  _zoneButton(p, side) {
    if (!p[`${side}_window`]) return null;
    const size = el("b"), name = `${p.name} ${side} alarm`, text = el("p"), drawing = el("div", { className: "zones" });
    const dialog = this._dialog(`${p.name} warning zone`, "small plain", text, drawing, ...["window", "delay"].map((k) => this._zoneRow(p, `${side}_${k}`)));
    const button = el("button", { className: "zone", title: "Warning zone", onclick: () => { this._update(); dialog.showModal(); } }, size, "zone");
    this._ui.zones.push({ p, side, size, button, name, drawing, text });
    return button;
  }
  _updateZones() {
    for (const z of this._ui.zones) {
      const [target, zone] = ["target", "window"].map((k) => num(this._state(z.p[`${z.side}_${k}`])));
      z.button.hidden = target == null || zone == null || this._setting("warning_zone") === false;
      if (z.button.hidden) continue;
      const start = Math.round(z.side === "high" ? target - zone : target + zone);
      setText(z.size, `${Math.round(zone)}°`);
      z.button.ariaLabel = `${z.name} warning zone, starts at ${start}°`;
      setText(z.text, zone ? `The alert is immediate at ${Math.round(target)}°. The warning zone starts ${Math.round(zone)}° before that, at ${start}°.${num(this._state(z.p[`${z.side}_delay`])) ? " The wait in the zone prevents an immediate alarm when you open the door, for example." : ""} You can disable warning zones in settings.` : `There is no warning zone, so the only alert is at ${start}°.`);
      z.drawing.replaceChildren(...this._zones(z.p, z.side));
    }
  }
  /* A drawing of when an ambient alarm alerts, with this probe's own numbers. */
  _zones(p, side) {
    const [target, delay] = ["target", "delay"].map((k) => num(this._state(p[`${side}_${k}`])));
    if (target == null || delay == null) return [];
    const high = side === "high", zone = this._zone(p, side), start = target + (high ? -zone : zone);
    const show = (v) => `${Math.round(v)}°`;
    const bands = [
      ["now", "Immediate alert", `${show(target)} or ${high ? "above" : "below"}, the ${side} alarm's limit`],
      zone > 0 && ["soon", "Warning zone", `${show(Math.min(target, start))} to ${show(Math.max(target, start))}: alert ${delay ? `after ${delay} min in a row` : "right away"}`],
      ["fine", "No alert", `${high ? "Below" : "Above"} ${show(start)}`],
    ].filter(Boolean);
    return (high ? bands : bands.reverse()).map(([kind, name, when]) => el("div", { className: kind }, el("b", {}, name), when));
  }
  _entityRow(id, text, shown) {
    const isSwitch = id?.startsWith("switch.");
    return this._row(text, () => {
      const state = this._state(id);
      if (!state || state.state === "unavailable" || shown && !shown()) return null;
      const a = state.attributes;
      if (isSwitch) return { what: "switch", value: state.state === "on", label: text[0] ?? this._hass.entities[id]?.name ?? a.friendly_name };
      return { value: num(state), unit: a.unit_of_measurement };
    }, (v, bad) => this._save(isSwitch
      ? this._hass.callService("switch", v ? "turn_on" : "turn_off", { entity_id: id })
      : this._hass.callService("number", "set_value", { entity_id: id, value: v }), bad));
  }
  _degrees() { return this._hass.config?.unit_system?.temperature ?? "°"; }
  _unit(s) {
    return s.unit ?? { time: "min", temperature: this._degrees(), difference: this._degrees(), percent: "%" }[s.what] ?? "";
  }
  _usual(s) {
    if (s.default === undefined) return "";
    const unit = this._unit(s);
    return `Default: ${s.default == null ? "automatic" : s.what === "switch" ? (s.default ? "on" : "off") : s.choices ? CHOICES[s.default].toLowerCase() : `${s.default}${unit.length > 1 ? " " : ""}${unit}`}.`;
  }
  _updateRow(row) {
    const s = row.now();
    row.node.hidden = !s;
    if (!s) return;
    if (!row.control) {
      if (s.what === "switch") {
        row.control = el("button", { className: "switch", onclick: () => row.set(row.control.ariaChecked !== "true") });
        row.control.setAttribute("role", "switch");
      } else if (s.choices) {
        row.control = el("select", { onchange: () => row.set(row.control.value) }, ...s.choices.map((c) => el("option", { value: c }, CHOICES[c] ?? c[0].toUpperCase() + c.slice(1))));
      } else {
        row.control = el("input", { type: "number", inputMode: "decimal", step: "any", placeholder: s.none ?? (s.empty ? "Automatic" : "") });
        row.control.addEventListener("change", () => {
          const text = row.control.value;
          if (row.control.validity.badInput || (text === "" && !s.empty)) row.control.value = row.now()?.value ?? "";
          else row.set(text === "" ? null : Number(text));
        });
        row.control.addEventListener("keydown", (e) => { if (e.key === "Enter") row.control.blur(); });
      }
      row.value.append(row.control, ...(s.what === "switch" || s.choices ? [] : [el("span", {}, this._unit(s))]));
    }
    if (s.label) setText(row.label, s.label);
    row.control.ariaLabel = row.label.textContent;
    setText(row.tip, `${row.help} ${this._usual(s)}`.trim());
    if (s.what === "switch") row.control.ariaChecked = String(s.value);
    else if (this.shadowRoot.activeElement !== row.control) row.control.value = s.value ?? "";
  }

  /* A small list with an icon, in a chart's heading. */
  _quick(image, label, options, pick) {
    const names = Object.fromEntries(options), text = el("span");
    const select = el("select", { ariaLabel: label, title: label, onchange: () => pick(select.value) }, ...options.map(([value, name]) => el("option", { value, textContent: name })));
    return { node: el("label", { className: "quick" }, icon(image), text, select), show: (value) => { select.value = value; setText(text, names[value] ?? ""); } };
  }
  /* A list of cuts. Picking one sets the target, which arms the alarm. */
  _presetPicker(id, label) {
    return this._picker(label, "pick", "silverware-fork-knife", { key: "presets", most: () => this._state(id)?.attributes.max, pick: (t) => this._call(id, "set_value", { value: t }) });
  }
  /* Ambient temperatures. Picking one sets and arms the alarms on both sides of it. */
  _ambientPicker(p) {
    const margin = () => this._setting("ambient_margin") ?? 0;
    return this._picker(`${p.name} preset`, "step pick", "star", { key: "ambient_presets", margin, most: () => this._state(p.high_target)?.attributes.max - margin(),
      pick: async (t) => {
        const { bad } = this._ui.probes[p.id], high = t + margin(), low = t - margin();
        const moves = [[p.high_target, high], ...(p.low_target ? [[p.low_target, Math.max(low, this._state(p.low_target)?.attributes.min ?? 0)]] : [])];
        // The high alarm can't be below the low one, so on the way down the low one goes first
        if (high <= num(this._state(p.low_target))) moves.reverse();
        for (const [id, value] of moves) if (!await this._call(id, "set_value", { value }, bad)) return;
      } });
  }
  _picker(label, className, image, picker) {
    const node = picker.node = el("select", { className: "presets", ariaLabel: label });
    picker.whole = el("label", { className, title: "Presets" }, icon(image), node);
    node.addEventListener("change", () => {
      if (node.value !== "") picker.pick(Number(node.value));
      node.value = "";
    });
    this._ui.presets.push(picker);
    return picker.whole;
  }
  _updatePresets() {
    for (const picker of this._ui.presets) {
      const most = picker.most() || Infinity, title = picker.margin ? `Presets, alarms ${picker.margin()}° on either side` : "Presets";
      const groups = {};
      for (const p of [...(this._setting(picker.key) ?? []).map((o) => ({ ...o, group: "Yours" })), ...(this._settings?.presets[picker.key] ?? [])]) {
        if (p.temperature <= most) (groups[p.group] ??= []).push(p);
      }
      const shown = JSON.stringify([title, groups]);
      if (picker.shown === shown) continue;
      picker.shown = shown;
      picker.whole.hidden = !Object.keys(groups).length;
      picker.node.replaceChildren(el("option", { value: "" }, title), ...Object.entries(groups).map(([group, list]) =>
        el("optgroup", { label: group }, ...list.map((p) => el("option", { value: p.temperature }, `${p.name}, ${p.temperature}°`)))));
      picker.node.value = "";
    }
    for (const list of this._ui.own) {
      const own = this._setting(list.key) ?? [], shown = JSON.stringify(own);
      if (list.shown === shown) continue;
      list.shown = shown;
      list.node.replaceChildren(...own.map((p, i) => {
        const bad = el("div", { className: "bad", hidden: true });
        return el("div", { className: "set" }, el("span", { className: "label" }, `${p.name}, ${p.temperature} ${this._degrees()}`),
          el("button", { className: "link", textContent: "Remove", ariaLabel: `Remove ${p.name}`, onclick: () => this._change({ [list.key]: own.filter((_, j) => j !== i) }, bad) }), bad);
      }));
    }
  }
  /* The user's own presets in the gear, and a row to add one. */
  _ownPresets(key, placeholder) {
    const list = { key, node: el("div") };
    this._ui.own.push(list);
    const name = el("input", { placeholder: "Name", ariaLabel: "Preset name", maxLength: 50 });
    const temperature = el("input", { type: "number", inputMode: "decimal", step: "any", ariaLabel: "Preset temperature", placeholder });
    const bad = el("div", { className: "bad", hidden: true });
    for (const input of [name, temperature]) input.addEventListener("input", () => { bad.hidden = true; });
    const add = async () => {
      const missing = [name, temperature].find((input) => !input.value.trim());
      if (missing) {
        bad.textContent = missing === name ? "Enter a name" : "Enter a temperature";
        bad.hidden = false;
        return missing.focus();
      }
      const one = { name: name.value.trim(), temperature: Number(temperature.value) };
      if (await this._change({ [key]: [...(this._setting(key) ?? []), one] }, bad)) name.value = temperature.value = "";
    };
    return [list.node, el("div", { className: "set" }, el("div", { className: "value wide" }, name, temperature, el("button", { className: "link", textContent: "Add", onclick: add })), bad)];
  }
  _updatePhones() {
    const { more, noPhones } = this._ui, others = this._settings?.more_phones ?? [], key = JSON.stringify(others);
    more.node.hidden = !others.length;
    noPhones.hidden = this._ids.phones.length > 0;
    setText(noPhones, others.length ? "None yet, so nobody gets alerts." : "None yet, so nobody gets alerts. Set up the Home Assistant app on a phone and allow notifications, then add it here.");
    if (more.key === key) return;
    more.key = key;
    more.select.replaceChildren(el("option", { value: "" }, "Choose"), ...others.map((o) => el("option", { value: o.service }, o.name)));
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
    const picked = this._time;
    if (!this._on(this._ids.hub.cook_active)) return picked.idle ?? 120;
    return picked.cook === this._cook() ? picked.value ?? "cook" : "cook";
  }
  _clock(at) {
    const locale = this._hass.locale;
    const hour12 = locale?.time_format === "12" ? true : locale?.time_format === "24" ? false : undefined;
    return new Date(at).toLocaleTimeString(locale?.language, { hour: "numeric", minute: "2-digit", hour12 });
  }

  _lastSeen(p) {
    const at = Date.parse(this._state(p.connected)?.attributes.last_seen);
    if (!Number.isFinite(at)) return "Not reporting";
    const day = new Date(at).toDateString() === new Date().toDateString() ? ""
      : `${new Date(at).toLocaleDateString(this._hass.locale?.language, { month: "short", day: "numeric" })}, `;
    return `Last seen ${day}${this._clock(at)}`;
  }

  /* Minus, box, plus. Quick taps are added up and sent once. */
  _stepper(id, label, bad) {
    const s = { id, input: el("input", { className: "target", type: "number", inputMode: "numeric", ariaLabel: label }) };
    const send = (wait) => {
      clearTimeout(s.timer);
      s.timer = setTimeout(() => {
        s.timer = null;
        const v = parseFloat(s.input.value);
        const a = this._state(id)?.attributes ?? {};
        if (Number.isFinite(v) && v >= a.min && v <= a.max) this._call(id, "set_value", { value: v }, bad);
        else this._update();
      }, wait);
    };
    const step = (sign) => { const by = this._setting("fine_steps") ? 1 : 5, now = Math.round(parseFloat(s.input.value) || 0);
      s.input.value = (sign > 0 ? Math.floor(now / by) + 1 : Math.ceil(now / by) - 1) * by; send(600); };
    s.input.addEventListener("change", () => send(0));
    s.input.addEventListener("focus", () => s.input.select());
    // Enter also confirms a target that didn't change, which arms its alarm
    s.input.addEventListener("keydown", (e) => { if (e.key === "Enter") { send(0); s.input.blur(); } });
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
    const lost = hub.gateway_connected && this._state(hub.gateway_connected)?.state === "off";
    setText(ui.sub, active && start ? `Started ${this._clock(start)} · ${duration(Date.now() - start)}` : "Set a target or press Start cook");
    ui.gateway.node.hidden = !lost;
    // Only administrators can open device pages
    const device = this._hass.user?.is_admin && this._settings?.gateway_device;
    ui.gatewayLink.toggleAttribute("href", !!device);
    if (device) ui.gatewayLink.href = `/config/devices/device/${device}`;
    ui.none.node.hidden = probes.length > 0;
    setText(ui.none.text, "No probes yet. Add yours with Add probe, in Settings, Devices & services, Cook Manager. Or try this card with made-up ones, which take a moment to load.");
    ui.none.open.hidden = this._settings?.demo_probes == null;
    ui.change.hidden = !active || !start;
    if (!active) ui.edit.hidden = true;
    ui.undo.hidden = active || (this._state(hub.undo_end)?.state ?? "unavailable") === "unavailable";
    if (!active && this._sure) { clearTimeout(this._sure); this._sure = null; }
    setText(ui.main, !active ? "Start cook" : this._sure ? "Tap again to end" : "End cook");
    ui.main.classList.toggle("end", active); ui.main.classList.toggle("sure", !!this._sure);
    ui.gear.hidden = ui.cog.hidden = !this._settings;
    const { phones } = this._ids;
    const allOff = phones.length > 0 && phones.every((id) => this._state(id)?.state === "off");
    const muted = [["alert_meat", "food"], ["alert_ambient", "ambient"]].filter(([k]) => this._setting(k) === "off").map(([, name]) => name);
    ui.noPhone.node.hidden = this._setting("warn_phones") === false || phones.length > 0 && !allOff && !muted.length;
    setText(ui.noPhone.text, allOff ? "Every phone is turned off, so nobody gets alerts." : !phones.length ? "No phone is chosen, so nobody gets alerts."
      : `Alerts for ${muted.join(" and ")} alarms are off, so only this card shows them.`);
    ui.noPhone.open.hidden = ui.noPhone.close.hidden = !this._settings;
    const polling = this._settings?.polling;
    ui.polling.node.hidden = !polling || this._setting("warn_polling") === false;
    if (polling) {
      const every = polling.current < 120 ? `${polling.current} seconds` : `${Math.round(polling.current / 6) / 10} minutes`;
      setText(ui.polling.text, `ThermoWorks Cloud fetches readings every ${every} instead of ${polling.expected} seconds. ${polling.current > polling.expected
        ? "Alarms and lost contact alerts come late, and the charts are coarser." : "That can use up the 3,000 requests a day of ThermoWorks' free plan, and then readings stop until the next day."}`);
      setText(ui.polling.open, `Set to ${polling.expected} seconds`);
    }
    ui.notes.hidden = [...ui.notes.children].every((n) => n.hidden);
    const beside = this._setting("layout") === "beside";
    ui.swap.hidden = !this._settings;
    ui.swap.firstChild.setAttribute("icon", beside ? "mdi:view-split-horizontal" : "mdi:view-split-vertical");
    ui.swap.title = ui.swap.ariaLabel = beside ? "Put the charts above the probes" : "Put the charts beside the probes";
    for (const row of ui.rows) this._updateRow(row);
    this._updatePresets();
    this._updatePhones();
    this._updateZones();
    this._updateBatteries();
    for (const search of ui.searches) search();
    if (!this._order) this._place();
    ui.body.classList.toggle("beside", beside);
    const whole = this._setting("whole_degrees");
    for (const [role, c] of Object.entries(this._charts)) {
      c.range.node.hidden = c.cog.hidden = !this._settings;
      c.range.show(this._chartSetting(role, "range") ?? "fit");
      c.time.show(String(this._range()));
    }

    let idle = 0;
    for (const p of probes) {
      const t = ui.probes[p.id];
      const used = this._on(p.in_use);
      t.tile.hidden = t.now.hidden = !used; t.chip.hidden = used;
      if (!used) { idle++; continue; }
      const temp = num(this._state(p.temperature)), last = this._last(p.temperature);
      const fresh = this._on(p.connected);
      const shown = temp ?? last?.[1]; // silent probes show no number, so an old one is never taken for current
      const round = p.role === "meat" ? Math.floor(shown) : Math.round(shown), none = shown == null || !fresh;
      setText(t.temp, none ? "----" : `${whole ? round : shown.toFixed(1)}°`);
      setText(t.brief, none ? "--" : `${round}°`);
      t.tile.classList.toggle("old", !fresh);
      const rate = num(this._state(p.rate_of_rise));
      const perMinute = this._setting("rate_per") === "minute";
      const hourly = this._state(p.rate_of_rise)?.attributes.unit_of_measurement ?? "";
      const unit = perMinute ? hourly.replace("/h", "/min") : hourly;
      const hot = this._on(p.too_hot);
      t.status.classList.toggle("warn", hot || !fresh && shown != null);
      const moving = fresh && !hot && rate != null;
      t.status.hidden = fresh && !hot && this._setting("show_rate") === false;
      t.arrow.hidden = !moving;
      if (moving) {
        // Level points sideways. 1 °F a minute is 45° up, and it gets steeper from there
        const perMin = rate * (hourly.startsWith("°C") ? 1.8 : 1) / 60;
        t.arrow.style.transform = `rotate(${Math.abs(rate) < 1 ? 0 : -Math.round(Math.atan(perMin) * 180 / Math.PI)}deg)`;
      }
      setText(t.rate, hot ? "Max temperature exceeded" : !fresh ? (shown == null ? "No reading yet" : this._lastSeen(p))
        : rate == null ? "Rate: waiting…" : `${(perMinute ? rate / 60 : rate).toFixed(perMinute ? 1 : 0).replace(/^-(0(?:\.0)?)$/, "$1").replace("-", "−")} ${unit}`);
      t.off.classList.toggle("sure", !!t.sure);
      const looks = this._suggested(p);
      t.hint.hidden = !looks;
      if (looks) setText(t.looks, `Reports like ${MODES[looks][0]} mode`);
      const hit = hot || t.alarms.some((a) => this._on(a.triggered));
      t.tile.classList.toggle("hit", hit);
      t.now.classList.toggle("hit", hit); t.now.classList.toggle("old", !fresh);
      for (const a of t.alarms) {
        const on = this._on(a.sw), ringing = this._on(a.triggered);
        a.bell.ariaPressed = String(on);
        a.bell.firstChild.setAttribute("icon", ringing ? "mdi:bell-ring" : on ? "mdi:bell" : "mdi:bell-off-outline");
        a.bell.classList.toggle("ringing", ringing);
        const near = num(this._state(a.target)) - this._setting("almost_degrees");
        const soon = on && !ringing && fresh && p.role === "meat" && this._setting("alert_almost_done") !== "off" && temp >= near;
        a.bell.classList.toggle("soon", soon);
        setText(a.text, ringing ? "Triggered" : soon ? "Almost done!" : on ? "Armed" : "Disarmed");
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
      // Home Assistant may load the names of the options after this was first drawn
      const names = options.map((o) => (this._hass.formatEntityState?.(state, o) ?? o).replace("ThermoWorks ", "").replace(/ mode \(.*\)$/, ""));
      if (d.names !== names.join()) {
        d.names = names.join();
        d.select.replaceChildren(...options.map((value, i) => el("option", { value }, names[i])));
      }
      if (this.shadowRoot.activeElement !== d.select) d.select.value = state?.state;
      const custom = state?.state === "custom";
      d.input.hidden = !custom;
      setText(d.fixed, custom ? " min" : MODES[state?.state]?.[2] ?? "");
      const v = num(this._state(d.p.dropout_time));
      if (this.shadowRoot.activeElement !== d.input && v != null) d.input.value = v;
    }
    let first = true;
    for (const c of Object.values(this._charts)) {
      c.node.hidden = !c.probes.some((p) => this._on(p.in_use));
      c.time.node.hidden = c.node.hidden || !first;
      first &&= c.node.hidden;
    }
    ui.charts.classList.toggle("alone", Object.values(this._charts).filter((c) => !c.node.hidden).length === 1);
    ui.now.hidden = idle === probes.length;
    for (const { p, input } of ui.names) {
      input.placeholder = this._settings?.probes[p.id]?.first_name ?? "";
      if (this.shadowRoot.activeElement !== input) input.value = p.name;
    }
    this._countdown();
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
  /* Add what just arrived. A silent probe's old reading still stands in Home Assistant, but it isn't a new one. */
  _append(p) {
    const state = this._state(p.temperature), v = num(state), list = this._history[p.temperature], now = this._state(p.connected);
    if (!list) return;
    const spans = this._silent[p.temperature] ??= [], last = spans.at(-1), changed = Date.parse(now?.last_changed);
    if (now?.state === "off" && !(last?.[1] === Infinity)) spans.push([changed, Infinity]);
    if (now?.state === "on" && last?.[1] === Infinity) last[1] = changed;
    if (v == null || now?.state !== "on") return;
    const at = Date.parse(state.last_updated);
    if (!list.length || at > list.at(-1)[0]) list.push([at, v]);
  }
  /* The readings from a time on, each with whether the line starts anew there. */
  _points(p, from) {
    const spans = this._silent[p.temperature] ?? [], v = num(this._state(p.temperature));
    // After a restart Home Assistant gets the old reading of a silent probe again. The probe is only known to be silent a little later
    const all = (this._history[p.temperature] ?? []).filter(([t]) => t >= from && !spans.some(([a, b]) => t + 10000 >= a && t + 10000 < b && t > a - 10000));
    if (v != null && this._on(p.connected) && all.length) all.push([Date.now(), v]); // it's still that
    return all.map(([t, value], i) => [t, value, !i || t - all[i - 1][0] > OUTAGE || spans.some(([a]) => a > all[i - 1][0] && a <= t)]);
  }
  /* The reading at a time, or none if the chart has no line there. */
  _reading(points, at, near) {
    const i = points.findLastIndex(([t]) => t <= at), before = points[i], after = points[i + 1];
    if (before && after && !after[2]) return at - before[0] < after[0] - at ? before : after;
    return [before, after].filter((q) => q && Math.abs(q[0] - at) <= near).sort((a, b) => Math.abs(a[0] - at) - Math.abs(b[0] - at))[0];
  }
  async _load() {
    const probes = this._ids?.probes ?? [], ids = probes.map((p) => p.temperature);
    if (!ids.length || !this._hass) return;
    const turn = this._turn = (this._turn ?? 0) + 1;
    try {
      const result = await this._hass.callWS({
        type: "history/history_during_period", start_time: new Date(this._from()).toISOString(),
        entity_ids: [...ids, ...probes.map((p) => p.connected).filter(Boolean)], minimal_response: true, no_attributes: true, significant_changes_only: false,
      });
      if (turn !== this._turn) return; // a newer request is on its way
      const at = (one) => (one.lu ?? one.lc) * 1000;
      for (const p of probes) {
        this._history[p.temperature] = (result[p.temperature] ?? []).map((one) => [at(one), parseFloat(one.s)]).filter(([, v]) => Number.isFinite(v));
        const spans = this._silent[p.temperature] = [];
        for (const one of result[p.connected] ?? []) {
          const open = spans.at(-1)?.[1] === Infinity;
          if (one.s === "off" && !open) spans.push([at(one), Infinity]);
          else if (one.s === "on" && open) spans.at(-1)[1] = at(one);
        }
        this._append(p);
      }
      this._update();
    } catch (err) { console.warn("Cook Manager card: no history", err); }
  }

  /* Charts */
  /* A spacing that was asked for, or a multiple of it, round if possible, that isn't too close together. */
  _spaced(every, least) {
    if (every >= least) return every;
    return [5, 10, 15, 20, 30, 50, 60, 100, 120, 180, 240, 360, 720, 1440].find((n) => n >= least && n % every === 0) ?? every * Math.ceil(least / every);
  }
  _elapsed(ms) {
    const m = Math.round(Math.abs(ms) / 60000), sign = ms < 0 && m ? "−" : "";
    return sign + (m < 60 ? `${m} min` : m % 60 ? `${Math.floor(m / 60)}:${String(m % 60).padStart(2, "0")} h` : `${m / 60} h`);
  }
  _draw(only) {
    if (!this._ui || !this._hass) return;
    for (const [role, c] of Object.entries(this._charts)) if (!only || only === role) this._drawOne(c, role);
  }
  _drawOne(c, role) {
    const W = c.plot.clientWidth, H = c.plot.clientHeight;
    if (!W || !H) return;
    const from = this._from(), to = Date.now();
    const L = 36, R = 8, T = 8, B = 22;
    const used = c.probes.filter((p) => this._on(p.in_use)), seen = used.filter((p) => this._settings?.probes[p.id]?.charted !== false);
    const lines = seen.map((p) => ({
      p,
      points: this._points(p, from),
      // An ambient warning zone runs from its start to the limit. Food has none
      targets: [["high", 1], ["low", -1]].filter(([side]) => this._on(p[`${side}_alarm`]) && num(this._state(p[`${side}_target`])) != null)
        .map(([side, way]) => { const limit = num(this._state(p[`${side}_target`])); return { limit, way, start: limit - way * this._zone(p, side) }; }),
    }));
    const values = lines.flatMap((l) => l.points.map(([, v]) => v)), alarms = lines.flatMap((l) => l.targets);
    const range = this._chartSetting(role, "range") ?? "fit", limits = alarms.flatMap((a) => [a.limit, a.start]);
    // Without any readings the chart still shows the alarms, or where they would be
    const targets = values.length || limits.length ? limits
      : seen.flatMap((p) => [p.high_target, p.low_target]).map((id) => num(this._state(id))).filter((v) => v != null);
    const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Temperature chart" });
    c.plot.replaceChildren(root);
    if (!values.length && !targets.length) {
      c.note.replaceChildren();
      root.append(svg("text", { x: W / 2, y: H / 2, "text-anchor": "middle" }, seen.length || !used.length ? "No readings in this time" : "Every probe is hidden in this chart"));
      return;
    }
    let lo = Math.min(...values, ...targets) - 5, hi = Math.max(...values.map((v) => v + 5), ...targets.map((v) => v + 15));
    let low = null, high = null;
    if (range === "fixed") [low, high] = ["low", "high"].map((k) => this._chartSetting(role, k));
    else if (range === "alarms") {
      const margin = this._chartSetting(role, "margin"), limits = (way) => alarms.filter((a) => a.way === way).map((a) => a.limit);
      const [lows, highs] = [limits(-1), limits(1)];
      if (lows.length) low = Math.min(...lows) - margin;
      if (highs.length) high = Math.max(...highs) + margin;
      if (low >= high && low != null && high != null) low = high = null; // the alarms are crossed
    }
    if (low != null || high != null) {
      lo = low ?? Math.min(lo, high - 20); hi = high ?? Math.max(hi, low + 20);
    } else if (hi - lo < 20) { const mid = (hi + lo) / 2; lo = mid - 10; hi = mid + 10; }
    const x = (t) => L + (t - from) / (to - from) * (W - L - R), y = (v) => T + (hi - v) / (hi - lo) * (H - T - B);

    const step = this._spaced(this._chartSetting(role, "step") ?? [5, 10, 20, 25, 50, 100, 200, 500].find((s) => (hi - lo) / s <= H / 45) ?? 500, (hi - lo) / (H / 16));
    for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) {
      root.append(svg("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: "var(--divider-color)" }),
        svg("text", { x: L - 6, y: y(v) + 4, "text-anchor": "end" }, Math.round(v * 10) / 10));
    }
    const began = this._setting("chart_time") === "elapsed" && this._on(this._ids.hub.cook_active) ? this._start() : null;
    const clock = (t) => (began ? this._elapsed(t - began) : this._clock(t));
    const minutes = (to - from) / 60000, perPixel = minutes / (W - L - R);
    const mins = this._spaced(this._setting("chart_time_every") ?? [1, 2, 5, 10, 15, 30, 60, 120, 180, 240, 360].find((m) => minutes / m <= W / 85) ?? 720, 62 * perPixel);
    const midnight = new Date(from); midnight.setHours(0, 0, 0, 0);
    const times = (every) => { // counted from the start of the cook, or from midnight
      const base = began || midnight.getTime(), ms = every * 60000, all = [];
      for (let t = base + Math.ceil((from - base) / ms) * ms; t <= to; t += ms) all.push(t);
      return all;
    };
    if (this._setting("chart_lines")) {
      const every = this._setting("chart_line_every");
      for (const t of times(every ? this._spaced(every, 5 * perPixel) : mins)) root.append(svg("line", { x1: x(t), x2: x(t), y1: T, y2: H - B, stroke: "var(--divider-color)" }));
    }
    for (const t of times(mins)) {
      if (x(t) < L + (began ? 0 : 24) || x(t) > W - R - 24) continue;
      root.append(svg("text", { x: x(t), y: H - 4, "text-anchor": "middle" }, clock(t)));
    }
    // With a fixed range, lines can run off the chart
    const clip = svg("clipPath", { id: `${role}-plot` }), inside = svg("g", { "clip-path": `url(#${role}-plot)` });
    clip.append(svg("rect", { x: 0, y: T - 2, width: W, height: H - T - B + 4 }));
    root.append(clip, inside);
    for (const { p, targets: own } of lines) for (const { limit, start } of own) {
      if (limit !== start) inside.append(svg("rect", { x: L, width: W - L - R, y: y(Math.max(limit, start)), height: Math.abs(y(limit) - y(start)), style: `fill:${p.color}`, "fill-opacity": .18 }));
    }
    // Targets that fall on the same spot share one line, whose dashes take turns
    const dashes = lines.flatMap(({ p, targets: own }) => own.map((a) => ({ color: p.color, at: y(a.limit) }))).sort((a, b) => a.at - b.at);
    while (dashes.length) {
      const same = dashes.splice(0, dashes.findIndex((d) => d.at - dashes[0].at > 1.5) >>> 0);
      same.forEach((d, i) => {
        inside.append(svg("line", {
          x1: L, x2: W - R, y1: same[0].at, y2: same[0].at, style: `stroke:${d.color}`, "stroke-width": 1.5,
          "stroke-dasharray": `6 ${same.length * 11 - 6}`, "stroke-dashoffset": -11 * i,
        }));
      });
    }
    for (const { p, points } of lines) {
      let d = "", px = -9, cut = false;
      points.forEach(([t, v, anew], i) => {
        cut ||= anew;
        if (!anew && i < points.length - 1 && !points[i + 1][2] && x(t) - px < 1) return;
        const spot = `${x(t).toFixed(1)} ${y(v).toFixed(1)}`;
        d += cut ? `M${spot}L${spot}` : `L${spot}`; // a reading on its own is a dot
        px = x(t); cut = false;
      });
      if (d) inside.append(svg("path", { d, fill: "none", style: `stroke:${p.color}`, "stroke-width": 2.5, "stroke-linejoin": "round", "stroke-linecap": "round" }));
    }
    if (!values.length) root.append(svg("text", { x: L + (W - L - R) / 2, y: T + (H - T - B) / 2 + 4, "text-anchor": "middle" }, "No readings in this time"));
    const note = [];
    if (c.hover != null && c.hover >= L && c.hover <= W - R) {
      const perMs = (to - from) / (W - L - R), at = from + (c.hover - L) * perMs;
      root.append(svg("line", { x1: c.hover, x2: c.hover, y1: T, y2: H - B, stroke: "var(--secondary-text-color)" }));
      note.push(el("span", {}, clock(at)));
      for (const { p, points } of lines) {
        const reading = this._reading(points, at, 6 * perMs);
        if (!reading) continue;
        note.push(el("span", {}, dot(p.color), `${p.name} ${reading[1].toFixed(0)}°`));
        inside.append(svg("circle", { cx: x(reading[0]), cy: y(reading[1]), r: 4.5, style: `fill:${p.color}` }));
      }
      if (note.length === 1) note.push(el("span", {}, "No readings"));
    }
    c.note.replaceChildren(...note);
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

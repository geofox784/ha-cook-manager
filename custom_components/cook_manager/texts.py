"""Names and explanations of the settings. No Home Assistant imports.

The card shows these beside each setting, and the entities have the explanations as an attribute.
So they have to make sense in both places.
"""

from __future__ import annotations

# The settings in settings.py
SETTINGS: dict[str, tuple[str, str]] = {
    "alert_meat": (
        "Food reaches its target",
        "Also covers its reminders. Off means that only the card and Home Assistant show "
        "it.",
    ),
    "alert_ambient": (
        "Ambient temp too high or too low",
        "The high and low alarms of ambient probes, and their reminders. Off means that "
        "only the card and Home Assistant show them.",
    ),
    "alert_almost_done": (
        "Almost done alert",
        "Comes a few degrees before a food probe's target. Choose Off if you don't want "
        "it.",
    ),
    "almost_degrees": (
        "Almost done alert, before target",
        "How far before a food probe's target the almost done alert comes.",
    ),
    "alert_hot_no_alarm": (
        "Probe warming up with no alarm set",
        "Comes when a food probe with no armed alarm gets warm, and offers to set one.",
    ),
    "reminders": (
        "Alarm triggered reminders",
        "Repeats the alert of a triggered alarm until you deal with it. This covers food "
        "and ambient alarms.",
    ),
    "reminder_every": (
        "Food reminders, every",
        "The time between reminders about food that reached its target.",
    ),
    "ambient_reminder_every": (
        "Ambient reminders, every",
        "The time between reminders while the ambient temp is out of range. They stop "
        "when it's back in range.",
    ),
    "raise_by": (
        "Notification raise button",
        "How much the raise button on a food notification adds to the target.",
    ),
    "warm_at": (
        "Probe counts as warming up at",
        "Above this temperature, a food probe with no armed alarm gets the alert about "
        "warming up. It comes again only after the probe has cooled down.",
    ),
    "alert_probe_silent": (
        "Probe stopped reporting",
        "Only for probes with an armed alarm. Lost contact, in probe settings, sets how "
        "long a probe may be silent.",
    ),
    "alert_gateway": (
        "Gateway lost",
        "Also covers all probes going silent at once. Alarms can't sound until contact is "
        "back.",
    ),
    "alert_mode": (
        "Probe seems to be in another mode",
        "Sent when a probe's reports don't fit its dropout setting. The card shows it "
        "too.",
    ),
    "alert_battery": (
        "Low battery",
        "Sent once when the battery of a probe or the gateway gets low, and again only "
        "after it was charged.",
    ),
    "battery_low": (
        "Battery is low at",
        "From here down you get the alert, and a red battery appears on the probe's tile.",
    ),
    "alert_cook_ended": (
        "Cook automatically ended",
        "Sent when a cook ends by itself, or when you end it from one alert while other "
        "alarms are armed. Turning this off doesn't stop cooks from ending. The card also "
        "has Undo.",
    ),
    "alert_cook_resumed": (
        "Cook came back",
        "Sent when a cook ended because its probes went silent, and one returns still "
        "hot.",
    ),
    "critical_volume": (
        "Critical volume on iPhone",
        "How loud critical alerts are. Android uses the phone's own alarm volume.",
    ),
    "warn_phones": (
        "Warn when nobody gets alerts",
        "A line at the top of the card when no phone is chosen, every phone is turned "
        "off, or food or ambient alarms are set to Off. Its × turns this off.",
    ),
    "warn_polling": (
        "Warn about the polling interval",
        "A line at the top of the card when ThermoWorks Cloud isn't set to fetch readings "
        "every 30 seconds. Its × turns this off.",
    ),
    "gateway_after": (
        "Gateway alert after",
        "How long the gateway may be silent. Automatic works it out from how often your "
        "gateway reports. A longer time also holds back alerts about its probes, because "
        "their silence can't be told apart from the gateway's.",
    ),
    "auto_start": (
        "Start cooks automatically",
        "If this is off, only Start cook starts one. Alarms work either way.",
    ),
    "start_armed": (
        "Start when an alarm is armed",
        "Arming any alarm starts a cook: with its bell, a new target, a preset or Apply.",
    ),
    "start_meat_hot": (
        "Start when food gets hot",
        "Starts a cook when a food probe with an armed alarm gets as hot as cooking food.",
    ),
    "meat_hot": (
        "Food counts as cooking at",
        "Starts a cook if a food probe with an armed alarm goes above this temperature.",
    ),
    "start_ambient_hot": (
        "Start when the ambient temp gets hot",
        "Starts a cook when an ambient probe gets as hot as a cook.",
    ),
    "ambient_hot": (
        "Ambient temp counts as cooking at",
        "Starts a cook if an ambient probe goes above this temperature. Keep it above "
        "what the probe reaches just by sitting in the sun.",
    ),
    "auto_end": (
        "End cooks automatically",
        "A cook that ends disarms every alarm. If this is off, only you can end one.",
    ),
    "end_cold": (
        "End when the probes cool down",
        "For probes that still report. Every food probe that got hot has to be cool, or "
        "silent, for the cook to end. Ambient probes only count when no food probe is in "
        "use.",
    ),
    "cold": (
        "All probes cooled down below",
        "How cool every probe has to be.",
    ),
    "cold_for": (
        "All probes cooled down for",
        "How long they have to stay that cool. Choose longer if you rinse a probe and use "
        "it again.",
    ),
    "end_silent": (
        "End when the probes go silent",
        "For probes that were docked or switched off. They stop reporting, often while "
        "their last reading is still hot, so cooling down can't tell. The gateway has to "
        "be reporting.",
    ),
    "silent_end": (
        "All probes silent for",
        "Choose longer if you dock probes partway through a cook.",
    ),
    "end_outage": (
        "End when the gateway goes silent",
        "For an internet or power outage. The cook goes on for as long as any probe still "
        "reports. Without a gateway, this goes by the probes.",
    ),
    "outage_end": (
        "Gateway silent for",
        "The cook may well still be going during an outage, so this is longer than for "
        "silent probes.",
    ),
    "end_no_alarm": (
        "End when all alarms are disarmed",
        "Only if an alarm was armed during the cook.",
    ),
    "no_alarm_end": (
        "All alarms disarmed for",
        "Counts from when the last alarm of any kind is disarmed. Choose longer if you "
        "disarm one well before arming the next.",
    ),
    "rate_window": (
        "Rate of rise averages over",
        "Short follows burgers and steak quickly. Long is steadier for brisket. Almost "
        "half of this time is needed before anything displays. Until then the probe says "
        "that it's waiting.",
    ),
    "show_rate": (
        "Show rate of rise",
        "The arrow and number under each probe's name.",
    ),
    "rate_per": (
        "Rate of rise per",
        "What the card shows. Home Assistant has a sensor for each: Rate of rise per "
        "hour, and Rate of rise per minute.",
    ),
    "fine_steps": (
        "1° steps for − and +",
        "One tap of the − or + beside a target goes to the next multiple of 5°. Turn this "
        "on to change targets by 1° instead. You can type any target either way.",
    ),
    "max_target": (
        "Highest target",
        "The most you can enter as a target. Raise it for a pizza oven.",
    ),
    "show_battery": (
        "Always show battery level",
        "Off: the battery only appears beside the temperature when it's low. The low "
        "battery alert has the level that counts as low.",
    ),
    "whole_degrees": (
        "Whole degrees",
        "Shows 201° instead of 201.3°. A food probe shows its target only once it has "
        "really reached it, so 202.9° is still 202°.",
    ),
    "layout": (
        "Charts on a wide screen",
        "To the right of the probes, which are then stacked on the left, or above them. "
        "Phones always have the charts above.",
    ),
    "ambient_margin": (
        "Alarms on each side, by",
        "For all ambient presets, yours and the built-in ones. A preset sets the high "
        "alarm this far above its temperature and the low alarm this far below it. The "
        "warning zone is the last part before each alarm.",
    ),
    "warning_zone": (
        "Ambient temp warning zones",
        "Also alerts when the ambient temp stays close to a limit for a few minutes. If "
        "this is off, an ambient alarm only triggers at its limit. Each ambient alarm has "
        "its own zone, behind the button next to it on the card.",
    ),
    "chart_time": (
        "Show time as",
        "Clock time, or the time since the cook started. Without a cook the charts show "
        "clock time.",
    ),
    "chart_time_every": (
        "Times along the bottom, every",
        "Automatic, when this is empty, fits the width. If they would overlap, some are left out.",
    ),
    "chart_lines": (
        "Vertical lines",
        "Lines that mark the time.",
    ),
    "chart_line_every": (
        "Vertical lines, every",
        "Automatic, when this is empty, draws one at each time along the bottom.",
    ),
}
# Each chart has its own of these, such as meat_chart_range
CHART: dict[str, tuple[str, str]] = {
    "range": (
        "Temperatures shown",
        "Fit all shows every reading and alarm. Near alarms goes from just below the low "
        "alarm to just above the high one. Fixed range is what you enter.",
    ),
    "margin": (
        "Past the alarms by",
        "How far below the low alarm and above the high one the chart goes. Without an "
        "armed alarm on one side, that side fits the readings.",
    ),
    "low": (
        "From",
        "Automatic, when this is empty, fits the readings and alarms on this side.",
    ),
    "high": (
        "To",
        "Automatic, when this is empty, fits the readings and alarms on this side.",
    ),
    "step": (
        "Temperature lines, every",
        "Automatic, when this is empty, fits the chart's height.",
    ),
}
# What each probe has of its own
PROBE: dict[str, tuple[str, str]] = {
    "role": (
        "Measures",
        "Food probes have a target. Ambient probes measure the air around the food, and "
        "have a high and a low alarm. Check the probe's targets after changing this.",
    ),
    "color": (
        "Color",
        "The probe's color on the card and in the charts.",
    ),
    "notifications": (
        "All alerts about this probe",
        "Off stops every alert about this probe on all phones: its alarms and reminders, "
        "almost done, warming up with no alarm, max temperature exceeded, stopped "
        "reporting and another mode. The card still shows them. For example, turn it off "
        "for a spare probe that you only use to check the fridge or a water pan, while "
        "the other probes still alert you.",
    ),
    "limit": (
        "Max device temperature",
        "The highest temperature that doesn't damage the probe. Without one, you get no "
        "warning about it.",
    ),
    "limit_alert": (
        "Max temperature exceeded",
        "Sent once when the probe reaches its max device temperature, so it needs one. "
        "It's separate from its high and low alarms, whose alerts are set for all probes "
        "together.",
    ),
    "high_window": (
        "High alarm: zone starts before it by",
        "How far below the high alarm the warning zone starts.",
    ),
    "high_delay": (
        "High alarm: alert in the zone after",
        "How long in a row it can be in the warning zone before an alert.",
    ),
    "low_window": (
        "Low alarm: zone starts before it by",
        "How far above the low alarm the warning zone starts.",
    ),
    "low_delay": (
        "Low alarm: alert in the zone after",
        "How long in a row it can be in the warning zone before an alert. It lets you "
        "open the lid.",
    ),
    "in_use": (
        "In use",
        "Off leaves the probe out of the cook: it's hidden on the card, and its alarms "
        "and alerts stop. Its targets are kept.",
    ),
    "high_alarm": (
        "High alarm",
        "Whether the high alarm is armed. It goes off when the reading rises to the high "
        "alarm's temperature.",
    ),
    "high_target": (
        "High alarm temperature",
        "The temperature that the high alarm goes off at, also called its target. Changing "
        "it arms the alarm.",
    ),
    "low_alarm": (
        "Low alarm",
        "Whether the low alarm is armed. It goes off when the reading falls to the low "
        "alarm's temperature, once it has been above the warning zone.",
    ),
    "low_target": (
        "Low alarm temperature",
        "The temperature that the low alarm goes off at, also called its target. Changing "
        "it arms the alarm.",
    ),
    "charted": (
        "Show in chart",
        "Off takes the probe's line and its alarms' lines out of the chart on the card. "
        "Its alarms still work.",
    ),
    "dropout_alert": (
        "Dropout alert",
        "Sets how long the probe may be silent before you're told. Choose the mode that the "
        "probe is set to in the ThermoWorks app, or Custom for your own time. Only probes "
        "with an armed alarm alert.",
    ),
    "dropout_time": (
        "Custom dropout time",
        "How long the probe may be silent when its dropout alert is Custom. Changing this "
        "also chooses Custom.",
    ),
}
# Other entities for all probes
HUB: dict[str, tuple[str, str]] = {
    "critical_alerts": (
        "Critical food and ambient alarms",
        "Makes the alerts of food and ambient alarms Critical, which sound even when the "
        "phone is silenced or in Do Not Disturb. Off makes them Regular again.",
    ),
    "master_target": (
        "Master target",
        "The temperature that Apply to all sets on every food probe. Nothing changes "
        "until you press that.",
    ),
    "phone": (
        "Alerts to this phone",
        "Whether this phone gets alerts. To take a phone off the list, use Configure on "
        "the Cook Manager page.",
    ),
}


def explanation(key: str) -> str:
    """Return what the setting called `key` does."""
    for role in ("meat", "ambient"):
        if key.startswith(start := f"{role}_chart_"):
            return CHART[key.removeprefix(start)][1]
    return next(texts[key][1] for texts in (SETTINGS, PROBE, HUB) if key in texts)


def describe() -> dict[str, dict[str, tuple[str, str]]]:
    """Return the texts that the card uses."""
    return {"settings": SETTINGS, "chart": CHART, "probe": PROBE}

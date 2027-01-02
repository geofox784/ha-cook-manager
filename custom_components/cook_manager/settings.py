# ruff: noqa: RUF009 (the calls in the dataclass all return dataclasses.field)
"""Settings that apply to the whole of Cook Manager. No Home Assistant imports.

This is the one list of them: what they are saved as, their defaults and what is allowed. The
card's gear shows them all, and `www/cook-manager-card.js` has their names and explanations.
Temperatures are saved in Fahrenheit and times in seconds. "Shown" values are in the user's own
unit, and in minutes.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields, replace
from enum import StrEnum
from typing import Any


class Level(StrEnum):
    """How an alert reaches phones."""

    OFF = "off"
    REGULAR = "regular"  # follows the phone's own sound settings
    CRITICAL = "critical"  # sounds even when the phone is silenced


class Per(StrEnum):
    """How the card shows the rate of rise. There is a sensor for each."""

    HOUR = "hour"
    MINUTE = "minute"


class Range(StrEnum):
    """Which temperatures a chart shows."""

    FIT = "fit"  # the readings and the alarms
    ALARMS = "alarms"  # from a little below the low alarm to a little above the high one
    FIXED = "fixed"


class TimeAs(StrEnum):
    """How the charts show time."""

    CLOCK = "clock"
    ELAPSED = "elapsed"  # since the cook started


class Layout(StrEnum):
    """Where the charts go on a wide screen."""

    ABOVE = "above"
    BESIDE = "beside"


class What(StrEnum):
    """What a setting's number means."""

    SWITCH = "switch"
    CHOICE = "choice"
    TIME = "time"
    TEMPERATURE = "temperature"
    DIFFERENCE = "difference"  # a number of degrees, converted between units
    PERCENT = "percent"
    PRESETS = "presets"
    ORDER = "order"  # the probes' device ids


@dataclass(frozen=True)
class Rule:
    """What a setting may be. Limits are as shown in °F or minutes."""

    what: What
    low: float = 0
    high: float = 0
    step: float = 1
    choices: type[StrEnum] | None = None
    empty: bool = False  # it can be left empty, for automatic


def _setting(default: Any, *args: Any, **kwargs: Any) -> Any:
    return field(default=default, metadata={"rule": Rule(*args, **kwargs)})


def _alert() -> Any:
    return _setting(Level.REGULAR, What.CHOICE, choices=Level)


def _range() -> Any:
    return _setting(Range.FIT, What.CHOICE, choices=Range)


def _limit() -> Any:
    return _setting(None, What.TEMPERATURE, -50, 1200, empty=True)


def _margin() -> Any:
    return _setting(10.0, What.DIFFERENCE, 0, 200)


def _every(what: What, high: float) -> Any:
    return _setting(None, what, 1, high, empty=True)


@dataclass
class Settings:
    """Everything that can be changed from the card's gear, except each probe's own settings."""

    alert_meat: Level = _alert()
    alert_ambient: Level = _alert()
    alert_almost_done: Level = _alert()
    alert_hot_no_alarm: Level = _alert()
    warm_at: float = _setting(100.0, What.TEMPERATURE, 50, 300)  # with no alarm set
    alert_probe_silent: Level = _alert()
    alert_gateway: Level = _alert()
    alert_cook_ended: Level = _alert()
    alert_cook_resumed: Level = _alert()
    alert_mode: Level = _alert()
    alert_battery: Level = _alert()
    battery_low: float = _setting(20.0, What.PERCENT, 5, 90)
    critical_volume: float = _setting(100.0, What.PERCENT, 10, 100, 5)

    almost_degrees: float = _setting(10.0, What.DIFFERENCE, 1, 100)
    raise_by: float = _setting(5.0, What.DIFFERENCE, 1, 50)
    warning_zone: bool = _setting(True, What.SWITCH)  # of ambient alarms
    reminders: bool = _setting(True, What.SWITCH)
    reminder_every: float = _setting(300.0, What.TIME, 1, 120)
    ambient_reminder_every: float = _setting(300.0, What.TIME, 1, 120)
    warn_phones: bool = _setting(True, What.SWITCH)  # on the card, when nobody gets alerts
    warn_polling: bool = _setting(True, What.SWITCH)  # on the card
    gateway_after: float | None = _setting(None, What.TIME, 1, 120, empty=True)

    auto_start: bool = _setting(True, What.SWITCH)
    start_armed: bool = _setting(True, What.SWITCH)
    start_meat_hot: bool = _setting(True, What.SWITCH)
    meat_hot: float = _setting(100.0, What.TEMPERATURE, 50, 300)
    start_ambient_hot: bool = _setting(True, What.SWITCH)
    ambient_hot: float = _setting(120.0, What.TEMPERATURE, 50, 500)
    auto_end: bool = _setting(True, What.SWITCH)
    end_cold: bool = _setting(True, What.SWITCH)
    cold: float = _setting(80.0, What.TEMPERATURE, 32, 250)
    cold_for: float = _setting(300.0, What.TIME, 1, 240)
    end_silent: bool = _setting(True, What.SWITCH)
    silent_end: float = _setting(1800.0, What.TIME, 5, 720)
    end_outage: bool = _setting(True, What.SWITCH)
    outage_end: float = _setting(7200.0, What.TIME, 30, 2880)
    end_no_alarm: bool = _setting(True, What.SWITCH)
    no_alarm_end: float = _setting(60.0, What.TIME, 0, 240)

    rate_window: float = _setting(600.0, What.TIME, 3, 60)
    show_rate: bool = _setting(True, What.SWITCH)
    rate_per: Per = _setting(Per.MINUTE, What.CHOICE, choices=Per)
    fine_steps: bool = _setting(False, What.SWITCH)
    whole_degrees: bool = _setting(False, What.SWITCH)
    show_battery: bool = _setting(False, What.SWITCH)
    layout: Layout = _setting(Layout.BESIDE, What.CHOICE, choices=Layout)
    max_target: float = _setting(600.0, What.TEMPERATURE, 200, 1200)
    meat_chart_range: Range = _range()
    meat_chart_margin: float = _margin()
    meat_chart_low: float | None = _limit()
    meat_chart_high: float | None = _limit()
    meat_chart_step: float | None = _every(What.DIFFERENCE, 500)
    ambient_chart_range: Range = _range()
    ambient_chart_margin: float = _margin()
    ambient_chart_low: float | None = _limit()
    ambient_chart_high: float | None = _limit()
    ambient_chart_step: float | None = _every(What.DIFFERENCE, 500)
    chart_time: TimeAs = _setting(TimeAs.CLOCK, What.CHOICE, choices=TimeAs)
    chart_time_every: float | None = _every(What.TIME, 1440)
    chart_lines: bool = _setting(False, What.SWITCH)
    chart_line_every: float | None = _every(What.TIME, 1440)
    probe_order: list[str] = field(
        default_factory=list, metadata={"rule": Rule(What.ORDER)}
    )
    presets: list[dict[str, Any]] = field(
        default_factory=list, metadata={"rule": Rule(What.PRESETS, 32, 1200)}
    )
    ambient_presets: list[dict[str, Any]] = field(
        default_factory=list, metadata={"rule": Rule(What.PRESETS, 32, 1200)}
    )
    ambient_margin: float = _setting(50.0, What.DIFFERENCE, 5, 200)  # from a preset to its alarms

    def level(self, name: str) -> Level:
        """Return how one kind of alert is sent."""
        return getattr(self, f"alert_{name}")


RULES: dict[str, Rule] = {f.name: f.metadata["rule"] for f in fields(Settings)}
MOST_PRESETS = 50
MOST_PROBES = 100
LOWEST_TARGET = 32.0

# Finished temperatures in °F. Doneness is from ThermoWorks' chart
# (https://thermoworks.com/blogs/thermoblog/chef-recommended-tw-approved), the rest from
# https://www.foodsafety.gov/food-safety-charts/safe-minimum-internal-temperatures, except for
# the cuts that barbecue takes further to make them tender.
PRESETS: dict[str, tuple[tuple[str, float], ...]] = {
    "Beef": (
        ("Steak or roast, rare", 125), ("Steak or roast, medium rare", 130),
        ("Steak or roast, medium", 140), ("Steak or roast, medium well", 150),
        ("Steak or roast, well done", 160), ("Burger", 160), ("Brisket", 203),
        ("Short ribs", 203),
    ),
    "Pork": (
        ("Chop, loin or tenderloin", 145), ("Sausage", 160), ("Ribs", 198),
        ("Pulled pork", 203),
    ),
    "Poultry": (
        ("Chicken or turkey", 165), ("Chicken thighs or legs", 175),
    ),
    "Lamb": (
        ("Chop or leg, medium rare", 130), ("Chop or leg, medium", 140), ("Pulled lamb", 203),
    ),
    "Fish": (("Fish", 145),),
}
# Ambient temperatures in °F. 225 to 250 for beef and pork and 275 to 350 for poultry are from
# https://www.smokedbbqsource.com/smoking-times-temperatures
AMBIENT_PRESETS: dict[str, tuple[tuple[str, float], ...]] = {
    "Ambient": (
        ("Low and slow", 225), ("Brisket, ribs or pulled pork", 250), ("Hot and fast", 275),
        ("Chicken or turkey", 325),
    ),
}


def defaults(celsius: bool) -> Settings:
    """Return the settings of a new installation."""
    return Settings(raise_by=5.4, ambient_margin=54.0) if celsius else Settings()  # 3 and 30 °C


def to_shown(what: What, value: Any, celsius: bool) -> Any:
    """Return a saved value the way the user sees it."""
    if value is None:
        return None
    if what is What.PRESETS:
        return [
            {"name": p["name"], "temperature": to_shown(What.TEMPERATURE, p["target"], celsius)}
            for p in value
        ]
    if what is What.TIME:
        return round(value / 60, 2)
    if celsius and what is What.TEMPERATURE:
        value = (value - 32) / 1.8
    elif celsius and what is What.DIFFERENCE:
        value = value / 1.8
    return round(value, 1) if isinstance(value, float) else value


def from_shown(what: What, value: float, celsius: bool) -> float:
    """Return what to save for a number in the user's own unit, or in minutes."""
    if what is What.TIME:
        return value * 60.0
    if celsius and what in (What.TEMPERATURE, What.PRESETS):
        return value * 1.8 + 32
    if celsius and what is What.DIFFERENCE:
        return value * 1.8
    return float(value)


def limits(rule: Rule, celsius: bool) -> tuple[float, float]:
    """Return the lowest and highest value that may be entered."""
    if rule.what is What.TIME:
        return rule.low, rule.high
    what = What.TEMPERATURE if rule.what is What.PRESETS else rule.what
    low, high = (round(to_shown(what, float(n), celsius)) for n in (rule.low, rule.high))
    return low, high


def _number(rule: Rule, value: Any, celsius: bool) -> float:
    low, high = limits(rule, celsius)
    if isinstance(value, bool) or not isinstance(value, int | float) or not low <= value <= high:
        raise ValueError(f"Enter a number from {low:g} to {high:g}")
    return from_shown(rule.what, value, celsius)


def _from_shown(key: str, value: Any, celsius: bool) -> Any:
    """Return what to save for what the user entered, or raise ValueError."""
    if (rule := RULES.get(key)) is None:
        raise ValueError(f"There is no setting called {key}")
    if value is None and rule.empty:
        return None
    if rule.what is What.SWITCH:
        if not isinstance(value, bool):
            raise ValueError("Choose on or off")
        return value
    if rule.choices:
        if value not in list(rule.choices):
            raise ValueError("Choose one of the options")
        return rule.choices(value)
    if rule.what is What.PRESETS:
        return _presets(rule, value, celsius)
    if rule.what is What.ORDER:
        if not isinstance(value, list) or len(value) > MOST_PROBES or not all(
            isinstance(one, str) and len(one) <= 64 for one in value
        ):
            raise ValueError("That isn't an order of probes")
        return value
    return _number(rule, value, celsius)


def _presets(rule: Rule, value: Any, celsius: bool) -> list[dict[str, Any]]:
    if not isinstance(value, list) or len(value) > MOST_PRESETS:
        raise ValueError(f"You can have up to {MOST_PRESETS} presets")
    presets = []
    for one in value:
        name = str(one.get("name") or "").strip() if isinstance(one, dict) else ""
        if not 0 < len(name) <= 50:
            raise ValueError("Give the preset a name of up to 50 characters")
        presets.append({"name": name, "target": _number(rule, one.get("temperature"), celsius)})
    return presets


def changed(settings: Settings, changes: dict[str, Any], celsius: bool) -> Settings:
    """Return the settings with what the user entered, or raise ValueError with the reason."""
    new = replace(settings, **{k: _from_shown(k, v, celsius) for k, v in changes.items()})
    if new.cold >= min(new.meat_hot, new.ambient_hot):
        raise ValueError("Cooled down has to be lower than both cooking temperatures")
    for low, high in (
        (new.meat_chart_low, new.meat_chart_high),
        (new.ambient_chart_low, new.ambient_chart_high),
    ):
        if low is not None and high is not None and low >= high:
            raise ValueError("The chart's lowest temperature has to be below its highest")
    return new


def dump(settings: Settings) -> dict[str, Any]:
    """Return what to save."""
    return asdict(settings)


def load(settings: Settings, saved: dict[str, Any]) -> Settings:
    """Return the settings with saved values, ignoring any that no longer exist."""
    for role in ("meat", "ambient"):  # until 0.1.8, filling in either of these was enough
        ends = (saved.get(f"{role}_chart_low"), saved.get(f"{role}_chart_high"))
        if f"{role}_chart_range" not in saved and ends != (None, None):
            saved = saved | {f"{role}_chart_range": Range.FIXED}
    saved = {key.replace("smoker_", "ambient_"): value for key, value in saved.items()}  # 0.1.11
    for role in ("meat", "ambient"):
        if saved.get(f"{role}_chart_range") == "readings":  # until 0.1.11
            saved[f"{role}_chart_range"] = Range.FIT
    if "meat_hot" in saved and "warm_at" not in saved:  # until 0.1.12 they were one
        saved["warm_at"] = saved["meat_hot"]
    usual = Settings()
    for key in ("chart_time", "chart_time_every", "chart_lines", "chart_line_every"):
        # until 0.1.9 each chart had its own, so keep one that was changed
        own = [saved[k] for k in (f"meat_{key}", f"ambient_{key}") if k in saved]
        if key not in saved and own:
            changes = [one for one in own if one != getattr(usual, key)]
            saved = saved | {key: (changes or own)[0]}
    return replace(settings, **{
        key: rule.choices(saved[key]) if rule.choices else saved[key]
        for key, rule in RULES.items() if key in saved
    })


def before_0_1_5(cook: dict[str, Any]) -> dict[str, Any]:
    """Return the settings that older versions saved with the cook."""
    saved = {k: cook[k] for k in ("reminders", "reminder_every", "almost_degrees") if k in cook}
    if "reminder_every" in cook:
        saved["ambient_reminder_every"] = cook["reminder_every"]  # they shared one
    if cook.get("critical"):
        saved["alert_meat"] = saved["alert_ambient"] = Level.CRITICAL
    if cook.get("almost_done") is False:
        saved["alert_almost_done"] = Level.OFF
    return saved


def describe(settings: Settings, celsius: bool) -> dict[str, dict[str, Any]]:
    """Return every setting with its value, default and limits, for the card."""
    usual = defaults(celsius)
    described = {}
    for key, rule in RULES.items():
        one: dict[str, Any] = {
            "what": rule.what,
            "value": to_shown(rule.what, getattr(settings, key), celsius),
            "default": to_shown(rule.what, getattr(usual, key), celsius),
        }
        if rule.choices:
            one["choices"] = list(rule.choices)
        elif rule.what not in (What.SWITCH, What.ORDER):
            one["min"], one["max"] = limits(rule, celsius)
            one["step"] = rule.step
            one["empty"] = rule.empty
        described[key] = one
    return described


def describe_presets(
    presets: dict[str, tuple[tuple[str, float], ...]], celsius: bool
) -> list[dict[str, Any]]:
    """Return built-in presets for the card, in whole degrees."""
    return [
        {"group": group, "name": name,
         "temperature": round(to_shown(What.TEMPERATURE, float(target), celsius))}
        for group, ones in presets.items() for name, target in ones
    ]

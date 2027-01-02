"""Cooking logic. No Home Assistant imports, so whole cooks can be simulated in tests.

Feed it readings (`sample`), a clock (`tick`) and user changes (`set_*`, `start`, `end`).
Every call returns the notifications the caller should send. Temperatures are in
Fahrenheit and times are Unix seconds throughout.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from . import settings as saved_settings
from .settings import Settings

REARM_BELOW = 10.0  # a probe must drop this far below "hot" before it can start another cook
UNDO_FOR = 12 * 3600  # an ended cook can be brought back for this long
TOGETHER = 5 * 60  # probes last heard within this of each other went silent at once
GATEWAY_LATE = 30.0  # this long before the gateway counts as silent, it is already late
STEADY = 1.0  # a report after a smaller change was sent on the probe's timer
STEADY_REPORTS = 3  # this many in a row show which mode a probe is in
HYSTERESIS = 2.0
CHARGED = 5.0  # a battery this far above "low" has been charged, so it can be low again
GATEWAY = "gateway"
AMBIENT_ZONE = 25.0
AMBIENT_DELAY = 3 * 60
OLD_AMBIENT_DELAY = 10 * 60  # the default before 0.1.5

HISTORY = 60 * 60  # the longest rate of rise average, so changing it takes effect at once
ROR_MIN_SPAN = 0.4  # of the time it averages over


class Role(StrEnum):
    """What a probe measures."""

    MEAT = "meat"
    AMBIENT = "ambient"


class Kind(StrEnum):
    """Things worth telling the user about."""

    HIGH_ALARM = "high_alarm"
    LOW_ALARM = "low_alarm"
    HANDLED = "handled"  # something was dealt with, so its notification can go
    ALMOST_DONE = "almost_done"
    TOO_HOT = "too_hot"
    HOT_NO_ALARM = "hot_no_alarm"
    PROBE_SILENT = "probe_silent"
    GATEWAY_SILENT = "gateway_silent"
    ALL_SILENT = "all_silent"  # every probe at once, with no gateway to say why
    MODE_MISMATCH = "mode_mismatch"
    LOW_BATTERY = "low_battery"  # of a probe, or of the gateway if there is no probe
    COOK_ENDED = "cook_ended"
    COOK_RESUMED = "cook_resumed"


class EndReason(StrEnum):
    """Why a cook ended. All but the last happen by themselves."""

    COLD = "cold"
    PUT_AWAY = "put_away"
    ALARMS_OFF = "alarms_off"
    OUTAGE = "outage"
    BY_HAND = "by_hand"


class Mode(StrEnum):
    """How often a probe reports, which decides when silence means it dropped out.

    A ThermoWorks RFX MEAT reports when the temperature changes by its setting (1, 1.5 or 3
    degrees), and otherwise on a timer that depends on that setting.
    """

    RFX_1 = "rfx_1"
    RFX_1_5 = "rfx_1_5"
    RFX_3 = "rfx_3"
    CUSTOM = "custom"


# Seconds between reports at a steady temperature, and of silence before an alert. Both were
# measured: an alert comes after one failed report, allowing for polling every 30 seconds.
MODES = {Mode.RFX_1: (30.0, 75.0), Mode.RFX_1_5: (60.0, 120.0), Mode.RFX_3: (180.0, 240.0)}


@dataclass(frozen=True)
class Notify:
    """Tell the user something."""

    kind: Kind
    probe_id: str | None = None
    value: float | None = None
    target: float | None = None
    age: float | None = None
    reason: EndReason | None = None
    about: Kind | None = None  # what was handled
    mode: Mode | None = None  # the mode a probe seems to be in
    past_for: float = 0.0  # how long the reading has been in the warning zone or past the target
    reminder: bool = False


_PROBE_SAVED = (
    "in_use", "charted", "notify", "almost_ready", "too_hot", "value", "last", "start_ready",
    "warm_ready", "seen_in_cook", "hot_in_cook", "cold_since", "episode",
    "seen", "contact", "mode", "custom_after", "suggested",
)
_ALARM_SAVED = (
    "armed", "target", "zone", "delay", "ready", "triggered", "far", "since",
    "reminded", "number",
)
_COOK_SAVED = (
    "active", "started", "awake", "ended", "cook_id", "alarm_used", "alarms_off_since",
    "gateway_told", "master_target", "low_batteries",
)


def _upgrade(saved: dict[str, Any]) -> dict[str, Any]:
    """Return a probe saved by any version in today's layout.

    0.1.2 saved each alarm as high_armed, high_target and high_ready. Before that, the first
    and last were called high_enabled and high_armed.
    """
    if "start_ready" in saved and "warm_ready" not in saved:  # until 0.1.12 they were one
        saved = saved | {"warm_ready": saved["start_ready"]}
    if "high" in saved:
        return saved
    old = "high_enabled" in saved
    armed, ready = ("enabled", "armed") if old else ("armed", "ready")
    new = dict(saved)
    if old and "start_armed" in saved:
        new["start_ready"] = new["warm_ready"] = saved["start_armed"]
    for side in ("high", "low"):
        names = {"armed": armed, "target": "target", "ready": ready}
        new[side] = {
            key: saved[f"{side}_{name}"] for key, name in names.items() if f"{side}_{name}" in saved
        }
    return new


@dataclass
class Alarm:
    """A high or low alarm. Meat alarms have no warning zone, so they trigger at the target."""

    kind: Kind
    target: float
    armed: bool = False
    zone: float = 0.0  # the warning zone starts this far before the target
    delay: float = 0.0  # in the zone, it triggers after this many seconds in a row
    ready: bool = True  # hasn't triggered since the reading was last on the safe side
    triggered: bool = False  # going off, until it's dealt with
    far: bool = False  # already triggered for reaching the target
    since: float | None = None  # when the reading went into the zone, or past the target
    reminded: float = 0.0  # when the last alert or reminder was sent
    number: int = 0  # counts changes, so the buttons of old notifications can be told apart

    def past(self, value: float) -> float:
        """Return how far a reading is past the target. Negative on the safe side."""
        return value - self.target if self.kind is Kind.HIGH_ALARM else self.target - value


@dataclass
class Probe:
    """One probe: its settings and what is known about it."""

    id: str
    role: Role = Role.MEAT
    in_use: bool = True
    charted: bool = True  # the card's chart shows it
    notify: bool = True
    high: Alarm = field(default_factory=lambda: Alarm(Kind.HIGH_ALARM, 203.0))
    low: Alarm = field(default_factory=lambda: Alarm(Kind.LOW_ALARM, 200.0, ready=False))
    almost_ready: bool = True
    limit: float | None = None  # the most the probe itself can take
    demo: bool = False  # made up, so it always reports
    too_hot: bool = False
    value: float | None = None
    last: float | None = None  # when `value` was measured
    start_ready: bool = True  # hasn't got as hot as cooking since it was last cool
    warm_ready: bool = True  # the same, for warming up with no alarm set
    seen_in_cook: bool = False
    hot_in_cook: bool = False
    cold_since: float | None = None
    episode: int = 0  # counts times it got hot, so old notifications can be told apart
    stale_after: float = 180.0  # when a reading is too old to act on
    seen: float | None = None  # when it last reported, which can be later than `last`
    contact: bool = False  # it has reported, and hasn't dropped out since
    mode: Mode = Mode.RFX_3
    custom_after: float = 240.0
    suggested: Mode | None = None  # the mode its reports look like, if that isn't `mode`
    observed: tuple[float, dict[str, float]] | None = None  # the last report, for the above
    timed: list[Mode] = field(default_factory=list)  # what the latest steady reports look like
    history: deque[tuple[float, float]] = field(default_factory=deque)

    def __post_init__(self) -> None:
        """Give ambient alarms their usual warning zone."""
        if self.role is Role.AMBIENT:
            for alarm in self.alarms:
                alarm.zone, alarm.delay = AMBIENT_ZONE, AMBIENT_DELAY

    @property
    def alarms(self) -> list[Alarm]:
        """Return the alarms this probe has. Only ambient probes have a low one."""
        return [self.high, self.low] if self.role is Role.AMBIENT else [self.high]

    @property
    def armed(self) -> bool:
        """Return whether any of its alarms is armed."""
        return any(alarm.armed for alarm in self.alarms)

    @property
    def silent_after(self) -> float:
        """Return how many seconds of silence mean that it dropped out."""
        return MODES[self.mode][1] if self.mode in MODES else self.custom_after

    def age(self, now: float) -> float | None:
        """Return how old the reading is, or None if there isn't one."""
        return None if self.last is None else max(0.0, now - self.last)

    def fresh(self, now: float) -> bool:
        """Return whether the reading can be trusted as current."""
        age = self.age(now)
        return age is not None and age <= self.stale_after

    def rate(self, now: float, window: float = 600.0) -> float | None:
        """Return the rate of rise in °F per hour, or None without enough good data.

        A least-squares line over the window. Two minutes is far too noisy for barbecue,
        where meat often climbs by less than 10 °F an hour.
        """
        points = [p for p in self.history if p[0] >= now - window - self.stale_after]
        if not self.fresh(now) or not points:
            return None
        points = [p for p in points if p[0] >= points[-1][0] - window]
        enough = 4 if window >= 600 else 3
        if len(points) < enough or points[-1][0] - points[0][0] < ROR_MIN_SPAN * window:
            return None
        mean_t = sum(t for t, _ in points) / len(points)
        mean_v = sum(v for _, v in points) / len(points)
        spread = sum((t - mean_t) ** 2 for t, _ in points)
        return 3600 * sum((t - mean_t) * (v - mean_v) for t, v in points) / spread


class Engine:
    """All probes and the current cook."""

    def __init__(self) -> None:
        """Start with no probes and no cook."""
        self.settings = Settings()
        self.probes: dict[str, Probe] = {}
        self.has_gateway = False
        self.gateway_last: float | None = None
        self.gateway_stale_after = 180.0
        self.gateway_alert_after = 0.0  # a longer time that the user chose for the alert
        self.gateway_out = False
        self.slow_poll = 0.0  # extra silence to allow because the source polls too slowly
        self.since = 0.0  # when we could hear probes again, so earlier silence doesn't count
        self.active = False
        self.started: float | None = None  # what the user sees, and can change
        self.awake = 0.0  # when this cook really started or was brought back
        self.ended: dict[str, Any] | None = None  # what it takes to undo the last end
        self.cook_id = 0
        self.alarm_used = False
        self.alarms_off_since: float | None = None
        self.gateway_told = False
        self.master_target = 203.0
        self.low_batteries: list[str] = []  # the probes, or the gateway, already told about

    # Saving and restoring

    def dump(self) -> dict[str, Any]:
        """Return everything needed to carry on after a restart."""
        return {
            "settings": saved_settings.dump(self.settings),
            "cook": {key: getattr(self, key) for key in _COOK_SAVED},
            "probes": {
                p.id: {key: getattr(p, key) for key in _PROBE_SAVED} | {"role": p.role} | {
                    side: {key: getattr(getattr(p, side), key) for key in _ALARM_SAVED}
                    for side in ("high", "low")
                }
                for p in self.probes.values()
            },
        }

    def load(self, data: dict[str, Any]) -> None:
        """Restore a dump. Probes must be added first; unknown ones are ignored."""
        cook = data.get("cook", {})
        old = "settings" not in data
        self.settings = saved_settings.load(
            self.settings, saved_settings.before_0_1_5(cook) if old else data["settings"]
        )
        for key in _COOK_SAVED:
            if key in cook:
                setattr(self, key, cook[key])
        for probe_id, saved in data.get("probes", {}).items():
            if probe := self.probes.get(probe_id):
                saved = _upgrade(saved)
                usual = [(alarm.zone, alarm.delay) for alarm in probe.alarms]
                before = "zone" not in saved["high"]  # 0.1.7 or older
                for target, keys, values in (
                    (probe, _PROBE_SAVED, saved),
                    (probe.high, _ALARM_SAVED, saved["high"]),
                    (probe.low, _ALARM_SAVED, saved["low"]),
                ):
                    for key in keys:
                        if key in values:
                            setattr(target, key, values[key])
                for side in ("high", "low"):
                    if "window" in saved[side]:
                        getattr(probe, side).zone = saved[side]["window"]
                for alarm, (zone, delay) in zip(probe.alarms, usual, strict=True):
                    # Meat alarms have neither, so a probe that was meat gets the usual ones
                    was_meat = not alarm.zone and not alarm.delay if old else (
                        saved.get("role") != probe.role
                    )
                    if was_meat:
                        alarm.zone, alarm.delay = zone, delay
                    elif old and alarm.delay == OLD_AMBIENT_DELAY:
                        alarm.delay = AMBIENT_DELAY
                    if before and not was_meat and probe.role is Role.AMBIENT:
                        # The zone used to start at the target. Keep alerting at the same readings
                        way = 1 if alarm.kind is Kind.HIGH_ALARM else -1
                        alarm.target = min(
                            max(alarm.target + way * alarm.zone, saved_settings.LOWEST_TARGET),
                            self.settings.max_target,
                        )
                probe.mode = Mode(probe.mode)
                probe.suggested = Mode(probe.suggested) if probe.suggested else None

    # Readings

    def hot(self, p: Probe) -> float:
        """Return the temperature at which a probe counts as cooking."""
        return self.settings.meat_hot if p.role is Role.MEAT else self.settings.ambient_hot

    def rate(self, p: Probe, now: float) -> float | None:
        """Return a probe's rate of rise in °F per hour, over the time the user chose."""
        return p.rate(now, self.settings.rate_window)

    def sample(self, probe_id: str, value: float, at: float, now: float) -> list[Notify]:
        """Take a reading measured at `at`. Old and repeated readings are ignored."""
        p = self.probes[probe_id]
        at = min(at, now)
        if (p.last is not None and at <= p.last) or now - at > p.stale_after:
            return []

        gap = None if p.last is None else at - p.last
        if gap is not None and gap > p.stale_after:
            p.history.clear()  # a slope across a gap means nothing

        self.heard(probe_id, at, now)
        p.value, p.last = value, at
        p.history.append((at, value))
        while p.history[0][0] < at - HISTORY:
            p.history.popleft()

        if not p.in_use:
            return []
        notes = self._check_return(p, now) + self._check_start(p, now)
        if self.active:
            p.seen_in_cook = True
            p.hot_in_cook = p.hot_in_cook or value >= self.hot(p)
            p.cold_since = (p.cold_since or at) if value < self.settings.cold else None
        for alarm in p.alarms:
            notes += self._check_alarm(p, alarm, now)
        return notes + self._check_almost(p)

    def heard(self, probe_id: str, at: float, now: float) -> None:
        """Record when a probe last reported, even if its reading is older than that."""
        p = self.probes[probe_id]
        at = min(at, now)
        if p.seen is None or at > p.seen:
            p.seen = at
            if not self.silent(p, now):
                p.contact = True

    def silent(self, p: Probe, now: float) -> bool:
        """Return whether a probe has missed a report."""
        return p.seen is None or now - p.seen > p.silent_after + self.slow_poll

    def connected(self, p: Probe, now: float) -> bool:
        """Return whether a probe is reporting, with a reading that can be trusted."""
        return p.fresh(now) and not self.silent(p, now)

    def _silent_for(self, p: Probe, now: float) -> float:
        """Return how long a probe has been silent while we could have heard it."""
        return 0.0 if p.seen is None else now - max(p.seen, self.since)

    def observe(
        self, probe_id: str, at: float, temperatures: dict[str, float]
    ) -> list[Notify]:
        """Compare how often a probe reports with its mode, and suggest another if they differ.

        A change of temperature makes it report early, so only steady reports count.
        """
        p = self.probes[probe_id]
        before = p.observed
        if before and at <= before[0]:
            return []
        p.observed = (at, temperatures)
        if before is None or before[1].keys() != temperatures.keys() or any(
            abs(value - before[1][key]) >= STEADY for key, value in temperatures.items()
        ):
            p.timed = []
            return []
        gap = at - before[0]
        looks = next((m for m, (every, _) in MODES.items() if abs(gap - every) <= every / 5), None)
        p.timed = [*p.timed, looks][-STEADY_REPORTS:] if looks else []
        if len(p.timed) < STEADY_REPORTS or len(set(p.timed)) > 1:
            return []
        suggested = looks if p.mode in MODES and looks is not p.mode else None
        if suggested is p.suggested:
            return []
        p.suggested = suggested
        if suggested is None:
            return [Notify(Kind.HANDLED, p.id, about=Kind.MODE_MISMATCH)]
        if p.notify and p.in_use:
            return [Notify(Kind.MODE_MISMATCH, p.id, mode=suggested)]
        return []

    def set_mode(self, probe_id: str, mode: Mode, after: float | None = None) -> list[Notify]:
        """Choose when silence from a probe means that it dropped out."""
        p = self.probes[probe_id]
        p.custom_after = p.custom_after if after is None else after
        p.mode = mode
        if p.suggested is None:
            return []
        p.suggested, p.timed = None, []
        return [Notify(Kind.HANDLED, p.id, about=Kind.MODE_MISMATCH)]

    def check_limit(self, probe_id: str, hottest: float) -> list[Notify]:
        """Warn once when any of a probe's sensors reaches what the probe can take.

        This protects the probe, so it doesn't matter whether it's in use or a cook is running.
        """
        p = self.probes[probe_id]
        if p.limit is None or hottest <= p.limit - HYSTERESIS:
            p.too_hot = False
        elif hottest >= p.limit and not p.too_hot:
            p.too_hot = True
            if p.notify:
                return [Notify(Kind.TOO_HOT, p.id, hottest, p.limit)]
        return []

    def check_battery(self, probe_id: str | None, level: float, now: float) -> list[Notify]:
        """Say once that the battery of a probe, or else of the gateway, is low.

        Only while it reports: a docked probe is charging, and still shows its old level.
        """
        p = self.probes[probe_id] if probe_id else None
        if not (self.connected(p, now) if p else self.gateway_ok(now)):
            return []
        key = probe_id or GATEWAY
        if key in self.low_batteries:
            if level < self.settings.battery_low + CHARGED:
                return []
            self.low_batteries.remove(key)
            return [Notify(Kind.HANDLED, probe_id, about=Kind.LOW_BATTERY)]
        if level > self.settings.battery_low or (p and not (p.in_use and p.notify)):
            return []
        self.low_batteries.append(key)
        return [Notify(Kind.LOW_BATTERY, probe_id, level)]

    def gateway_seen(self, at: float) -> None:
        """Record when the gateway last reported."""
        if self.gateway_last is None or at > self.gateway_last:
            self.gateway_last = at

    def gateway_ok(self, now: float) -> bool | None:
        """Return whether the gateway is reporting, or None if it isn't monitored."""
        if not self.has_gateway:
            return None
        return (
            self.gateway_last is not None
            and now - self.gateway_last <= self.gateway_stale_after
        )

    def _check_return(self, p: Probe, now: float) -> list[Notify]:
        """Bring back a cook that ended because of silence, if a probe returns still hot."""
        assert p.value is not None
        if not self.ended or p.id not in self.ended["silent"]:
            return []
        self.ended["silent"].remove(p.id)  # if it isn't hot now, it was taken out
        if p.value < self.hot(p) or not self.can_undo(now):
            return []
        self._bring_back(now)
        return [Notify(Kind.COOK_RESUMED, p.id, p.value)]

    def _check_start(self, p: Probe, now: float) -> list[Notify]:
        assert p.value is not None
        settings, food = self.settings, p.role is Role.MEAT
        notes: list[Notify] = []
        if p.value < settings.warm_at - REARM_BELOW:
            p.warm_ready = True
        elif p.value >= settings.warm_at and p.warm_ready:
            p.warm_ready = False
            p.episode += 1
            if food and not p.high.armed and p.notify:
                notes.append(Notify(Kind.HOT_NO_ALARM, p.id, p.value))
        if p.value < self.hot(p) - REARM_BELOW:
            p.start_ready = True
        elif p.value >= self.hot(p) and p.start_ready:
            p.start_ready = False
            starts = settings.start_meat_hot if food else settings.start_ambient_hot
            if starts and (p.high.armed or not food):
                notes += self._auto_start(now)
        return notes

    def zone(self, alarm: Alarm) -> float:
        """Return how far before an alarm's target its warning zone starts, if it has one."""
        return alarm.zone if self.settings.warning_zone else 0.0

    def zone_until(self, p: Probe, alarm: Alarm, now: float) -> float | None:
        """Return when an alarm triggers if the reading stays in its warning zone."""
        if (
            p.value is None or alarm.since is None or not (alarm.armed and alarm.ready)
            or not self.zone(alarm) or not p.in_use or not self.connected(p, now)
        ):
            return None
        return alarm.since + alarm.delay

    def _check_alarm(self, p: Probe, alarm: Alarm, now: float) -> list[Notify]:
        """Trigger an armed alarm if the reading reached its target, or stayed in its zone.

        It has to be "ready", which means it hasn't triggered since the reading was last on the
        safe side. That is saved, so a target reached during an outage or a restart still
        triggers, and one that has triggered doesn't do so again on every reading.
        """
        assert p.value is not None
        if not alarm.armed:
            return []
        zone = self.zone(alarm)
        past = alarm.past(p.value) + zone  # the start of the zone
        if past < 0:
            alarm.since = None
            if past <= -HYSTERESIS:
                alarm.ready, alarm.far = True, False
                if p.role is Role.AMBIENT:
                    alarm.triggered = False  # back in range. Meat stays done when it cools
            return []
        if alarm.since is None:
            alarm.since = now
        far = past >= zone
        if alarm.ready:
            due = far or now - alarm.since >= alarm.delay
        else:  # it alerted for the time in the zone, and now it reached the target too
            due = far and alarm.triggered and zone > 0 and not alarm.far
        if not due:
            return []
        alarm.ready, alarm.triggered, alarm.far, alarm.reminded = False, True, far, now
        return [self._alert(p, alarm, now)] if p.notify else []

    @staticmethod
    def _alert(p: Probe, alarm: Alarm, now: float, reminder: bool = False) -> Notify:
        past_for = 0.0 if alarm.since is None else now - alarm.since
        return Notify(
            alarm.kind, p.id, p.value, alarm.target,
            age=None if p.fresh(now) else p.age(now), past_for=past_for, reminder=reminder,
        )

    def _check_almost(self, p: Probe) -> list[Notify]:
        """Say once that meat is getting close to its target."""
        assert p.value is not None
        alarm = p.high
        if p.role is not Role.MEAT or not alarm.armed or alarm.triggered:
            return []
        early = alarm.target - self.settings.almost_degrees
        if p.value <= early - HYSTERESIS:
            p.almost_ready = True
        elif p.value >= early and p.almost_ready:
            p.almost_ready = False
            if p.notify and p.value < alarm.target:
                return [Notify(Kind.ALMOST_DONE, p.id, p.value, alarm.target)]
        return []

    # The clock

    def tick(self, now: float) -> list[Notify]:
        """Check everything that depends on time passing. Call it every few seconds."""
        notes: list[Notify] = []
        for p in self.probes.values():
            if not p.in_use:
                continue
            every = (
                self.settings.reminder_every if p.role is Role.MEAT
                else self.settings.ambient_reminder_every
            )
            for alarm in p.alarms:
                if p.fresh(now):  # the time in the zone can run out between two readings
                    notes += self._check_alarm(p, alarm, now)
                if (
                    alarm.triggered and self.settings.reminders
                    and now - alarm.reminded >= every
                ):
                    alarm.reminded = now
                    if p.notify:
                        notes.append(self._alert(p, alarm, now, reminder=True))
        notes += self._check_contact(now)
        if self.active and (reason := self._end_reason(now)):
            notes += self._finish(now, reason)
            notes.append(Notify(Kind.COOK_ENDED, reason=reason))
        return notes

    def _check_contact(self, now: float) -> list[Notify]:
        """Tell about every dropout of a probe with an armed alarm."""
        probes = [p for p in self.probes.values() if p.in_use]
        gateway = self.gateway_ok(now)
        if gateway is False:
            silent_for = now - max(self.gateway_last or 0.0, self.since)
            if silent_for <= self.gateway_stale_after:
                return []  # we have only just started listening
            self.gateway_out = True
            if silent_for <= self.gateway_alert_after or self.gateway_told:
                return []
            if not any(p.armed and p.contact for p in probes):
                return []
            self.gateway_told = True
            age = None if self.gateway_last is None else now - self.gateway_last
            return [Notify(Kind.GATEWAY_SILENT, age=age)]
        if gateway:
            self.gateway_told = False
            if self.gateway_out:  # give the probes time to be heard again
                self.gateway_out, self.since = False, now
            assert self.gateway_last is not None
            if now - self.gateway_last > self.gateway_stale_after - GATEWAY_LATE:
                return []  # it may be the gateway, not the probe. We'll know in seconds

        lost = [
            p for p in probes
            if p.contact and self._silent_for(p, now) > p.silent_after + self.slow_poll
        ]
        for p in lost:
            p.contact = False
        told = [p for p in lost if p.armed and p.notify]
        if told and self._all_silent(now):
            return [Notify(Kind.ALL_SILENT, age=min(now - p.seen for p in told if p.seen))]
        return [
            Notify(Kind.PROBE_SILENT, p.id, p.value, age=None if p.seen is None else now - p.seen)
            for p in told
        ]

    def _all_silent(self, now: float) -> bool:
        """Return whether every probe went silent at once, with no gateway to say why."""
        if self.has_gateway:
            return False
        seen = {
            p.id: p.seen for p in self.probes.values()
            if p.in_use and p.seen is not None and not p.demo
        }
        if not seen:
            return False
        latest = max(seen.values())
        group = [i for i, at in seen.items() if at >= latest - TOGETHER]
        return len(group) > 1 and all(self.silent(self.probes[i], now) for i in group)

    def _in_cook(self) -> list[Probe]:
        """Return probes that have reported during this cook, not ones left in a drawer.

        Demo probes never cool down or go silent, so they only count in a cook of their own.
        """
        used = [p for p in self.probes.values() if p.in_use and p.seen_in_cook]
        return [p for p in used if not p.demo] or used

    def _end_reason(self, now: float) -> EndReason | None:
        settings = self.settings
        if not settings.auto_end:
            self.alarms_off_since = None
            return None
        used = self._in_cook()
        heard = [self.awake, self.since, *(p.seen for p in used if p.seen is not None)]
        if self.gateway_last is not None:
            heard.append(self.gateway_last)
        # With a gateway this is about the gateway, but a probe that still reports keeps the cook
        if settings.end_outage and now - max(heard) >= settings.outage_end:
            return EndReason.OUTAGE

        if settings.end_no_alarm and self.alarm_used and not self._any_alarm():
            if self.alarms_off_since is None:
                self.alarms_off_since = now
            elif now - self.alarms_off_since >= settings.no_alarm_end:
                return EndReason.ALARMS_OFF
        else:
            self.alarms_off_since = None

        # Meat decides when it's done. Without any, the ambient probes do.
        deciding = [p for p in used if p.role is Role.MEAT] or used
        if (
            self.gateway_ok(now) is False or self._all_silent(now)
            or not any(p.hot_in_cook for p in deciding)
        ):
            return None  # an outage proves nothing, and cold meat hasn't cooked yet
        put_away = False
        for p in deciding:
            if (
                settings.end_silent and self.silent(p, now)
                and self._silent_for(p, now) >= settings.silent_end
            ):
                put_away = True
            elif not (
                settings.end_cold and p.fresh(now) and p.cold_since is not None
                and now - p.cold_since >= settings.cold_for
            ):
                return None
        return EndReason.PUT_AWAY if put_away else EndReason.COLD

    def _any_alarm(self, besides: Alarm | None = None) -> bool:
        return any(
            alarm.armed and alarm is not besides
            for p in self.probes.values() if p.in_use for alarm in p.alarms
        )

    # Cooks

    def start(self, now: float) -> list[Notify]:
        """Start a cook."""
        if self.active:
            return []
        self.started = now
        self.cook_id += 1
        return self._wake(now)

    def _auto_start(self, now: float) -> list[Notify]:
        """Start a cook without being asked to, unless the user doesn't want that."""
        return self.start(now) if self.settings.auto_start else []

    def _wake(self, now: float) -> list[Notify]:
        """Begin watching a new or returning cook."""
        told = self.ended is not None and self.ended["told"]
        self.active = True
        self.ended = None
        self.awake = now
        self.alarm_used = self._any_alarm()
        self.alarms_off_since = None
        for p in self.probes.values():
            fresh = p.fresh(now)
            p.seen_in_cook = fresh
            p.hot_in_cook = fresh and p.value is not None and p.value >= self.hot(p)
            p.cold_since = None
        return [Notify(Kind.HANDLED, about=Kind.COOK_ENDED)] if told else []

    def set_started(self, at: float, now: float) -> None:
        """Move the start of the current or last cook. Only what is shown depends on it."""
        if self.started is None:
            raise ValueError("no_cook")
        if at > now:
            raise ValueError("future")
        self.started = at

    def end(self, now: float) -> list[Notify]:
        """End the cook by hand: alarms disarmed, targets kept."""
        return self._finish(now, EndReason.BY_HAND)

    def end_from_alert(self, now: float, alarm: Alarm | None) -> list[Notify]:
        """End the cook from a notification, offering Undo if that disarms other alarms."""
        others = self._any_alarm(besides=alarm)
        notes = self._finish(now, EndReason.BY_HAND)
        if others and self.ended:
            self.ended["told"] = True
            notes.append(Notify(Kind.COOK_ENDED, reason=EndReason.BY_HAND))
        return notes

    def _finish(self, now: float, reason: EndReason) -> list[Notify]:
        """End the cook and disarm every alarm, remembering enough to undo that."""
        if self.active:
            by_silence = reason in (EndReason.PUT_AWAY, EndReason.OUTAGE)
            self.ended = {
                "at": now,
                "told": reason is not EndReason.BY_HAND,
                "silent": [p.id for p in self._in_cook() if by_silence and self.silent(p, now)],
                "alarms": [
                    (p.id, alarm.kind, {
                        k: getattr(alarm, k) for k in ("ready", "triggered", "far", "since")
                    })
                    for p in self.probes.values() for alarm in p.alarms if alarm.armed
                ],
            }
        notes: list[Notify] = []
        for p in self.probes.values():
            for alarm in p.alarms:
                notes += self._change(p, alarm, now, armed=False)
            # If a probe that went quiet comes back hot, that is a cook again
            if self.active and not p.fresh(now):
                p.start_ready = p.warm_ready = True
        self.active = False
        return notes

    def can_undo(self, now: float) -> bool:
        """Return whether the last cook can be brought back."""
        return self.ended is not None and now - self.ended["at"] <= UNDO_FOR

    def undo_end(self, now: float) -> list[Notify]:
        """Bring back the cook that ended, with its start time and alarms."""
        return self._bring_back(now) if self.can_undo(now) else []

    def _bring_back(self, now: float) -> list[Notify]:
        assert self.ended
        for probe_id, kind, was in self.ended["alarms"]:
            if p := self.probes.get(probe_id):
                alarm = p.high if kind == Kind.HIGH_ALARM else p.low
                alarm.armed, alarm.reminded = True, now
                alarm.number += 1
                for key, value in was.items():
                    setattr(alarm, key, value)
        for p in self.probes.values():  # hot already, so that isn't news
            if p.fresh(now) and p.value is not None:
                p.start_ready = p.start_ready and p.value < self.hot(p)
                p.warm_ready = p.warm_ready and p.value < self.settings.warm_at
        return self._wake(now)

    # Settings

    def set_high(
        self, probe_id: str, now: float,
        armed: bool | None = None, target: float | None = None,
    ) -> list[Notify]:
        """Change a high alarm. Arming one starts a cook.

        Raises ValueError if that would put it at or below an armed low alarm.
        """
        p = self.probes[probe_id]
        self._refuse_crossed(p, p.high, armed, target)
        return self._change(p, p.high, now, armed, target) + self._armed(p, armed, now)

    def set_low(
        self, probe_id: str, now: float,
        armed: bool | None = None, target: float | None = None,
    ) -> list[Notify]:
        """Change an ambient probe's low alarm. Arming it starts a cook too.

        It waits until the probe has been above its warning zone. Raises ValueError if it would
        be at or above an armed high alarm.
        """
        p = self.probes[probe_id]
        self._refuse_crossed(p, p.low, armed, target)
        return self._change(p, p.low, now, armed, target) + self._armed(p, armed, now)

    @staticmethod
    def crosses(
        p: Probe, alarm: Alarm, armed: bool | None = None, target: float | None = None
    ) -> bool:
        """Return whether a change would leave an armed high alarm at or below the low one.

        One of them would then always be triggered. A disarmed alarm isn't in the way.
        """
        if p.role is not Role.AMBIENT or not (alarm.armed if armed is None else armed):
            return False
        target = alarm.target if target is None else target
        other = p.low if alarm is p.high else p.high
        return other.armed and (
            target <= other.target if alarm is p.high else target >= other.target
        )

    def _refuse_crossed(
        self, p: Probe, alarm: Alarm, armed: bool | None, target: float | None
    ) -> None:
        if self.crosses(p, alarm, armed, target):
            raise ValueError("crossed")

    def _armed(self, p: Probe, armed: bool | None, now: float) -> list[Notify]:
        if not armed or not p.in_use:
            return []
        self.alarm_used = True
        return self._auto_start(now) if self.settings.start_armed else []

    def _change(
        self, p: Probe, alarm: Alarm, now: float,
        armed: bool | None = None, target: float | None = None,
    ) -> list[Notify]:
        """Change an alarm. Any real change also deals with it if it had triggered."""
        armed = alarm.armed if armed is None else armed
        target = alarm.target if target is None else target
        if (armed, target) == (alarm.armed, alarm.target):
            return []
        alarm.armed, alarm.target = armed, target
        return self._restart(p, alarm, now)

    def _restart(self, p: Probe, alarm: Alarm, now: float) -> list[Notify]:
        """Watch from now on, and trigger at once if the reading is already past the target."""
        had_triggered = alarm.triggered
        current = p.value if p.fresh(now) else None
        alarm.number += 1
        alarm.triggered = alarm.far = False
        alarm.since = None
        if alarm is p.high:
            alarm.ready = True
            self._reset_almost(p, now)
        else:
            alarm.ready = current is not None and alarm.past(current) + self.zone(alarm) < 0
        notes = self._check_alarm(p, alarm, now) if current is not None and p.in_use else []
        if had_triggered and not alarm.triggered:
            notes.append(Notify(Kind.HANDLED, p.id, about=alarm.kind))
        return notes

    def _reset_almost(self, p: Probe, now: float) -> None:
        """Don't say "almost done" about meat that already was when this was set."""
        early = p.high.target - self.settings.almost_degrees
        p.almost_ready = p.value is None or not p.fresh(now) or p.value < early

    def change_settings(self, now: float, settings: Settings) -> None:
        """Use other settings from now on."""
        nearer = settings.almost_degrees != self.settings.almost_degrees
        self.settings = settings
        if nearer:
            for p in self.probes.values():
                self._reset_almost(p, now)

    def set_in_use(self, probe_id: str, in_use: bool, now: float) -> list[Notify]:
        """Include or leave out a probe."""
        p = self.probes[probe_id]
        if in_use == p.in_use:
            return []
        p.in_use = in_use
        p.charted = True  # so a probe hidden in the chart is back when it's added again
        p.contact = not self.silent(p, now)
        p.seen_in_cook = in_use and self.active and p.fresh(now)
        p.hot_in_cook = p.seen_in_cook and p.value is not None and p.value >= self.hot(p)
        p.cold_since = None
        notes: list[Notify] = []
        for alarm in p.alarms:
            notes += self._restart(p, alarm, now)
        return notes + self._armed(p, in_use and p.armed, now)

    def apply_master(self, now: float) -> list[Notify]:
        """Set and arm the master target on every meat probe in use, once."""
        notes: list[Notify] = []
        for p in self.probes.values():
            if p.in_use and p.role is Role.MEAT:
                notes += self.set_high(p.id, now, True, self.master_target)
        return notes

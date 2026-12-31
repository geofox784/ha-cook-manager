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

HOT = 100.0  # a probe at or above this is cooking
REARM = 90.0  # it must drop below this before it can start another cook
COLD = 80.0  # a probe below this has finished
COLD_FOR = 5 * 60
SILENT_END = 30 * 60  # probe put away: silent this long while the gateway is fine
OUTAGE_END = 2 * 3600  # nothing at all heard for this long
NO_ALARM_END = 5 * 60  # grace period after the last high alarm is disarmed
HYSTERESIS = 2.0
AMBIENT_WINDOW = 25.0
AMBIENT_DELAY = 10 * 60

ROR_WINDOW = 10 * 60
ROR_MIN_SPAN = 4 * 60
ROR_MIN_SAMPLES = 4


class Role(StrEnum):
    """What a probe measures."""

    MEAT = "meat"
    AMBIENT = "ambient"


class Kind(StrEnum):
    """Things worth telling the user about."""

    HIGH_ALARM = "high_alarm"
    LOW_ALARM = "low_alarm"
    HANDLED = "handled"  # a triggered alarm was dealt with, so its notification can go
    ALMOST_DONE = "almost_done"
    TOO_HOT = "too_hot"
    HOT_NO_ALARM = "hot_no_alarm"
    PROBE_SILENT = "probe_silent"
    GATEWAY_SILENT = "gateway_silent"
    COOK_ENDED = "cook_ended"


class EndReason(StrEnum):
    """Why a cook ended by itself."""

    COLD = "cold"
    PUT_AWAY = "put_away"
    ALARMS_OFF = "alarms_off"
    OUTAGE = "outage"


@dataclass(frozen=True)
class Notify:
    """Tell the user something."""

    kind: Kind
    probe_id: str | None = None
    value: float | None = None
    target: float | None = None
    age: float | None = None
    reason: EndReason | None = None
    alarm: Kind | None = None  # which alarm was handled
    past_for: float = 0.0  # how long the reading has been past the target
    reminder: bool = False


_PROBE_SAVED = (
    "in_use", "notify", "almost_ready", "too_hot", "value", "last", "start_ready",
    "seen_in_cook", "hot_in_cook", "cold_since", "silent_told", "episode",
)
_ALARM_SAVED = (
    "armed", "target", "window", "delay", "ready", "triggered", "far", "since",
    "reminded", "number",
)
_COOK_SAVED = (
    "active", "started", "cook_id", "alarm_used", "alarms_off_since",
    "gateway_told", "critical", "master_target",
    "reminders", "reminder_every", "almost_done", "almost_degrees",
)


def _upgrade(saved: dict[str, Any]) -> dict[str, Any]:
    """Return a probe saved by any version in today's layout.

    0.1.2 saved each alarm as high_armed, high_target and high_ready. Before that, the first
    and last were called high_enabled and high_armed.
    """
    if "high" in saved:
        return saved
    old = "high_enabled" in saved
    armed, ready = ("enabled", "armed") if old else ("armed", "ready")
    new = dict(saved)
    if old and "start_armed" in saved:
        new["start_ready"] = saved["start_armed"]
    for side in ("high", "low"):
        names = {"armed": armed, "target": "target", "ready": ready}
        new[side] = {
            key: saved[f"{side}_{name}"] for key, name in names.items() if f"{side}_{name}" in saved
        }
    return new


@dataclass
class Alarm:
    """A high or low alarm. Meat alarms have no window or delay, so they trigger at the target."""

    kind: Kind
    target: float
    armed: bool = False
    window: float = 0.0  # this far past the target, it triggers at once
    delay: float = 0.0  # nearer than that, only after this many seconds in a row
    ready: bool = True  # hasn't triggered since the reading was last on the safe side
    triggered: bool = False  # going off, until it's dealt with
    far: bool = False  # already triggered for being past the window
    since: float | None = None  # when the reading went past the target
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
    notify: bool = True
    high: Alarm = field(default_factory=lambda: Alarm(Kind.HIGH_ALARM, 203.0))
    low: Alarm = field(default_factory=lambda: Alarm(Kind.LOW_ALARM, 200.0, ready=False))
    almost_ready: bool = True
    limit: float | None = None  # the most the probe itself can take
    too_hot: bool = False
    value: float | None = None
    last: float | None = None  # when `value` was measured
    start_ready: bool = True
    seen_in_cook: bool = False
    hot_in_cook: bool = False
    cold_since: float | None = None
    silent_told: bool = False
    episode: int = 0  # counts times it got hot, so old notifications can be told apart
    stale_after: float = 180.0
    history: deque[tuple[float, float]] = field(default_factory=deque)

    def __post_init__(self) -> None:
        """Give ambient alarms their usual window and time."""
        if self.role is Role.AMBIENT:
            for alarm in self.alarms:
                alarm.window, alarm.delay = AMBIENT_WINDOW, AMBIENT_DELAY

    @property
    def alarms(self) -> list[Alarm]:
        """Return the alarms this probe has. Only ambient probes have a low one."""
        return [self.high, self.low] if self.role is Role.AMBIENT else [self.high]

    def age(self, now: float) -> float | None:
        """Return how old the reading is, or None if there isn't one."""
        return None if self.last is None else max(0.0, now - self.last)

    def fresh(self, now: float) -> bool:
        """Return whether the reading can be trusted as current."""
        age = self.age(now)
        return age is not None and age <= self.stale_after

    def rate(self, now: float) -> float | None:
        """Return the rate of rise in °F per hour, or None without enough good data.

        A least-squares line over ten minutes. Two minutes is far too noisy for barbecue,
        where meat often climbs by less than 10 °F an hour.
        """
        points = [p for p in self.history if p[0] >= now - ROR_WINDOW - self.stale_after]
        if not self.fresh(now) or not points:
            return None
        points = [p for p in points if p[0] >= points[-1][0] - ROR_WINDOW]
        if len(points) < ROR_MIN_SAMPLES or points[-1][0] - points[0][0] < ROR_MIN_SPAN:
            return None
        mean_t = sum(t for t, _ in points) / len(points)
        mean_v = sum(v for _, v in points) / len(points)
        spread = sum((t - mean_t) ** 2 for t, _ in points)
        return 3600 * sum((t - mean_t) * (v - mean_v) for t, v in points) / spread


class Engine:
    """All probes and the current cook."""

    def __init__(self) -> None:
        """Start with no probes and no cook."""
        self.probes: dict[str, Probe] = {}
        self.has_gateway = False
        self.gateway_last: float | None = None
        self.gateway_stale_after = 180.0
        self.active = False
        self.started: float | None = None
        self.cook_id = 0
        self.alarm_used = False
        self.alarms_off_since: float | None = None
        self.gateway_told = False
        self.critical = False
        self.master_target = 203.0
        self.reminders = True
        self.reminder_every = 5 * 60.0
        self.almost_done = True
        self.almost_degrees = 10.0

    # Saving and restoring

    def dump(self) -> dict[str, Any]:
        """Return everything needed to carry on after a restart."""
        return {
            "cook": {key: getattr(self, key) for key in _COOK_SAVED},
            "probes": {
                p.id: {key: getattr(p, key) for key in _PROBE_SAVED} | {
                    side: {key: getattr(getattr(p, side), key) for key in _ALARM_SAVED}
                    for side in ("high", "low")
                }
                for p in self.probes.values()
            },
        }

    def load(self, data: dict[str, Any]) -> None:
        """Restore a dump. Probes must be added first; unknown ones are ignored."""
        for key in _COOK_SAVED:
            if key in data.get("cook", {}):
                setattr(self, key, data["cook"][key])
        for probe_id, saved in data.get("probes", {}).items():
            if probe := self.probes.get(probe_id):
                saved = _upgrade(saved)
                for target, keys, values in (
                    (probe, _PROBE_SAVED, saved),
                    (probe.high, _ALARM_SAVED, saved["high"]),
                    (probe.low, _ALARM_SAVED, saved["low"]),
                ):
                    for key in keys:
                        if key in values:
                            setattr(target, key, values[key])

    # Readings

    def sample(self, probe_id: str, value: float, at: float, now: float) -> list[Notify]:
        """Take a reading measured at `at`. Old and repeated readings are ignored."""
        p = self.probes[probe_id]
        at = min(at, now)
        if (p.last is not None and at <= p.last) or now - at > p.stale_after:
            return []

        gap = None if p.last is None else at - p.last
        if gap is not None and gap > p.stale_after:
            p.history.clear()  # a slope across a gap means nothing

        p.value, p.last, p.silent_told = value, at, False
        p.history.append((at, value))
        while p.history[0][0] < at - ROR_WINDOW:
            p.history.popleft()

        if not p.in_use:
            return []
        notes = self._check_start(p, now)
        if self.active:
            p.seen_in_cook = True
            p.hot_in_cook = p.hot_in_cook or value >= HOT
            p.cold_since = (p.cold_since or at) if value < COLD else None
        for alarm in p.alarms:
            notes += self._check_alarm(p, alarm, now)
        return notes + self._check_almost(p)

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

    def _check_start(self, p: Probe, now: float) -> list[Notify]:
        assert p.value is not None
        if p.value < REARM:
            p.start_ready = True
        if p.value < HOT or not p.start_ready:
            return []
        p.start_ready = False
        p.episode += 1
        if p.role is Role.MEAT and not p.high.armed:
            return [Notify(Kind.HOT_NO_ALARM, p.id, p.value)] if p.notify else []
        return self.start(now)

    def _check_alarm(self, p: Probe, alarm: Alarm, now: float) -> list[Notify]:
        """Trigger an armed alarm if the reading is past its target.

        It has to be "ready", which means it hasn't triggered since the reading was last on the
        safe side. That is saved, so a target reached during an outage or a restart still
        triggers, and one that has triggered doesn't do so again on every reading.
        """
        assert p.value is not None
        if not alarm.armed:
            return []
        past = alarm.past(p.value)
        if past < 0:
            alarm.since = None
            if past <= -HYSTERESIS:
                alarm.ready, alarm.far = True, False
                if p.role is Role.AMBIENT:
                    alarm.triggered = False  # back in range. Meat stays done when it cools
            return []
        if alarm.since is None:
            alarm.since = now
        far = past > alarm.window
        if alarm.ready:
            due = far or now - alarm.since >= alarm.delay
        else:  # it alerted for the time in the window, and now it's past the window too
            due = far and alarm.triggered and alarm.window > 0 and not alarm.far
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
        if p.role is not Role.MEAT or not alarm.armed or alarm.triggered or not self.almost_done:
            return []
        early = alarm.target - self.almost_degrees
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
            for alarm in p.alarms:
                if p.fresh(now):  # the time in the window can run out between two readings
                    notes += self._check_alarm(p, alarm, now)
                if (
                    alarm.triggered and self.reminders
                    and now - alarm.reminded >= self.reminder_every
                ):
                    alarm.reminded = now
                    if p.notify:
                        notes.append(self._alert(p, alarm, now, reminder=True))
        if not self.active:
            return notes

        gateway = self.gateway_ok(now)
        if gateway is False and not self.gateway_told:
            self.gateway_told = True
            age = None if self.gateway_last is None else now - self.gateway_last
            notes.append(Notify(Kind.GATEWAY_SILENT, age=age))
        elif gateway:
            self.gateway_told = False

        if gateway is not False:  # otherwise the gateway warning already covers it
            for p in self._in_cook():
                if p.notify and not p.fresh(now) and not p.silent_told:
                    p.silent_told = True
                    notes.append(
                        Notify(Kind.PROBE_SILENT, p.id, p.value, age=p.age(now))
                    )

        if reason := self._end_reason(now, gateway):
            self._finish(now)
            notes.append(Notify(Kind.COOK_ENDED, reason=reason))
        return notes

    def _in_cook(self) -> list[Probe]:
        """Return probes that have reported during this cook, not ones left in a drawer."""
        return [p for p in self.probes.values() if p.in_use and p.seen_in_cook]

    def _end_reason(self, now: float, gateway: bool | None) -> EndReason | None:
        assert self.started is not None
        used = self._in_cook()
        heard = [self.started, *(p.last for p in used if p.last is not None)]
        if self.gateway_last is not None:
            heard.append(self.gateway_last)
        if now - max(heard) >= OUTAGE_END:
            return EndReason.OUTAGE

        if self.alarm_used and not self._any_high_alarm():
            if self.alarms_off_since is None:
                self.alarms_off_since = now
            elif now - self.alarms_off_since >= NO_ALARM_END:
                return EndReason.ALARMS_OFF
        else:
            self.alarms_off_since = None

        # Meat decides when it's done. Without any, the ambient probes do.
        deciding = [p for p in used if p.role is Role.MEAT] or used
        if gateway is False or not any(p.hot_in_cook for p in deciding):
            return None  # an outage proves nothing, and cold meat hasn't cooked yet
        put_away = False
        for p in deciding:
            age = p.age(now)
            if age is not None and age >= SILENT_END:
                put_away = True
            elif not (
                p.fresh(now) and p.cold_since is not None and now - p.cold_since >= COLD_FOR
            ):
                return None
        return EndReason.PUT_AWAY if put_away else EndReason.COLD

    def _any_high_alarm(self) -> bool:
        return any(p.in_use and p.high.armed for p in self.probes.values())

    # Cooks

    def start(self, now: float) -> list[Notify]:
        """Start a cook, or resume one that ended too early."""
        if self.active:
            return []
        self.active = True
        self.started = now
        self.cook_id += 1
        self.alarm_used = self._any_high_alarm()
        self.alarms_off_since = None
        self.gateway_told = False
        for p in self.probes.values():
            fresh = p.fresh(now)
            p.seen_in_cook = fresh
            p.hot_in_cook = fresh and p.value is not None and p.value >= HOT
            p.cold_since = None
            p.silent_told = False
        return []

    def end(self, now: float) -> list[Notify]:
        """End the cook by hand: alarms disarmed, targets kept."""
        notes: list[Notify] = []
        for p in self.probes.values():
            for alarm in p.alarms:
                notes += self._change(p, alarm, now, armed=False)
        if self.active:
            self._finish(now)
        return notes

    def _finish(self, now: float) -> None:
        """End the cook but leave alarms alone, so ending wrongly can't silence one."""
        self.active = False
        for p in self.probes.values():
            # Reminders stop, except about a smoker that is still out of range
            if p.role is Role.MEAT or not p.fresh(now):
                for alarm in p.alarms:
                    alarm.triggered = False
            # If a probe that went quiet comes back hot, that is a cook again
            if not p.fresh(now):
                p.start_ready = True

    # Settings

    def set_high(
        self, probe_id: str, now: float,
        armed: bool | None = None, target: float | None = None,
    ) -> list[Notify]:
        """Change a high alarm. Arming one starts a cook."""
        p = self.probes[probe_id]
        notes = self._change(p, p.high, now, armed, target)
        if armed and p.in_use:
            self.alarm_used = True
            notes += self.start(now)
        return notes

    def set_low(
        self, probe_id: str, now: float,
        armed: bool | None = None, target: float | None = None,
    ) -> list[Notify]:
        """Change a low alarm. It waits until the probe has been above the target."""
        p = self.probes[probe_id]
        return self._change(p, p.low, now, armed, target)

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
            alarm.ready = current is not None and current > alarm.target
        notes = self._check_alarm(p, alarm, now) if current is not None and p.in_use else []
        if had_triggered and not alarm.triggered:
            notes.append(Notify(Kind.HANDLED, p.id, alarm=alarm.kind))
        return notes

    def _reset_almost(self, p: Probe, now: float) -> None:
        """Don't say "almost done" about meat that already was when this was set."""
        early = p.high.target - self.almost_degrees
        p.almost_ready = p.value is None or not p.fresh(now) or p.value < early

    def set_almost(
        self, now: float, on: bool | None = None, degrees: float | None = None
    ) -> None:
        """Change the "almost done" alert."""
        self.almost_done = self.almost_done if on is None else on
        self.almost_degrees = self.almost_degrees if degrees is None else degrees
        for p in self.probes.values():
            self._reset_almost(p, now)

    def set_in_use(self, probe_id: str, in_use: bool, now: float) -> list[Notify]:
        """Include or leave out a probe."""
        p = self.probes[probe_id]
        if in_use == p.in_use:
            return []
        p.in_use = in_use
        p.seen_in_cook = in_use and self.active and p.fresh(now)
        p.hot_in_cook = p.seen_in_cook and p.value is not None and p.value >= HOT
        p.cold_since = None
        notes: list[Notify] = []
        for alarm in p.alarms:
            notes += self._restart(p, alarm, now)
        if in_use and p.high.armed:
            notes += self.set_high(probe_id, now, armed=True)
        return notes

    def apply_master(self, now: float) -> list[Notify]:
        """Set and arm the master target on every meat probe in use, once."""
        notes: list[Notify] = []
        for p in self.probes.values():
            if p.in_use and p.role is Role.MEAT:
                notes += self.set_high(p.id, now, True, self.master_target)
        return notes

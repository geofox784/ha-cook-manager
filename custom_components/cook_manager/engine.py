"""Cooking logic. No Home Assistant imports, so whole cooks can be simulated in tests.

Feed it readings (`sample`), a clock (`tick`) and user changes (`set_*`, `start`, `end`).
Every call returns the effects the caller should carry out. Temperatures are in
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
NO_ALARM_END = 5 * 60  # grace period after the last high alarm is turned off
HYSTERESIS = 2.0
SPIKE = 30.0  # a meat reading can't really change this much within SPIKE_GAP
SPIKE_GAP = 120.0  # further apart than this, it could have
FAST_REMINDER = 6 * 3600

ROR_WINDOW = 10 * 60
ROR_MIN_SPAN = 4 * 60
ROR_MIN_SAMPLES = 4


class Role(StrEnum):
    """What a probe measures."""

    MEAT = "meat"
    AMBIENT = "ambient"


class Mode(StrEnum):
    """Polling modes."""

    FAST = "fast"
    MEDIUM = "medium"
    SLOW = "slow"


class Kind(StrEnum):
    """Things worth telling the user about."""

    HIGH_ALARM = "high_alarm"
    LOW_ALARM = "low_alarm"
    HOT_NO_ALARM = "hot_no_alarm"
    PROBE_SILENT = "probe_silent"
    GATEWAY_SILENT = "gateway_silent"
    COOK_ENDED = "cook_ended"
    FAST_REMINDER = "fast_reminder"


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


@dataclass(frozen=True)
class SetPolling:
    """Change how often the source polls."""

    mode: Mode


type Effect = Notify | SetPolling

_PROBE_SAVED = (
    "in_use", "notify", "high_enabled", "high_target", "high_armed",
    "low_enabled", "low_target", "low_armed", "value", "last", "start_armed",
    "seen_in_cook", "hot_in_cook", "cold_since", "silent_told", "episode",
)
_COOK_SAVED = (
    "active", "started", "cook_id", "alarm_used", "alarms_off_since", "mode",
    "fast_since", "fast_told", "gateway_told", "critical", "master_target",
)


@dataclass
class Probe:
    """One probe: its settings and what is known about it."""

    id: str
    role: Role = Role.MEAT
    in_use: bool = True
    notify: bool = True
    high_enabled: bool = False
    high_target: float = 203.0
    high_armed: bool = True
    low_enabled: bool = False
    low_target: float = 200.0
    low_armed: bool = False
    value: float | None = None
    last: float | None = None  # when `value` was measured
    start_armed: bool = True
    seen_in_cook: bool = False
    hot_in_cook: bool = False
    cold_since: float | None = None
    silent_told: bool = False
    episode: int = 0  # counts times it got hot, so old notifications can be told apart
    stale_after: float = 180.0
    jumped: bool = False  # the last reading was held back as a possible glitch
    history: deque[tuple[float, float]] = field(default_factory=deque)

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
        self.mode = Mode.SLOW
        self.fast_since: float | None = None
        self.fast_told = False
        self.remind_fast = True  # whether fast polling can use up a daily allowance
        self.gateway_told = False
        self.critical = False
        self.master_target = 203.0

    # Saving and restoring

    def dump(self) -> dict[str, Any]:
        """Return everything needed to carry on after a restart."""
        return {
            "cook": {key: getattr(self, key) for key in _COOK_SAVED},
            "probes": {
                p.id: {key: getattr(p, key) for key in _PROBE_SAVED}
                for p in self.probes.values()
            },
        }

    def load(self, data: dict[str, Any]) -> None:
        """Restore a dump. Probes must be added first; unknown ones are ignored."""
        for key in _COOK_SAVED:
            if key in data.get("cook", {}):
                setattr(self, key, data["cook"][key])
        self.mode = Mode(self.mode)
        for probe_id, saved in data.get("probes", {}).items():
            if probe := self.probes.get(probe_id):
                for key in _PROBE_SAVED:
                    if key in saved:
                        setattr(probe, key, saved[key])

    # Readings

    def sample(self, probe_id: str, value: float, at: float, now: float) -> list[Effect]:
        """Take a reading measured at `at`. Old and repeated readings are ignored."""
        p = self.probes[probe_id]
        at = min(at, now)
        if (p.last is not None and at <= p.last) or now - at > p.stale_after:
            return []

        gap = None if p.last is None else at - p.last
        if (
            p.role is Role.MEAT
            and p.value is not None
            and gap is not None
            and gap <= SPIKE_GAP
            and abs(value - p.value) > SPIKE
            and not p.jumped
        ):
            # A glitch lasts one reading, so believe a jump only once a second one shows it
            p.jumped = True
            return []
        if p.jumped or (gap is not None and gap > p.stale_after):
            p.history.clear()  # a slope across a jump or a gap means nothing
        p.jumped = False

        p.value, p.last, p.silent_told = value, at, False
        p.history.append((at, value))
        while p.history[0][0] < at - ROR_WINDOW:
            p.history.popleft()

        if not p.in_use:
            return []
        effects = self._check_start(p, now)
        if self.active:
            p.seen_in_cook = True
            p.hot_in_cook = p.hot_in_cook or value >= HOT
            p.cold_since = (p.cold_since or at) if value < COLD else None
        return effects + self._check_alarms(p)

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

    def _check_start(self, p: Probe, now: float) -> list[Effect]:
        assert p.value is not None
        if p.value < REARM:
            p.start_armed = True
        if p.value < HOT or not p.start_armed:
            return []
        p.start_armed = False
        p.episode += 1
        if self.active:
            return []
        if p.role is Role.MEAT and not p.high_enabled:
            return [Notify(Kind.HOT_NO_ALARM, p.id, p.value)] if p.notify else []
        return self.start(now)

    def _check_alarms(self, p: Probe) -> list[Effect]:
        """Sound each alarm once, when a fresh reading is past the target while armed.

        "Armed" means the probe has been on the safe side of this target since the alarm
        was set or last sounded. It is saved, so an alarm reached during an outage or a
        restart still sounds, while moving a target past the reading doesn't.
        """
        assert p.value is not None
        effects: list[Effect] = []
        if p.value >= p.high_target:
            if p.high_armed and p.high_enabled:
                effects.append(Notify(Kind.HIGH_ALARM, p.id, p.value, p.high_target))
            p.high_armed = False
        elif p.value <= p.high_target - HYSTERESIS:
            p.high_armed = True
        if p.role is Role.AMBIENT:
            if p.value <= p.low_target:
                if p.low_armed and p.low_enabled and self.active:
                    effects.append(Notify(Kind.LOW_ALARM, p.id, p.value, p.low_target))
                p.low_armed = False
            elif p.value >= p.low_target + HYSTERESIS:
                p.low_armed = True
        return effects if p.notify else []

    # The clock

    def tick(self, now: float) -> list[Effect]:
        """Check everything that depends on time passing. Call it every few seconds."""
        effects: list[Effect] = []
        if (
            self.remind_fast
            and not self.fast_told
            and self.fast_since is not None  # None unless polling is fast
            and now - self.fast_since >= FAST_REMINDER
        ):
            self.fast_told = True
            effects.append(Notify(Kind.FAST_REMINDER, age=now - self.fast_since))
        if not self.active:
            return effects

        gateway = self.gateway_ok(now)
        if gateway is False and not self.gateway_told:
            self.gateway_told = True
            age = None if self.gateway_last is None else now - self.gateway_last
            effects.append(Notify(Kind.GATEWAY_SILENT, age=age))
        elif gateway:
            self.gateway_told = False

        if gateway is not False:  # otherwise the gateway warning already covers it
            for p in self._in_cook():
                if p.notify and not p.fresh(now) and not p.silent_told:
                    p.silent_told = True
                    effects.append(
                        Notify(Kind.PROBE_SILENT, p.id, p.value, age=p.age(now))
                    )

        if reason := self._end_reason(now, gateway):
            effects += self._finish(now)
            effects.append(Notify(Kind.COOK_ENDED, reason=reason))
        return effects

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
        return any(p.in_use and p.high_enabled for p in self.probes.values())

    # Cooks

    def start(self, now: float) -> list[Effect]:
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
        return self.set_mode(Mode.FAST, now)

    def end(self, now: float) -> list[Effect]:
        """End the cook by hand: slow polling, alarms off, targets kept."""
        for p in self.probes.values():
            p.high_enabled = p.low_enabled = False
        return self._finish(now) if self.active else self.set_mode(Mode.SLOW, now)

    def _finish(self, now: float) -> list[Effect]:
        """End the cook but leave alarms alone, so ending wrongly can't silence one."""
        self.active = False
        for p in self.probes.values():
            # If a probe that went quiet comes back hot, that is a cook again
            if not p.fresh(now):
                p.start_armed = True
        return self.set_mode(Mode.SLOW, now)

    def set_mode(self, mode: Mode, now: float) -> list[Effect]:
        """Choose a polling mode. Doesn't affect the cook."""
        if mode is not Mode.FAST:
            self.fast_since = None
        elif self.mode is not Mode.FAST or self.fast_since is None:
            self.fast_since, self.fast_told = now, False
        self.mode = mode
        return [SetPolling(mode)]

    # Settings

    def set_high(
        self, probe_id: str, now: float,
        enabled: bool | None = None, target: float | None = None,
    ) -> list[Effect]:
        """Change a high alarm. Turning one on starts a cook."""
        p = self.probes[probe_id]
        if target is not None:
            p.high_target = target
        if enabled is not None:
            p.high_enabled = enabled
        p.high_armed = p.value is None or p.value < p.high_target
        if not (enabled and p.in_use):
            return []
        self.alarm_used = True
        return self.start(now)

    def set_low(
        self, probe_id: str, enabled: bool | None = None, target: float | None = None
    ) -> None:
        """Change a low alarm. It waits until the probe has been above the target."""
        p = self.probes[probe_id]
        if target is not None:
            p.low_target = target
        if enabled is not None:
            p.low_enabled = enabled
        p.low_armed = p.value is not None and p.value > p.low_target

    def set_in_use(self, probe_id: str, in_use: bool, now: float) -> list[Effect]:
        """Include or leave out a probe."""
        p = self.probes[probe_id]
        p.in_use = in_use
        p.seen_in_cook = in_use and self.active and p.fresh(now)
        p.hot_in_cook = p.seen_in_cook and p.value is not None and p.value >= HOT
        p.cold_since = None
        if in_use and p.high_enabled:
            return self.set_high(probe_id, now, enabled=True)
        return []

    def apply_master(self) -> None:
        """Copy the master target to every meat probe in use, once."""
        for p in self.probes.values():
            if p.in_use and p.role is Role.MEAT:
                p.high_target = self.master_target
                p.high_armed = p.value is None or p.value < p.high_target

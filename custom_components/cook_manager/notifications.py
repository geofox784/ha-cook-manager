"""Phone notifications and their buttons."""

from __future__ import annotations

import asyncio
import logging
import re
from typing import TYPE_CHECKING, Any

from homeassistant.core import Event, callback

from .engine import MODES, EndReason, Kind, Mode, Notify, Probe, Role
from .settings import LOWEST_TARGET, Level, What, from_shown, to_shown

if TYPE_CHECKING:
    from .manager import Manager

_LOGGER = logging.getLogger(__name__)

ACTION_EVENT = "mobile_app_notification_action"
_PREFIX = "COOKMANAGER"

_ICONS = {
    Kind.HIGH_ALARM: "mdi:thermometer-alert",
    Kind.LOW_ALARM: "mdi:thermometer-low",
    Kind.ALMOST_DONE: "mdi:thermometer-chevron-up",
    Kind.TOO_HOT: "mdi:fire-alert",
    Kind.HOT_NO_ALARM: "mdi:thermometer-plus",
    Kind.PROBE_SILENT: "mdi:signal-off",
    Kind.GATEWAY_SILENT: "mdi:router-wireless-off",
    Kind.ALL_SILENT: "mdi:router-wireless-off",
    Kind.MODE_MISMATCH: "mdi:timer-alert-outline",
    Kind.LOW_BATTERY: "mdi:battery-alert-variant-outline",
    Kind.COOK_ENDED: "mdi:grill-outline",
    Kind.COOK_RESUMED: "mdi:grill",
}
# Which setting decides how each is sent. Triggered alarms depend on the probe's role, and
# a probe that is too hot has its own setting
_SETTINGS = {
    Kind.ALMOST_DONE: "almost_done",
    Kind.HOT_NO_ALARM: "hot_no_alarm",
    Kind.PROBE_SILENT: "probe_silent",
    Kind.GATEWAY_SILENT: "gateway",
    Kind.ALL_SILENT: "gateway",
    Kind.MODE_MISMATCH: "mode",
    Kind.LOW_BATTERY: "battery",
    Kind.COOK_ENDED: "cook_ended",
    Kind.COOK_RESUMED: "cook_resumed",
}
# What should arrive at once, even on a phone that is asleep
_URGENT = (
    Kind.HIGH_ALARM, Kind.LOW_ALARM, Kind.ALMOST_DONE, Kind.TOO_HOT,
    Kind.PROBE_SILENT, Kind.GATEWAY_SILENT, Kind.ALL_SILENT,
)
MODE_NAMES = {Mode.RFX_1: "1°", Mode.RFX_1_5: "1.5°", Mode.RFX_3: "3°"}
_REASONS = {
    EndReason.COLD: "All probes have cooled down.",
    EndReason.PUT_AWAY: "The probes have stopped reporting.",
    EndReason.BY_HAND: "You ended it from an alert.",
}


def _ago(seconds: float | None) -> str:
    if seconds is None:
        return "a while"
    if seconds >= 7200:
        return f"{round(seconds / 3600, 1):g} hours"
    return f"{round(seconds)} seconds" if seconds < 120 else f"{round(seconds / 60)} min"


class Notifications:
    """Builds and sends notifications, and carries out their buttons."""

    def __init__(self, manager: Manager) -> None:
        """Remember the manager."""
        self.manager = manager

    async def async_send(self, note: Notify, problem: str = "") -> None:
        """Send a notification to every chosen phone, starting with what went wrong."""
        if note.kind is Kind.HANDLED:
            assert note.about
            await self._send({
                "message": "clear_notification",
                "data": {"tag": self._tag(note.about, note.probe_id)},
            })
            return
        level = self._level(note)
        if level is Level.OFF:
            return
        title, message, buttons = self._content(note)
        data: dict[str, Any] = {
            "tag": self._tag(note.kind, note.probe_id),
            "group": "cook_manager",
            "notification_icon": _ICONS[note.kind],
            "actions": [
                {"action": f"{_PREFIX}_{verb}_{token}", "title": text}
                | (self._typing if verb == "SETALARM" else {})
                for verb, token, text in buttons
            ],
        }
        if level is Level.CRITICAL or note.kind in _URGENT:
            data |= {"ttl": 0, "priority": "high"}
        if level is Level.CRITICAL:
            # iPhone, then Android: sound even in silent mode or Do Not Disturb
            volume = self.manager.engine.settings.critical_volume / 100
            data["push"] = {
                "interruption-level": "critical",
                "sound": {"name": "default", "critical": 1, "volume": volume},
            }
            data["channel"] = "alarm_stream"
        elif note.kind in _URGENT:
            data["push"] = {"interruption-level": "time-sensitive"}
        await self._send({"title": title, "message": problem + message, "data": data})

    @property
    def _typing(self) -> dict[str, str]:
        """Return what makes a button ask for a temperature. Android only needs the first."""
        unit = self.manager.hass.config.units.temperature_unit
        return {
            "behavior": "textInput",
            "textInputButtonTitle": "Set",
            "textInputPlaceholder": f"Temperature in {unit}",
        }

    def _level(self, note: Notify) -> Level:
        """Return how the user wants to get this kind of alert."""
        engine = self.manager.engine
        if setting := _SETTINGS.get(note.kind):
            return engine.settings.level(setting)
        assert note.probe_id
        if note.kind is Kind.TOO_HOT:
            return self.manager.limit_level(note.probe_id)
        return engine.settings.level(engine.probes[note.probe_id].role)

    @staticmethod
    def _tag(kind: Kind, probe_id: str | None) -> str:
        """Return what decides which earlier notification a new one replaces."""
        if kind is Kind.ALMOST_DONE:
            kind = Kind.HIGH_ALARM  # the alarm itself takes its place
        if kind is Kind.COOK_RESUMED:
            kind, probe_id = Kind.COOK_ENDED, None  # which it undoes
        return f"cook_manager_{kind}_{probe_id or ''}"

    async def _send(self, content: dict[str, Any]) -> None:
        """Send to all phones at once, so one that fails or is slow doesn't hold up the others.

        A phone that is off still has its old notifications cleared.
        """
        clear = content["message"] == "clear_notification"
        await asyncio.gather(*(
            self._send_one(service.removeprefix("notify."), content)
            for service in self.manager.phones
            if clear or service not in self.manager.phones_off
        ))

    async def _send_one(self, service: str, content: dict[str, Any]) -> None:
        hass = self.manager.hass
        if not hass.services.has_service("notify", service):
            _LOGGER.warning("Can't notify: notify.%s doesn't exist", service)
            return
        try:
            await hass.services.async_call("notify", service, content, blocking=True)
        except Exception:
            _LOGGER.exception("Sending to notify.%s failed", service)

    def _content(self, note: Notify) -> tuple[str, str, list[tuple[str, str, str]]]:
        """Return the title, message and (verb, token, text) buttons."""
        manager = self.manager
        engine = manager.engine
        name = manager.probe_name(note.probe_id) if note.probe_id else ""
        cook = str(engine.cook_id)
        end: list[tuple[str, str, str]] = []
        if engine.active:
            alarm = {Kind.HIGH_ALARM: "high", Kind.LOW_ALARM: "low"}.get(note.kind)
            token = f"{cook}_{note.probe_id}_{alarm}" if alarm else cook
            end = [("ENDCOOK", token, "End cook")]
        show = manager.format_temperature
        match note.kind:
            case Kind.HIGH_ALARM | Kind.LOW_ALARM:
                return self._alarm_content(note, name, end)
            case Kind.ALMOST_DONE:
                return (
                    f"{name} is almost done",
                    f"It's at {show(note.value)}, close to its {show(note.target)} target.",
                    [],
                )
            case Kind.TOO_HOT:
                return (
                    f"{name}: max temperature exceeded",
                    f"The probe's hottest sensor is at {show(note.value)}, and it can take "
                    f"{show(note.target)}. Move it somewhere cooler to avoid damage.",
                    [],
                )
            case Kind.HOT_NO_ALARM:
                assert note.probe_id
                probe = engine.probes[note.probe_id]
                token = f"{note.probe_id}_{probe.episode}"
                return (
                    f"{name} is heating up",
                    f"It's at {show(note.value)} with no alarm. Would you like to set a high alarm"
                    f"{', or just start a cook' * (not end)}?",
                    [("SETALARM", token, "Set high alarm"),
                     *([] if end else [("STARTCOOK", token, "Start cook")])],
                )
            case Kind.PROBE_SILENT:
                return (
                    f"{name} stopped reporting",
                    f"The last reading was {show(note.value)}, {_ago(note.age)} ago. "
                    "Its alarm can't sound until it's back.",
                    end,
                )
            case Kind.GATEWAY_SILENT:
                return (
                    "Lost contact with the gateway",
                    f"Nothing for {_ago(note.age)}. Alarms can't sound until it's back. "
                    "Check its power and Wi-Fi.",
                    end,
                )
            case Kind.ALL_SILENT:
                return (
                    "All probes stopped reporting",
                    f"Nothing for {_ago(note.age)}. Alarms can't sound until they're back. "
                    "Check the power and Wi-Fi of whatever receives them.",
                    end,
                )
            case Kind.MODE_MISMATCH:
                assert note.probe_id and note.mode
                looks, every = MODE_NAMES[note.mode], round(MODES[note.mode][0])
                probe = engine.probes[note.probe_id]
                return (
                    f"{name} looks like it's in {looks} mode",
                    f"It reports about every {every if every < 120 else every // 60} "
                    f"{'seconds' if every < 120 else 'minutes'}, but its dropout alert is set for "
                    f"{MODE_NAMES.get(probe.mode, 'another')} mode. Switching "
                    + ("makes that alert come sooner."
                       if MODES[note.mode][1] < probe.silent_after else "avoids false alerts."),
                    [("SETMODE", f"{note.probe_id}_{note.mode}", f"Switch to {looks} mode")],
                )
            case Kind.LOW_BATTERY:
                level = f"{note.value:.0f}%"
                if note.probe_id:
                    return (
                        f"{name} has a low battery",
                        f"It's at {level}. Its alarms can't sound once it's empty.",
                        [],
                    )
                return (
                    "The gateway has a low battery",
                    f"It's at {level}. Plug it in: no alarm can sound once it's empty.",
                    [],
                )
            case Kind.COOK_ENDED:
                assert note.reason
                if note.reason is EndReason.ALARMS_OFF:
                    reason = "All alarms were disarmed."
                    if wait := engine.settings.no_alarm_end / 60:
                        minutes = "minute" if wait == 1 else "minutes"
                        reason = f"All alarms have been disarmed for {wait:g} {minutes}."
                else:
                    reason = _REASONS.get(note.reason) or (
                        f"Nothing has been heard for {_ago(engine.settings.outage_end)}."
                    )
                return (
                    "Cook ended",
                    f"{reason} " + (
                        "Every alarm is now disarmed. Undo brings back the cook and its alarms."
                        if engine.ended and engine.ended["alarms"]
                        else "Undo brings back the cook."
                    ),
                    [("UNDOEND", cook, "Undo")],
                )
            case Kind.COOK_RESUMED:
                return (
                    "Cook resumed",
                    f"{name} is reporting again, at {show(note.value)}. "
                    "The cook and its alarms are back.",
                    end,
                )

    def _alarm_content(
        self, note: Notify, name: str, end: list[tuple[str, str, str]]
    ) -> tuple[str, str, list[tuple[str, str, str]]]:
        """Describe a triggered alarm, or remind about one."""
        assert note.probe_id
        show = self.manager.format_temperature
        probe = self.manager.engine.probes[note.probe_id]
        high = note.kind is Kind.HIGH_ALARM
        alarm = probe.high if high else probe.low
        token = f"{note.probe_id}_{'high' if high else 'low'}_{alarm.number}"
        buttons = list(end)
        if probe.role is Role.MEAT:
            step = to_shown(
                What.DIFFERENCE, self.manager.engine.settings.raise_by, self.manager.celsius
            )
            unit = self.manager.hass.config.units.temperature_unit
            buttons.append(("RAISE", token, f"+{step:g} {unit}"))
            message = f"It reached its {show(note.target)} target."
        else:
            limit = f"its {'high' if high else 'low'} limit of {show(note.target)}"
            waited = f" for {_ago(note.past_for)}" if note.past_for >= 60 else ""
            if note.value is not None and alarm.past(note.value) >= 0:
                message = f"It {'reached' if high else 'dropped to'} {limit}"
                message += f", and has been too {'hot' if high else 'cold'}{waited}." * bool(waited)
                message = message.removesuffix(".") + "."
            else:
                message = f"It's been in the warning zone{waited}, close to {limit}."
        buttons.append(("DISARM", token, "Disarm this alarm"))
        title = f"{name} is at {show(note.value)}"
        if note.age is not None:
            title = f"{name} was at {show(note.value)}"
            message += f" It last reported {_ago(note.age)} ago."
        if note.reminder:
            message = f"Reminder: {message[0].lower()}{message[1:]}"
        return title, message, buttons

    @callback
    def handle_action(self, event: Event) -> None:
        """Carry out a button, if it still makes sense."""
        parts = str(event.data.get("action", "")).split("_")
        if len(parts) < 3 or parts[0] != _PREFIX:
            return
        verb, token = parts[1], parts[2:]
        manager, engine = self.manager, self.manager.engine
        this_cook = token[0] == str(engine.cook_id)
        now = manager.now()

        if verb == "ENDCOOK" and this_cook and engine.active:
            probe = engine.probes.get(token[1]) if len(token) == 3 else None
            alarm = probe and (probe.high if token[2] == "high" else probe.low)
            manager.apply(engine.end_from_alert(now, alarm))
        elif verb == "UNDOEND" and this_cook and not engine.active:
            manager.apply(engine.undo_end(now))
        elif verb == "SETMODE" and token[0] in engine.probes:
            mode = Mode("_".join(token[1:]))
            if engine.probes[token[0]].suggested is mode:  # or it's an old notification
                manager.apply(engine.set_mode(token[0], mode))
        elif verb in ("RAISE", "DISARM") and len(token) == 3:
            probe = engine.probes.get(token[0])
            alarm = probe and (probe.high if token[1] == "high" else probe.low)
            # The number changes with the alarm, so tapping twice or on two phones counts once
            if not probe or not alarm or not alarm.armed or str(alarm.number) != token[2]:
                _LOGGER.debug("Ignoring an old notification button")
            elif verb == "RAISE":
                target = alarm.target + engine.settings.raise_by
                manager.apply(engine.set_high(probe.id, now, True, target))
            elif alarm is probe.high:
                manager.apply(engine.set_high(probe.id, now, armed=False))
            else:
                manager.apply(engine.set_low(probe.id, now, armed=False))
        elif verb in ("SETALARM", "STARTCOOK") and len(token) == 2:
            probe = engine.probes.get(token[0])
            if not probe or str(probe.episode) != token[1] or probe.start_ready:
                _LOGGER.debug("Ignoring an old notification button")
            elif verb == "SETALARM" and not probe.high.armed:
                self._set_typed(probe, str(event.data.get("reply_text") or ""))
            elif verb == "STARTCOOK" and not engine.active:
                manager.apply(engine.start(now))

    @callback
    def _set_typed(self, probe: Probe, text: str) -> None:
        """Arm a probe's high alarm at the temperature typed in an alert, or ask again."""
        manager, celsius = self.manager, self.manager.celsius
        most = manager.engine.settings.max_target
        number = re.search(r"-?\d+(?:[.,]\d+)?", text)
        typed = float(number[0].replace(",", ".")) if number else 0.0
        target = from_shown(What.TEMPERATURE, typed, celsius)
        if number and LOWEST_TARGET <= target <= most:
            manager.apply(manager.engine.set_high(probe.id, manager.now(), True, target))
            return
        show = manager.format_temperature
        problem = f"Enter a temperature from {show(LOWEST_TARGET)} to {show(most)}. "
        note = Notify(Kind.HOT_NO_ALARM, probe.id, probe.value)
        manager.hass.async_create_task(self.async_send(note, problem))

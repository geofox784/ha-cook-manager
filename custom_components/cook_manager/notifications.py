"""Phone notifications and their buttons."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from homeassistant.core import Event, callback

from .const import CONF_NOTIFY, FREE_REQUESTS_PER_DAY
from .engine import EndReason, Kind, Mode, Notify

if TYPE_CHECKING:
    from .manager import Manager

_LOGGER = logging.getLogger(__name__)

ACTION_EVENT = "mobile_app_notification_action"
_PREFIX = "COOKMANAGER"

_ICONS = {
    Kind.HIGH_ALARM: "mdi:thermometer-alert",
    Kind.LOW_ALARM: "mdi:thermometer-low",
    Kind.HOT_NO_ALARM: "mdi:thermometer-plus",
    Kind.PROBE_SILENT: "mdi:signal-off",
    Kind.GATEWAY_SILENT: "mdi:router-wireless-off",
    Kind.COOK_ENDED: "mdi:grill-outline",
    Kind.FAST_REMINDER: "mdi:timer-alert-outline",
}
_REASONS = {
    EndReason.COLD: "All probes have cooled down.",
    EndReason.PUT_AWAY: "The probes have stopped reporting.",
    EndReason.ALARMS_OFF: "All high alarms are off.",
    EndReason.OUTAGE: "Nothing has been heard for two hours.",
}


def _ago(seconds: float | None) -> str:
    return "a while" if seconds is None else f"{max(1, round(seconds / 60))} min"


class Notifications:
    """Builds and sends notifications, and carries out their buttons."""

    def __init__(self, manager: Manager) -> None:
        """Remember the manager."""
        self.manager = manager

    async def async_send(self, note: Notify) -> None:
        """Send a notification to every chosen phone."""
        title, message, buttons = self._content(note)
        hass = self.manager.hass
        data: dict[str, Any] = {
            "tag": f"cook_manager_{note.kind}_{note.probe_id or ''}",
            "group": "cook_manager",
            "notification_icon": _ICONS[note.kind],
            "actions": [
                {"action": f"{_PREFIX}_{verb}_{token}", "title": text}
                for verb, token, text in buttons
            ],
        }
        if note.kind in (Kind.HIGH_ALARM, Kind.LOW_ALARM):
            data |= {"ttl": 0, "priority": "high"}
            if self.manager.engine.critical:
                # iPhone, then Android: sound even in silent mode or Do Not Disturb
                data["push"] = {
                    "interruption-level": "critical",
                    "sound": {"name": "default", "critical": 1, "volume": 1.0},
                }
                data["channel"] = "alarm_stream"
            else:
                data["push"] = {"interruption-level": "time-sensitive"}
        for service in self.manager.entry.options.get(CONF_NOTIFY, []):
            service = service.removeprefix("notify.")
            if not hass.services.has_service("notify", service):
                _LOGGER.warning("Can't notify: notify.%s doesn't exist", service)
                continue
            try:
                await hass.services.async_call(
                    "notify", service,
                    {"title": title, "message": message, "data": data}, blocking=True,
                )
            except Exception:  # one phone failing must not stop the others
                _LOGGER.exception("Sending to notify.%s failed", service)

    def _content(self, note: Notify) -> tuple[str, str, list[tuple[str, str, str]]]:
        """Return the title, message and (verb, token, text) buttons."""
        manager = self.manager
        engine = manager.engine
        name = manager.probe_name(note.probe_id) if note.probe_id else ""
        cook = str(engine.cook_id)
        show = manager.format_temperature
        match note.kind:
            case Kind.HIGH_ALARM:
                return (
                    f"{name} is at {show(note.value)}",
                    f"It reached its {show(note.target)} target.",
                    [("ENDCOOK", cook, "End Cook")],
                )
            case Kind.LOW_ALARM:
                return (
                    f"{name} dropped to {show(note.value)}",
                    f"It fell to its {show(note.target)} low alarm.",
                    [("ENDCOOK", cook, "End Cook")],
                )
            case Kind.HOT_NO_ALARM:
                assert note.probe_id
                probe = engine.probes[note.probe_id]
                token = f"{note.probe_id}_{probe.episode}"
                return (
                    f"{name} is heating up",
                    f"It's at {show(note.value)}. Would you like to set a high alarm at "
                    f"{show(probe.high_target)}, or just start fast updates?",
                    [("SETALARM", token, "Set High Alarm"),
                     ("FASTUPDATES", token, "Start Fast Updates")],
                )
            case Kind.PROBE_SILENT:
                return (
                    f"{name} stopped reporting",
                    f"The last reading was {show(note.value)}, {_ago(note.age)} ago. "
                    "Its alarm can't sound until it's back.",
                    [],
                )
            case Kind.GATEWAY_SILENT:
                return (
                    "Lost contact with the gateway",
                    f"Nothing for {_ago(note.age)}. Alarms can't sound until it's back. "
                    "Check its power and Wi-Fi.",
                    [("ENDCOOK", cook, "End Cook")],
                )
            case Kind.COOK_ENDED:
                assert note.reason
                return (
                    "End of cook detected",
                    f"{_REASONS[note.reason]} Switching to slow polling.",
                    [("RESUME", cook, "Resume Cooking")],
                )
            case Kind.FAST_REMINDER:
                hours = FREE_REQUESTS_PER_DAY * manager.entry.options[Mode.FAST] / 3600
                return (
                    "Still on fast polling",
                    "It's been six hours. On ThermoWorks' free plan, a day's requests last about "
                    f"{hours:.0f} hours at this speed.",
                    [("MEDIUM", cook, "Switch to Medium"), ("SLOW", cook, "Switch to Slow")],
                )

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
            manager.apply(engine.end(now))
        elif verb == "RESUME" and this_cook and not engine.active:
            manager.apply(engine.start(now))
        elif verb in ("MEDIUM", "SLOW") and this_cook and engine.mode is Mode.FAST:
            manager.apply(engine.set_mode(Mode(verb.lower()), now))
        elif verb in ("SETALARM", "FASTUPDATES") and len(token) == 2:
            probe = engine.probes.get(token[0])
            if not probe or str(probe.episode) != token[1] or probe.start_armed:
                _LOGGER.debug("Ignoring an old notification button")
            elif verb == "SETALARM" and not probe.high_enabled:
                manager.apply(engine.set_high(probe.id, now, enabled=True))
            elif verb == "FASTUPDATES" and not engine.active:
                manager.apply(engine.start(now))

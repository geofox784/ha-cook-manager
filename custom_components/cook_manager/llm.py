"""Tools for AI assistants: see the cook, set alarms, and start or end a cook.

Home Assistant finds this file by its name and offers the tools to every assistant that may
control devices: Assist with an AI model, and others through the MCP server. As with the rest of
Home Assistant, an assistant only gets what the user exposed to it:

- a probe can be seen if any of its Cook Manager entities is exposed
- its alarm can be changed if the alarm's switch or temperature is exposed
- a cook can be started or ended if that button is exposed
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import datetime
from typing import Any

import probatio as vol
from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.components.homeassistant import async_should_expose
from homeassistant.components.llm import LLMTools
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.llm import (
    LLM_API_ASSIST,
    LLMContext,
    Tool,
    ToolAnnotations,
    ToolInput,
    ToolResult,
)
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .engine import Alarm, Notify, Probe, Role
from .manager import Manager, running_manager
from .settings import What, from_shown, to_shown

PROMPT = (
    "Cook Manager watches the temperature probes in the user's food, smoker, grill or oven. "
    f"For questions about food that is cooking or those probes, call {DOMAIN}__get_status, even "
    "if you called it before, because temperatures change. If a probe isn't reporting, say so, "
    "and never give its last temperature as the current one. After you change something, tell "
    "the user what the result says, including any warnings."
)


class _Access:
    """What the user lets one assistant see and change."""

    def __init__(self, hass: HomeAssistant, manager: Manager, assistant: str) -> None:
        """Look up which of our entities are exposed to the assistant."""
        self.hass = hass
        self.manager = manager
        registry = er.async_get(hass)
        entries = [
            entry for entry in er.async_entries_for_config_entry(registry, manager.entry.entry_id)
            if not entry.disabled_by and async_should_expose(hass, assistant, entry.entity_id)
        ]
        self._entity_ids = {entry.unique_id: entry.entity_id for entry in entries}
        devices = {entry.device_id for entry in entries}
        self.any = bool(entries)
        self.names: dict[str, str] = {}  # of the probes that can be seen, by id
        for probe_id in manager.subentries:
            device = dr.async_get(hass).async_get_device_by_identifier(
                (DOMAIN, probe_id), manager.entry.entry_id
            )
            if device is None or device.id not in devices:
                continue
            name = plain = device.name_by_user or manager.probe_name(probe_id)
            number = 1
            while name in self.names.values():
                number += 1
                name = f"{plain} {number}"
            self.names[probe_id] = name

    def button(self, key: str) -> str | None:
        """Return the entity id of a button for the whole cook, if it's exposed."""
        return self._entity_ids.get(f"{self.manager.entry.entry_id}_{key}")

    def alarm(self, probe_id: str, side: str) -> str | None:
        """Return the entity id of what controls an alarm, if that is exposed."""
        return (
            self._entity_ids.get(f"{probe_id}_{side}_alarm")
            or self._entity_ids.get(f"{probe_id}_{side}_target")
        )

    def alarms(self, side: str) -> dict[str, str]:
        """Return the names of the probes whose high or low alarm can be changed, by id."""
        return {i: name for i, name in self.names.items() if self.alarm(i, side)}


def _time(at: float) -> str:
    return dt_util.as_local(datetime.fromtimestamp(at, dt_util.UTC)).isoformat(timespec="seconds")


def _alarm_status(manager: Manager, alarm: Alarm) -> dict[str, Any]:
    return {
        "temperature": to_shown(What.TEMPERATURE, alarm.target, manager.celsius),
        "armed": alarm.armed,
        "triggered": alarm.triggered,
    }


def _probe_status(manager: Manager, probe: Probe, name: str, now: float) -> dict[str, Any]:
    celsius = manager.celsius
    reporting = manager.engine.connected(probe, now)
    status: dict[str, Any] = {
        "name": name,
        "measures": "food" if probe.role is Role.MEAT else "smoker, grill or oven air",
        "reporting": reporting,
    }
    if not probe.in_use:
        status["in_use"] = False
    if probe.value is not None and probe.last is not None:
        value = to_shown(What.TEMPERATURE, probe.value, celsius)
        if reporting:
            status["temperature"] = value
        else:
            status["last_known_temperature"] = value
        status["measured_at"] = _time(probe.last)
    if (rate := manager.engine.rate(probe, now)) is not None:
        status["change_per_hour"] = to_shown(What.DIFFERENCE, rate, celsius)
    status["high_alarm"] = _alarm_status(manager, probe.high)
    if probe.role is Role.AMBIENT:
        status["low_alarm"] = _alarm_status(manager, probe.low)
    if probe.limit is not None:
        status["too_hot_for_the_probe"] = probe.too_hot
    warnings = []
    if probe.armed:
        if not manager.alarm_reaches_phone(probe):
            warnings.append(
                "No phone will be notified, because none was chosen or these alerts are turned off"
            )
        if not probe.in_use:
            warnings.append("Its alarms don't work while its In use switch is off")
        elif not reporting:
            warnings.append("It isn't reporting, so its alarms can't trigger until it does")
    if warnings:
        status["warnings"] = warnings
    return status


def _status(access: _Access) -> dict[str, Any]:
    """Return everything the assistant may see."""
    manager, now = access.manager, access.manager.now()
    engine = manager.engine
    cook: dict[str, Any] = {"active": engine.active}
    if engine.started is not None:
        cook["started"] = _time(engine.started)
        if engine.active:
            cook["minutes_so_far"] = round((now - engine.started) / 60)
    if engine.ended:
        cook["ended"] = _time(engine.ended["at"])
        cook["end_can_be_undone"] = engine.can_undo(now)
    status: dict[str, Any] = {
        "temperature_unit": "°C" if manager.celsius else "°F",
        "cook": cook,
        "probes": [
            _probe_status(manager, engine.probes[i], name, now)
            for i, name in access.names.items()
        ],
    }
    if (gateway := engine.gateway_ok(now)) is not None:
        status["gateway_reporting"] = gateway
    return status


class _CookTool(Tool):
    """A tool of ours."""

    integration = DOMAIN

    @staticmethod
    def _access(hass: HomeAssistant, llm_context: LLMContext) -> _Access:
        """Return what is allowed now, which can have changed since the tool was offered."""
        if (manager := running_manager(hass)) is None:
            raise HomeAssistantError("Cook Manager isn't running")
        return _Access(hass, manager, llm_context.assistant)

    @staticmethod
    async def _check_control(
        hass: HomeAssistant, llm_context: LLMContext, entity_ids: Iterable[str | None]
    ) -> None:
        """Refuse what isn't exposed, or what the person asking may not do by hand either."""
        context = llm_context.context
        user = None
        if context and context.user_id:
            user = await hass.auth.async_get_user(context.user_id)
            if user is None:
                raise Unauthorized(context=context)
        for entity_id in entity_ids:
            if entity_id is None:
                raise HomeAssistantError("The user hasn't exposed this to you in Home Assistant")
            if user and not user.permissions.check_entity(entity_id, POLICY_CONTROL):
                raise Unauthorized(
                    context=context, entity_id=entity_id, permission=POLICY_CONTROL
                )


class GetStatusTool(_CookTool):
    """Show the cook and the probes."""

    name = f"{DOMAIN}__get_status"
    title = "Get cook status"
    description = (
        "Get the current temperature of each food, smoker, grill or oven probe, how fast it is "
        "changing, the temperature each alarm is set to and whether it is armed or triggered, "
        "and whether a cook is running and since when. An armed alarm is watching. A "
        "triggered one has reached its temperature and hasn't been dealt with. An alarm's "
        "temperature is also called its target."
    )
    annotations = ToolAnnotations(
        read_only=True, destructive=False, idempotent=True, open_world=False
    )

    async def async_call(
        self, hass: HomeAssistant, tool_input: ToolInput, llm_context: LLMContext
    ) -> ToolResult:
        """Return the status."""
        self.parameters(tool_input.tool_args)
        return ToolResult(data=_status(self._access(hass, llm_context)))


class SetAlarmTool(_CookTool):
    """Set, arm or disarm an alarm on one or more probes."""

    name = f"{DOMAIN}__set_alarm"
    title = "Set probe alarm"
    annotations = ToolAnnotations(idempotent=True, open_world=False)

    def __init__(self, access: _Access) -> None:
        """Offer the probes and temperatures that are allowed."""
        manager = access.manager
        unit = "°C" if manager.celsius else "°F"
        low_names = list(access.alarms("low").values())
        names = list(dict.fromkeys([*access.alarms("high").values(), *low_names]))
        self.description = (
            "Set the temperature of an alarm, also called its target, and arm it, or disarm it, on "
            "one or more probes. Arming an alarm also starts a cook, and one whose temperature has "
            "already been reached triggers at once. Changing an alarm that is triggered also stops "
            "its reminders. Only disarm an alarm when the user asks for that."
        )
        lowest, highest = self._range(manager)
        sides = ["high"]
        about_side = "The high alarm triggers when the probe rises to the alarm's temperature."
        if low_names:
            sides.append("low")
            about_side += (
                " The low alarm is for when a smoker, grill or oven gets too cold, and only "
                f"these have one: {', '.join(low_names)}. Their alarms can also trigger a little "
                "before that, when the temperature stays in the warning zone next to it."
            )
        self.parameters = vol.Schema({
            vol.Required("probes", description="The names of the probes to change"): vol.All(
                [vol.In(names)], vol.Length(min=1)
            ),
            vol.Optional("alarm", default="high", description=about_side): vol.In(sides),
            vol.Optional(
                "temperature",
                description=f"The new temperature in {unit}. Leave it out to keep the current one",
            ): vol.All(vol.Coerce(float), vol.Range(min=lowest, max=highest)),
            vol.Optional(
                "armed", default=True, description="True to arm the alarm, false to disarm it"
            ): bool,
        })

    @staticmethod
    def _range(manager: Manager) -> tuple[float, float]:
        highest = manager.engine.settings.max_target
        low, high = (to_shown(What.TEMPERATURE, n, manager.celsius) for n in (32.0, highest))
        return low, high

    async def async_call(
        self, hass: HomeAssistant, tool_input: ToolInput, llm_context: LLMContext
    ) -> ToolResult:
        """Change the alarms, all or none of them."""
        data = self.parameters(tool_input.tool_args)
        access = self._access(hass, llm_context)
        manager, side, armed = access.manager, data["alarm"], data["armed"]
        ids = {name: i for i, name in access.alarms(side).items()}
        if missing := [name for name in data["probes"] if name not in ids]:
            raise HomeAssistantError(f"You can't change a {side} alarm on {', '.join(missing)}")
        probe_ids = list(dict.fromkeys(ids[name] for name in data["probes"]))
        await self._check_control(hass, llm_context, [access.alarm(i, side) for i in probe_ids])
        if armed and (unused := [
            access.names[i] for i in probe_ids if not manager.engine.probes[i].in_use
        ]):
            raise HomeAssistantError(
                f"Nothing was changed. The In use switch is off for {', '.join(unused)}, so an "
                "alarm wouldn't work. The user can turn it on in Home Assistant"
            )
        target = None
        if "temperature" in data:
            target = from_shown(What.TEMPERATURE, data["temperature"], manager.celsius)
        change = manager.engine.set_high if side == "high" else manager.engine.set_low
        probes = [manager.engine.probes[i] for i in probe_ids]
        if crossed := [
            access.names[p.id] for p in probes
            if manager.engine.crosses(p, getattr(p, side), armed, target)
        ]:
            raise HomeAssistantError(
                "Nothing was changed. The high alarm has to be above the low alarm, which it "
                f"wouldn't be for {', '.join(crossed)}"
            )
        for probe_id in probe_ids:
            manager.apply(change(probe_id, manager.now(), armed, target))
        return ToolResult(data=_status(access))


class _ButtonTool(_CookTool):
    """Does the same as one of the buttons."""

    buttons: tuple[str, ...]  # exposing any of these is enough

    def _refuse(self, manager: Manager, now: float) -> str | None:
        """Return why there's nothing to do."""
        raise NotImplementedError

    def _press(self, manager: Manager) -> Callable[[float], list[Notify]]:
        raise NotImplementedError

    async def async_call(
        self, hass: HomeAssistant, tool_input: ToolInput, llm_context: LLMContext
    ) -> ToolResult:
        """Do it, unless there's nothing to do."""
        self.parameters(tool_input.tool_args)
        access = self._access(hass, llm_context)
        manager = access.manager
        exposed = next(filter(None, map(access.button, self.buttons)), None)
        await self._check_control(hass, llm_context, [exposed])
        if reason := self._refuse(manager, manager.now()):
            return ToolResult(data={"error": reason, **_status(access)}, error=True)
        manager.apply(self._press(manager)(manager.now()))
        return ToolResult(data=_status(access))


class StartCookTool(_ButtonTool):
    """Start a cook."""

    name = f"{DOMAIN}__start_cook"
    title = "Start cook"
    description = (
        "Start a cook now, to time it and begin its chart. Alarms work without one, and arming "
        "an alarm starts a cook by itself unless the user turned that off."
    )
    annotations = ToolAnnotations(destructive=False, open_world=False)
    buttons = ("start_cook",)

    def _refuse(self, manager: Manager, now: float) -> str | None:
        return "A cook is already running" if manager.engine.active else None

    def _press(self, manager: Manager) -> Callable[[float], list[Notify]]:
        return manager.engine.start


class EndCookTool(_ButtonTool):
    """End the cook."""

    name = f"{DOMAIN}__end_cook"
    title = "End cook"
    description = (
        "End the cook and disarm every alarm on all probes, so nothing is watching the food any "
        "more. Only use this when the user asks to end the whole cook. When one piece of food is "
        f"done, disarm its own alarm with {DOMAIN}__set_alarm instead."
    )
    annotations = ToolAnnotations(open_world=False)
    buttons = ("end_cook",)

    def _refuse(self, manager: Manager, now: float) -> str | None:
        engine = manager.engine
        if engine.active or any(a.armed for p in engine.probes.values() for a in p.alarms):
            return None
        return "No cook is running and no alarm is armed"

    def _press(self, manager: Manager) -> Callable[[float], list[Notify]]:
        return manager.engine.end


class UndoEndTool(_ButtonTool):
    """Bring back the cook that ended."""

    name = f"{DOMAIN}__undo_end_cook"
    title = "Undo end of cook"
    description = (
        "Bring back the cook that ended last, with its start time and the alarms that were armed. "
        "This works for 12 hours, or until another cook starts."
    )
    annotations = ToolAnnotations(destructive=False, open_world=False)
    buttons = ("undo_end", "end_cook")

    def _refuse(self, manager: Manager, now: float) -> str | None:
        return None if manager.engine.can_undo(now) else "There is no ended cook to bring back"

    def _press(self, manager: Manager) -> Callable[[float], list[Notify]]:
        return manager.engine.undo_end


@callback
def async_get_tools(
    hass: HomeAssistant, llm_context: LLMContext, api_id: str
) -> LLMTools | None:
    """Return the tools for what the user exposed to this assistant."""
    if api_id != LLM_API_ASSIST or not llm_context.assistant:
        return None
    if (manager := running_manager(hass)) is None:
        return None
    access = _Access(hass, manager, llm_context.assistant)
    if not access.any:
        return None
    tools: list[Tool] = [GetStatusTool()]
    if access.alarms("high") or access.alarms("low"):
        tools.append(SetAlarmTool(access))
    tools += [
        tool for tool in (StartCookTool(), EndCookTool(), UndoEndTool())
        if any(map(access.button, tool.buttons))
    ]
    return LLMTools(tools=tools, prompt=PROMPT)

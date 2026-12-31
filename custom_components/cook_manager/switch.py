"""On and off settings."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .engine import Engine, Notify, Probe, Role
from .entity import CookEntity, ProbeEntity
from .manager import CookManagerEntry, Manager


def _set_low(engine: Engine, probe: Probe, on: bool, now: float) -> list[Notify]:
    return engine.set_low(probe.id, now, armed=on)


def _set_notify(engine: Engine, probe: Probe, on: bool, now: float) -> list[Notify]:
    probe.notify = on
    return []


@dataclass(frozen=True, kw_only=True)
class ProbeSwitchDescription(SwitchEntityDescription):
    """A probe setting."""

    get: Callable[[Probe], bool]
    set: Callable[[Engine, Probe, bool, float], list[Notify]]
    ambient_only: bool = False


def _set_critical(engine: Engine, on: bool, now: float) -> None:
    engine.critical = on


def _set_reminders(engine: Engine, on: bool, now: float) -> None:
    engine.reminders = on


@dataclass(frozen=True, kw_only=True)
class SettingDescription(SwitchEntityDescription):
    """A setting for all probes."""

    get: Callable[[Engine], bool]
    set: Callable[[Engine, bool, float], None]


SETTINGS = (
    SettingDescription(key="critical_alerts", get=lambda e: e.critical, set=_set_critical),
    SettingDescription(
        key="reminders",
        entity_category=EntityCategory.CONFIG,
        get=lambda e: e.reminders,
        set=_set_reminders,
    ),
    SettingDescription(
        key="almost_done",
        entity_category=EntityCategory.CONFIG,
        get=lambda e: e.almost_done,
        set=lambda e, on, now: e.set_almost(now, on=on),
    ),
)
PROBE_SWITCHES = (
    ProbeSwitchDescription(
        key="in_use",
        get=lambda p: p.in_use,
        set=lambda e, p, on, now: e.set_in_use(p.id, on, now),
    ),
    ProbeSwitchDescription(
        key="high_alarm",
        get=lambda p: p.high.armed,
        set=lambda e, p, on, now: e.set_high(p.id, now, armed=on),
    ),
    ProbeSwitchDescription(
        key="low_alarm", get=lambda p: p.low.armed, set=_set_low, ambient_only=True
    ),
    ProbeSwitchDescription(
        key="notifications",
        entity_category=EntityCategory.CONFIG,
        get=lambda p: p.notify,
        set=_set_notify,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: CookManagerEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the entities."""
    manager = entry.runtime_data
    async_add_entities(Setting(manager, d) for d in SETTINGS)
    for probe_id, probe in manager.engine.probes.items():
        async_add_entities(
            [
                ProbeSwitch(manager, probe_id, d)
                for d in PROBE_SWITCHES
                if probe.role is Role.AMBIENT or not d.ambient_only
            ],
            config_subentry_id=probe_id,
        )


class Setting(CookEntity, SwitchEntity):
    """One setting for all probes."""

    entity_description: SettingDescription

    def __init__(self, manager: Manager, desc: SettingDescription) -> None:
        """Remember the description."""
        super().__init__(manager, desc.key)
        self.entity_description = desc

    @property
    def is_on(self) -> bool:
        """Return the setting."""
        return self.entity_description.get(self.engine)

    def _set(self, on: bool) -> None:
        self.entity_description.set(self.engine, on, self.manager.now())
        self.manager.apply()

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn it on."""
        self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn it off."""
        self._set(False)


class ProbeSwitch(ProbeEntity, SwitchEntity):
    """One probe setting."""

    entity_description: ProbeSwitchDescription

    def __init__(self, manager: Manager, probe_id: str, desc: ProbeSwitchDescription) -> None:
        """Remember the description."""
        super().__init__(manager, probe_id, desc.key)
        self.entity_description = desc

    @property
    def is_on(self) -> bool:
        """Return the setting."""
        return self.entity_description.get(self.probe)

    def _set(self, on: bool) -> None:
        self.manager.apply(
            self.entity_description.set(self.engine, self.probe, on, self.manager.now())
        )

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn it on."""
        self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn it off."""
        self._set(False)

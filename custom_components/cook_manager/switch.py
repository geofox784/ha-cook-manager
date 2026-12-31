"""On and off settings."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .engine import Effect, Engine, Probe, Role
from .entity import CookEntity, ProbeEntity
from .manager import CookManagerEntry, Manager


def _set_low(engine: Engine, probe: Probe, on: bool, now: float) -> list[Effect]:
    engine.set_low(probe.id, enabled=on)
    return []


def _set_notify(engine: Engine, probe: Probe, on: bool, now: float) -> list[Effect]:
    probe.notify = on
    return []


@dataclass(frozen=True, kw_only=True)
class ProbeSwitchDescription(SwitchEntityDescription):
    """A probe setting."""

    get: Callable[[Probe], bool]
    set: Callable[[Engine, Probe, bool, float], list[Effect]]
    ambient_only: bool = False


PROBE_SWITCHES = (
    ProbeSwitchDescription(
        key="in_use",
        get=lambda p: p.in_use,
        set=lambda e, p, on, now: e.set_in_use(p.id, on, now),
    ),
    ProbeSwitchDescription(
        key="high_alarm",
        get=lambda p: p.high_enabled,
        set=lambda e, p, on, now: e.set_high(p.id, now, enabled=on),
    ),
    ProbeSwitchDescription(
        key="low_alarm", get=lambda p: p.low_enabled, set=_set_low, ambient_only=True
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
    async_add_entities([CriticalAlerts(manager, "critical_alerts")])
    for probe_id, probe in manager.engine.probes.items():
        async_add_entities(
            [
                ProbeSwitch(manager, probe_id, d)
                for d in PROBE_SWITCHES
                if probe.role is Role.AMBIENT or not d.ambient_only
            ],
            config_subentry_id=probe_id,
        )


class CriticalAlerts(CookEntity, SwitchEntity):
    """Whether temperature alarms sound even when the phone is silenced."""

    @property
    def is_on(self) -> bool:
        """Return the setting."""
        return self.engine.critical

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn it on."""
        self.engine.critical = True
        self.manager.apply()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn it off."""
        self.engine.critical = False
        self.manager.apply()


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

"""On and off settings."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import SIGNAL_SETTINGS
from .engine import Engine, Notify, Probe, Role
from .entity import CookEntity, ProbeEntity
from .manager import CookManagerEntry, Manager, phone_name
from .settings import Level, Settings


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


def _critical_changes(settings: Settings, on: bool) -> dict[str, Any]:
    """Make both kinds of temperature alarm critical, or take that back. Off stays off."""
    return {
        key: Level.CRITICAL if on else Level.REGULAR
        for key in ("alert_meat", "alert_ambient")
        if on or getattr(settings, key) is Level.CRITICAL
    }


@dataclass(frozen=True, kw_only=True)
class SettingDescription(SwitchEntityDescription):
    """A setting for all probes that is also an entity. The card's gear has the rest."""

    get: Callable[[Settings], bool]
    changes: Callable[[Settings, bool], dict[str, Any]]


SETTINGS = (
    SettingDescription(
        key="critical_alerts",
        get=lambda s: s.alert_meat is s.alert_ambient is Level.CRITICAL,
        changes=_critical_changes,
    ),
    SettingDescription(
        key="reminders",
        entity_category=EntityCategory.CONFIG,
        get=lambda s: s.reminders,
        changes=lambda s, on: {"reminders": on},
    ),
    SettingDescription(
        key="almost_done",
        entity_category=EntityCategory.CONFIG,
        get=lambda s: s.alert_almost_done is not Level.OFF,
        changes=lambda s, on: (
            {} if on and s.alert_almost_done is not Level.OFF
            else {"alert_almost_done": Level.REGULAR if on else Level.OFF}
        ),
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
    phones = [Phone(manager, service) for service in manager.phones]
    registry = er.async_get(hass)
    wanted = {phone.unique_id for phone in phones}
    for old in er.async_entries_for_config_entry(registry, entry.entry_id):
        if old.translation_key == "phone" and old.unique_id not in wanted:
            registry.async_remove(old.entity_id)  # no longer chosen in Configure
    async_add_entities(phones)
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
        return self.entity_description.get(self.engine.settings)

    def _set(self, on: bool) -> None:
        self.manager.change_settings(self.entity_description.changes(self.engine.settings, on))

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
        if self.entity_description.key == "in_use":  # the card shows it in its chart again
            async_dispatcher_send(self.hass, SIGNAL_SETTINGS)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn it on."""
        if self.entity_description.key == "high_alarm":
            self.refuse_crossed(self.probe.high)
        elif self.entity_description.key == "low_alarm":
            self.refuse_crossed(self.probe.low)
        self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn it off."""
        self._set(False)


class Phone(CookEntity, SwitchEntity):
    """Whether one of the chosen phones gets alerts."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, manager: Manager, service: str) -> None:
        """Remember which phone."""
        super().__init__(manager, "phone")
        self._service = service
        self._attr_unique_id = f"{manager.entry.entry_id}_phone_{service}"
        name = phone_name(manager.hass, service)
        self._attr_translation_placeholders = {"phone": name}

    @property
    def is_on(self) -> bool:
        """Return the setting."""
        return self._service not in self.manager.phones_off

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Send alerts to this phone."""
        self.manager.phones_off.discard(self._service)
        self.manager.apply()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop sending alerts to this phone."""
        self.manager.phones_off.add(self._service)
        self.manager.apply()

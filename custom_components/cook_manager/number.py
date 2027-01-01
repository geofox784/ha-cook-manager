"""Alarm targets, and the settings that decide when alerts are sent."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.const import EntityCategory, UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .engine import Mode, Probe, Role
from .entity import CookEntity, ProbeEntity
from .manager import CookManagerEntry, Manager
from .settings import LOWEST_TARGET, RULES, What, to_shown


def _set_zone(probe: Probe, side: str, value: float) -> None:
    getattr(probe, side).zone = value


def _set_delay(probe: Probe, side: str, value: float) -> None:
    getattr(probe, side).delay = value * 60


@dataclass(frozen=True, kw_only=True)
class SettingDescription(NumberEntityDescription):
    """A setting for all probes that is also an entity. The card's gear has the rest."""

    setting: str


@dataclass(frozen=True, kw_only=True)
class AmbientDescription(NumberEntityDescription):
    """A setting of one ambient alarm."""

    side: str
    get: Callable[[Probe, str], float]
    set: Callable[[Probe, str, float], None]


SETTINGS = (
    SettingDescription(
        key="reminder_interval",
        entity_category=EntityCategory.CONFIG,
        device_class=NumberDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        native_min_value=1,
        native_max_value=120,
        native_step=1,
        mode=NumberMode.BOX,
        setting="reminder_every",
    ),
    SettingDescription(
        key="almost_done_degrees",
        entity_category=EntityCategory.CONFIG,
        device_class=NumberDeviceClass.TEMPERATURE_DELTA,
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        native_min_value=1,
        native_max_value=100,
        native_step=1,
        mode=NumberMode.BOX,
        setting="almost_degrees",
    ),
)
AMBIENT_SETTINGS = tuple(
    description
    for side in ("high", "low")
    for description in (
        AmbientDescription(
            key=f"{side}_window",
            side=side,
            entity_category=EntityCategory.CONFIG,
            device_class=NumberDeviceClass.TEMPERATURE_DELTA,
            native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
            native_min_value=0,
            native_max_value=200,
            native_step=1,
            mode=NumberMode.BOX,
            get=lambda p, side: getattr(p, side).zone,
            set=_set_zone,
        ),
        AmbientDescription(
            key=f"{side}_delay",
            side=side,
            entity_category=EntityCategory.CONFIG,
            device_class=NumberDeviceClass.DURATION,
            native_unit_of_measurement=UnitOfTime.MINUTES,
            native_min_value=0,
            native_max_value=120,
            native_step=1,
            mode=NumberMode.BOX,
            get=lambda p, side: getattr(p, side).delay / 60,
            set=_set_delay,
        ),
    )
)


async def async_setup_entry(
    hass: HomeAssistant, entry: CookManagerEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the entities."""
    manager = entry.runtime_data
    async_add_entities([MasterTarget(manager, "master_target")])
    async_add_entities(Setting(manager, d) for d in SETTINGS)
    for probe_id, probe in manager.engine.probes.items():
        numbers: list[NumberEntity] = [
            HighTarget(manager, probe_id, "high_target"),
            DropoutTime(manager, probe_id, "dropout_time"),
        ]
        if probe.role is Role.AMBIENT:
            numbers.append(LowTarget(manager, probe_id, "low_target"))
            numbers += [AmbientSetting(manager, probe_id, d) for d in AMBIENT_SETTINGS]
        async_add_entities(numbers, config_subentry_id=probe_id)


class _Target(CookEntity, NumberEntity):
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.FAHRENHEIT
    _attr_native_min_value = LOWEST_TARGET
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    @property
    def native_max_value(self) -> float:
        """Return the highest target, which is a setting."""
        return self.engine.settings.max_target


class MasterTarget(_Target):
    """A target for every food probe."""

    @property
    def native_value(self) -> float:
        """Return the target."""
        return self.engine.master_target

    async def async_set_native_value(self, value: float) -> None:
        """Change the target. Nothing else changes until Apply to All is pressed."""
        self.engine.master_target = value
        self.manager.apply()


class HighTarget(ProbeEntity, _Target):
    """The high alarm's temperature."""

    @property
    def native_value(self) -> float:
        """Return the target."""
        return self.probe.high.target

    async def async_set_native_value(self, value: float) -> None:
        """Change the target and arm the alarm."""
        self.refuse_crossed(self.probe.high, value)
        now = self.manager.now()
        self.manager.apply(self.engine.set_high(self.probe_id, now, True, value))


class LowTarget(ProbeEntity, _Target):
    """The low alarm's temperature."""

    @property
    def native_value(self) -> float:
        """Return the target."""
        return self.probe.low.target

    async def async_set_native_value(self, value: float) -> None:
        """Change the target and arm the alarm."""
        self.refuse_crossed(self.probe.low, value)
        now = self.manager.now()
        self.manager.apply(self.engine.set_low(self.probe_id, now, True, value))


class Setting(CookEntity, NumberEntity):
    """One setting for all probes."""

    entity_description: SettingDescription

    def __init__(self, manager: Manager, desc: SettingDescription) -> None:
        """Remember the description."""
        super().__init__(manager, desc.key)
        self.entity_description = desc

    @property
    def native_value(self) -> float:
        """Return the setting."""
        key = self.entity_description.setting
        return to_shown(RULES[key].what, getattr(self.engine.settings, key), celsius=False)

    async def async_set_native_value(self, value: float) -> None:
        """Change the setting."""
        key = self.entity_description.setting
        self.manager.change_settings(
            {key: to_shown(RULES[key].what, value, self.manager.celsius)
             if RULES[key].what is not What.TIME else value}
        )


class AmbientSetting(ProbeEntity, NumberEntity):
    """How far, or for how long, an ambient probe may be out of range before an alert."""

    entity_description: AmbientDescription

    def __init__(self, manager: Manager, probe_id: str, desc: AmbientDescription) -> None:
        """Remember the description."""
        super().__init__(manager, probe_id, desc.key)
        self.entity_description = desc

    @property
    def native_value(self) -> float:
        """Return the setting."""
        return self.entity_description.get(self.probe, self.entity_description.side)

    async def async_set_native_value(self, value: float) -> None:
        """Change the setting."""
        self.entity_description.set(self.probe, self.entity_description.side, value)
        self.manager.apply()


class DropoutTime(ProbeEntity, NumberEntity):
    """How long the probe may be silent, for the Custom choice."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_device_class = NumberDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_native_min_value = 0.5
    _attr_native_max_value = 120
    _attr_native_step = 0.25
    _attr_mode = NumberMode.BOX

    @property
    def native_value(self) -> float:
        """Return the time."""
        return self.probe.custom_after / 60

    async def async_set_native_value(self, value: float) -> None:
        """Change the time, and use it."""
        self.manager.apply(self.engine.set_mode(self.probe_id, Mode.CUSTOM, value * 60))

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
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_LIMIT
from .engine import Mode, Probe, Role
from .entity import CookEntity, ProbeEntity
from .manager import CookManagerEntry, Manager
from .settings import LOWEST_TARGET, RULES, What, limits, to_shown


def _set_zone(probe: Probe, side: str, value: float) -> None:
    getattr(probe, side).zone = value


def _set_delay(probe: Probe, side: str, value: float) -> None:
    getattr(probe, side).delay = value * 60


@dataclass(frozen=True, kw_only=True)
class AmbientDescription(NumberEntityDescription):
    """A setting of one ambient alarm."""

    side: str
    get: Callable[[Probe, str], float]
    set: Callable[[Probe, str, float], None]


# These two were entities before the others, under other names
KEYS = {"reminder_every": "reminder_interval", "almost_degrees": "almost_done_degrees"}
DEVICE_CLASSES = {
    What.TIME: NumberDeviceClass.DURATION,
    What.TEMPERATURE: NumberDeviceClass.TEMPERATURE,
    What.DIFFERENCE: NumberDeviceClass.TEMPERATURE_DELTA,
}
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
    async_add_entities([MasterTarget(manager)])
    async_add_entities(
        Setting(manager, key) for key, rule in RULES.items()
        if rule.what in DEVICE_CLASSES or rule.what is What.PERCENT
    )
    for probe_id, probe in manager.engine.probes.items():
        numbers: list[NumberEntity] = [
            HighTarget(manager, probe_id),
            DropoutTime(manager, probe_id),
            Limit(manager, probe_id),
        ]
        if probe.role is Role.AMBIENT:
            numbers.append(LowTarget(manager, probe_id))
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

    def __init__(self, manager: Manager) -> None:
        """Set the ids."""
        super().__init__(manager, "master_target")
        self.explain("master_target")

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

    def __init__(self, manager: Manager, probe_id: str) -> None:
        """Set the ids."""
        super().__init__(manager, probe_id, "high_target")
        self.explain("high_target")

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

    def __init__(self, manager: Manager, probe_id: str) -> None:
        """Set the ids."""
        super().__init__(manager, probe_id, "low_target")
        self.explain("low_target")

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
    """One setting for all probes, in the user's own unit.

    A number can't be empty, so 0 stands for automatic, except where that is a temperature.
    """

    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX

    def __init__(self, manager: Manager, key: str) -> None:
        """Take everything from the setting's rule."""
        super().__init__(manager, KEYS.get(key, key))
        self._key = key
        self._rule = rule = RULES[key]
        self._zero = rule.empty and rule.what is not What.TEMPERATURE
        self._attr_device_class = DEVICE_CLASSES.get(rule.what)
        self._attr_entity_registry_enabled_default = "chart" not in key
        self.explain(
            key, "" if not rule.empty else "Here, 0 means automatic." if self._zero
            else "Here, it's unknown while it's automatic. Only the card can make it that again.",
        )

    @property
    def _degrees(self) -> bool:
        return self._rule.what in (What.TEMPERATURE, What.DIFFERENCE)

    @property
    def native_unit_of_measurement(self) -> str:
        """Return the unit."""
        if self._degrees:
            return self.hass.config.units.temperature_unit
        return UnitOfTime.MINUTES if self._rule.what is What.TIME else PERCENTAGE

    @property
    def native_min_value(self) -> float:
        """Return the lowest value."""
        return 0 if self._zero else limits(self._rule, self.manager.celsius)[0]

    @property
    def native_max_value(self) -> float:
        """Return the highest value."""
        return limits(self._rule, self.manager.celsius)[1]

    @property
    def native_step(self) -> float:
        """Return the step. The usual values aren't whole numbers in Celsius."""
        return 0.1 if self._degrees and self.manager.celsius else self._rule.step

    @property
    def native_value(self) -> float | None:
        """Return the setting."""
        value = getattr(self.engine.settings, self._key)
        if value is None:
            return 0 if self._zero else None
        return to_shown(self._rule.what, value, self.manager.celsius)

    async def async_set_native_value(self, value: float) -> None:
        """Change the setting."""
        self.change_settings({self._key: None if self._zero and not value else value})


class Limit(ProbeEntity, NumberEntity):
    """The most that the probe itself can take, or 0 for no limit."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_min_value = 0
    _attr_native_max_value = 2000
    _attr_mode = NumberMode.BOX

    def __init__(self, manager: Manager, probe_id: str) -> None:
        """Set the ids."""
        super().__init__(manager, probe_id, "max_temperature")
        self.explain("limit", "Here, 0 means none.")

    @property
    def native_unit_of_measurement(self) -> str:
        """Return the unit."""
        return self.hass.config.units.temperature_unit

    @property
    def native_value(self) -> float:
        """Return the limit."""
        return to_shown(What.TEMPERATURE, self.probe.limit, self.manager.celsius) or 0

    async def async_set_native_value(self, value: float) -> None:
        """Change the limit."""
        self.manager.change_probe(self.probe_id, {CONF_LIMIT: value or None})


class AmbientSetting(ProbeEntity, NumberEntity):
    """How far, or for how long, an ambient probe may be out of range before an alert."""

    entity_description: AmbientDescription

    def __init__(self, manager: Manager, probe_id: str, desc: AmbientDescription) -> None:
        """Remember the description."""
        super().__init__(manager, probe_id, desc.key)
        self.entity_description = desc
        self.explain(desc.key)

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

    def __init__(self, manager: Manager, probe_id: str) -> None:
        """Set the ids."""
        super().__init__(manager, probe_id, "dropout_time")
        self.explain("dropout_time")

    @property
    def native_value(self) -> float:
        """Return the time."""
        return self.probe.custom_after / 60

    async def async_set_native_value(self, value: float) -> None:
        """Change the time, and use it."""
        self.manager.apply(self.engine.set_mode(self.probe_id, Mode.CUSTOM, value * 60))

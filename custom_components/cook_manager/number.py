"""Alarm targets."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .engine import Role
from .entity import CookEntity, ProbeEntity
from .manager import CookManagerEntry


async def async_setup_entry(
    hass: HomeAssistant, entry: CookManagerEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the entities."""
    manager = entry.runtime_data
    async_add_entities([MasterTarget(manager, "master_target")])
    for probe_id, probe in manager.engine.probes.items():
        numbers: list[NumberEntity] = [HighTarget(manager, probe_id, "high_target")]
        if probe.role is Role.AMBIENT:
            numbers.append(LowTarget(manager, probe_id, "low_target"))
        async_add_entities(numbers, config_subentry_id=probe_id)


class _Target(NumberEntity):
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.FAHRENHEIT
    _attr_native_min_value = 32
    _attr_native_max_value = 600
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX


class MasterTarget(CookEntity, _Target):
    """A target to copy to every meat probe."""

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
        return self.probe.high_target

    async def async_set_native_value(self, value: float) -> None:
        """Change the target."""
        self.manager.apply(self.engine.set_high(self.probe_id, self.manager.now(), target=value))


class LowTarget(ProbeEntity, _Target):
    """The low alarm's temperature."""

    @property
    def native_value(self) -> float:
        """Return the target."""
        return self.probe.low_target

    async def async_set_native_value(self, value: float) -> None:
        """Change the target."""
        self.engine.set_low(self.probe_id, target=value)
        self.manager.apply()

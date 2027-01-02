"""Rate of rise, and when the cook started."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import CONF_COLOR, CONF_DEMO, CONF_GATEWAY, CONF_ROLE, CONF_TEMPERATURE
from .demo_probes import DemoBattery, DemoReading
from .entity import CookEntity, ProbeEntity
from .manager import CookManagerEntry, Manager, number_in


async def async_setup_entry(
    hass: HomeAssistant, entry: CookManagerEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the entities."""
    manager = entry.runtime_data
    async_add_entities([CookStarted(manager, "cook_started")])
    for probe_id, sub in manager.subentries.items():
        sensors: list[SensorEntity] = [
            RateOfRise(manager, probe_id, "rate_of_rise"),
            RateOfRisePerMinute(manager, probe_id, "rate_of_rise_minute"),
        ]
        if sub.data.get(CONF_DEMO):
            reading = DemoReading(manager, probe_id, "demo_reading")
            reading.entity_id = sub.data[CONF_TEMPERATURE]
            sensors += [reading, DemoBattery(manager, probe_id, "demo_battery")]
        elif battery := manager.battery_of(sub.data[CONF_TEMPERATURE]):
            wired = battery == manager.battery_of(manager.entry.options.get(CONF_GATEWAY, ""))
            sensors.append(ProbeBattery(manager, probe_id, battery, wired))
        async_add_entities(sensors, config_subentry_id=probe_id)


class CookStarted(CookEntity, SensorEntity):
    """When the current or last cook started."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self) -> datetime | None:
        """Return the time."""
        started = self.engine.started
        return None if started is None else dt_util.utc_from_timestamp(started)


class RateOfRise(ProbeEntity, SensorEntity):
    """How fast the probe is heating up. Unknown without a few minutes of good data."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0
    _per = "h"
    _hours = 1.0  # in that unit of time
    _digits = 1

    @property
    def _celsius(self) -> bool:
        return self.hass.config.units.temperature_unit == "°C"

    @property
    def native_unit_of_measurement(self) -> str:
        """Return the unit. A rate isn't a temperature, so HA can't convert it."""
        return f"{'°C' if self._celsius else '°F'}/{self._per}"

    @property
    def native_value(self) -> float | None:
        """Return the rate."""
        rate = self.engine.rate(self.probe, self.manager.now())
        if rate is None:
            return None
        return round(rate * self._hours / (1.8 if self._celsius else 1), self._digits)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Tell the dashboard card which temperature this belongs to."""
        data = self.manager.subentries[self.probe_id].data
        return {k: data[k] for k in (CONF_TEMPERATURE, CONF_ROLE, CONF_COLOR)}


class RateOfRisePerMinute(RateOfRise):
    """The same, per minute."""

    _attr_suggested_display_precision = 1
    _per = "min"
    _hours = 1 / 60
    _digits = 2

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Leave these to the other one."""
        return {}


class ProbeBattery(ProbeEntity, SensorEntity):
    """The battery level of the probe's own device, or of the gateway it's wired to."""

    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_suggested_display_precision = 0

    def __init__(self, manager: Manager, probe_id: str, source: str, wired: bool) -> None:
        """Remember where the level comes from."""
        super().__init__(manager, probe_id, "gateway_battery" if wired else "battery")
        self._source = source

    @property
    def native_value(self) -> float | None:
        """Return the level."""
        return number_in(self.hass.states.get(self._source))

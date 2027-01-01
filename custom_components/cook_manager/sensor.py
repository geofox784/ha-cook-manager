"""Rate of rise, and when the cook started."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import CONF_COLOR, CONF_ROLE, CONF_TEMPERATURE
from .entity import CookEntity, ProbeEntity
from .manager import CookManagerEntry


async def async_setup_entry(
    hass: HomeAssistant, entry: CookManagerEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the entities."""
    manager = entry.runtime_data
    async_add_entities([CookStarted(manager, "cook_started")])
    for probe_id in manager.subentries:
        async_add_entities(
            [RateOfRise(manager, probe_id, "rate_of_rise")], config_subentry_id=probe_id
        )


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

    @property
    def _celsius(self) -> bool:
        return self.hass.config.units.temperature_unit == "°C"

    @property
    def native_unit_of_measurement(self) -> str:
        """Return the unit. A rate isn't a temperature, so HA can't convert it."""
        return "°C/h" if self._celsius else "°F/h"

    @property
    def native_value(self) -> float | None:
        """Return the rate."""
        rate = self.engine.rate(self.probe, self.manager.now())
        return None if rate is None else round(rate / 1.8 if self._celsius else rate, 1)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Tell the dashboard card which temperature this belongs to."""
        data = self.manager.subentries[self.probe_id].data
        return {k: data[k] for k in (CONF_TEMPERATURE, CONF_ROLE, CONF_COLOR)}

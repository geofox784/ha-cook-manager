"""Made-up probes, to try the card with before setting up real ones, or with more of them.

They are ordinary probes whose readings come from the sensors below, so everything works on them.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from math import pi, sin
from types import MappingProxyType

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry, ConfigSubentry, ConfigSubentryData
from homeassistant.const import PERCENTAGE, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval

from .const import (
    COLORS,
    CONF_COLOR,
    CONF_DEMO,
    CONF_LIMIT,
    CONF_ROLE,
    CONF_TEMPERATURE,
    SUBENTRY_PROBE,
)
from .engine import Role
from .entity import ProbeEntity

EVERY = timedelta(seconds=15)
# Name, role, the lowest and highest reading in °F with the minutes from one to the other, and
# the battery level.
# They all stay above the temperature at which a probe starts a cook
PROBES = (
    ("Demo brisket", Role.MEAT, 150, 205, 180, 100),
    ("Demo pork butt", Role.MEAT, 130, 200, 150, 60),
    ("Demo ribs", Role.MEAT, 120, 198, 90, 35),
    ("Demo chicken", Role.MEAT, 110, 175, 45, 20),
    ("Demo ambient", Role.AMBIENT, 235, 265, 20, 5),
)


def describe(used: list[str]) -> list[ConfigSubentryData]:
    """Return the setup of each demo probe, in the colors used least."""
    used = [*used]
    probes = []
    for number, (name, role, *_) in enumerate(PROBES, 1):
        entity_id = f"sensor.cook_manager_demo_probe_{number}"
        used.append(min(COLORS, key=used.count))
        probes.append(ConfigSubentryData(
            data={
                CONF_TEMPERATURE: entity_id, CONF_ROLE: role.value, CONF_LIMIT: None,
                CONF_COLOR: used[-1], CONF_DEMO: number,
            },
            subentry_type=SUBENTRY_PROBE, title=name, unique_id=entity_id,
        ))
    return probes


@callback
def add(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Add the demo probes that aren't there yet."""
    there = [s.data for s in entry.subentries.values()]
    for probe in describe([data[CONF_COLOR] for data in there]):
        if probe["data"][CONF_TEMPERATURE] not in [data[CONF_TEMPERATURE] for data in there]:
            hass.config_entries.async_add_subentry(
                entry, ConfigSubentry(**{**probe, "data": MappingProxyType(probe["data"])})
            )


@callback
def update(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Replace the test probes of 0.1.11, which these were before."""
    if old := [s for s in entry.subentries.values() if s.data.get("test")]:
        for sub in old:
            hass.config_entries.async_remove_subentry(entry, sub.subentry_id)
        add(hass, entry)


@callback
def remove(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove every demo probe, with its entities."""
    for sub in list(entry.subentries.values()):
        if sub.data.get(CONF_DEMO):
            hass.config_entries.async_remove_subentry(entry, sub.subentry_id)


class DemoReading(ProbeEntity, SensorEntity):
    """The temperature of a made-up probe, which slowly goes up and down."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.FAHRENHEIT

    async def async_added_to_hass(self) -> None:
        """Report at a steady pace, and not whenever something changes."""
        self.async_on_remove(async_track_time_interval(self.hass, self._report, EVERY))

    @callback
    def _report(self, _now: datetime) -> None:
        self.async_write_ha_state()

    @property
    def native_value(self) -> float:
        """Return the reading."""
        number = self.manager.subentries[self.probe_id].data[CONF_DEMO]
        _, _, low, high, minutes, _ = PROBES[number - 1]
        part = sin(pi * self.manager.now() / (minutes * 60)) / 2 + 0.5
        return round(low + (high - low) * part, 1)


class DemoBattery(ProbeEntity, SensorEntity):
    """The battery level of a made-up probe, which stays the same."""

    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_native_unit_of_measurement = PERCENTAGE

    @property
    def native_value(self) -> int:
        """Return the level."""
        return PROBES[self.manager.subentries[self.probe_id].data[CONF_DEMO] - 1][-1]

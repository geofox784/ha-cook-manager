"""Base entities."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .engine import Engine, Probe
from .manager import Manager


class CookEntity(Entity):
    """An entity about the whole cook."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, manager: Manager, key: str) -> None:
        """Set the ids."""
        self.manager = manager
        self._attr_translation_key = key
        self._attr_unique_id = f"{manager.entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, manager.entry.entry_id)}
        )

    @property
    def engine(self) -> Engine:
        """Return the engine."""
        return self.manager.engine

    async def async_added_to_hass(self) -> None:
        """Follow changes."""
        self.async_on_remove(self.manager.listen(self.async_write_ha_state))


class ProbeEntity(CookEntity):
    """An entity about one probe."""

    def __init__(self, manager: Manager, probe_id: str, key: str) -> None:
        """Set the ids."""
        super().__init__(manager, key)
        self.probe_id = probe_id
        self._attr_unique_id = f"{probe_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, probe_id)},
            name=manager.probe_name(probe_id),
            model="Probe",
            via_device_id=manager.hub_device_id,
        )

    @property
    def probe(self) -> Probe:
        """Return the probe."""
        return self.engine.probes[self.probe_id]

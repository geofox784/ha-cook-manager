"""Cook active, and whether things are reporting."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import CookEntity, ProbeEntity
from .manager import CookManagerEntry


async def async_setup_entry(
    hass: HomeAssistant, entry: CookManagerEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the entities."""
    manager = entry.runtime_data
    hub: list[BinarySensorEntity] = [CookActive(manager, "cook_active")]
    if manager.engine.has_gateway:
        hub.append(GatewayConnected(manager, "gateway_connected"))
    async_add_entities(hub)
    for probe_id in manager.subentries:
        async_add_entities(
            [ProbeConnected(manager, probe_id, "connected")], config_subentry_id=probe_id
        )


class CookActive(CookEntity, BinarySensorEntity):
    """Whether a cook is running."""

    @property
    def is_on(self) -> bool:
        """Return the state."""
        return self.engine.active


class GatewayConnected(CookEntity, BinarySensorEntity):
    """Whether the gateway is reporting."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    @property
    def is_on(self) -> bool | None:
        """Return the state."""
        return self.engine.gateway_ok(self.manager.now())


class ProbeConnected(ProbeEntity, BinarySensorEntity):
    """Whether the probe's reading is current."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    @property
    def is_on(self) -> bool:
        """Return the state."""
        return self.probe.fresh(self.manager.now())

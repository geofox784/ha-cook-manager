"""Cook active, whether things are reporting, and which alarms are going off."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .engine import Alarm, Role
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
    for probe_id, probe in manager.engine.probes.items():
        sensors: list[BinarySensorEntity] = [
            ProbeConnected(manager, probe_id, "connected"),
            HighTriggered(manager, probe_id, "high_alarm_triggered"),
            TooHot(manager, probe_id, "too_hot"),
        ]
        if probe.role is Role.AMBIENT:
            sensors.append(LowTriggered(manager, probe_id, "low_alarm_triggered"))
        async_add_entities(sensors, config_subentry_id=probe_id)


class CookActive(CookEntity, BinarySensorEntity):
    """Whether a cook is running."""

    @property
    def is_on(self) -> bool:
        """Return the state."""
        return self.engine.active

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Tell the dashboard card one cook from the next, as start times can change."""
        return {"cook": self.engine.cook_id}


class GatewayConnected(CookEntity, BinarySensorEntity):
    """Whether the gateway is reporting."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    @property
    def is_on(self) -> bool | None:
        """Return the state."""
        return self.engine.gateway_ok(self.manager.now())


class ProbeConnected(ProbeEntity, BinarySensorEntity):
    """Whether the probe is reporting."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    @property
    def is_on(self) -> bool:
        """Return the state."""
        return self.engine.connected(self.probe, self.manager.now())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Tell the dashboard card when a silent probe last reported."""
        seen = self.probe.seen
        if seen is None or self.is_on:  # while it reports, this would change all the time
            return {}
        return {"last_seen": dt_util.utc_from_timestamp(seen).isoformat()}


class _Triggered(ProbeEntity, BinarySensorEntity):
    """Whether an alarm is going off. It stays on until the alarm is dealt with."""

    @property
    def _alarm(self) -> Alarm:
        raise NotImplementedError

    @property
    def is_on(self) -> bool:
        """Return the state."""
        return self._alarm.triggered

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Tell the dashboard card when the wait in the warning zone is over."""
        until = self.engine.zone_until(self.probe, self._alarm, self.manager.now())
        if until is None:
            return {}
        return {"zone_until": dt_util.utc_from_timestamp(until).isoformat()}


class HighTriggered(_Triggered):
    """Whether the high alarm is going off."""

    @property
    def _alarm(self) -> Alarm:
        return self.probe.high


class LowTriggered(_Triggered):
    """Whether the low alarm is going off."""

    @property
    def _alarm(self) -> Alarm:
        return self.probe.low


class TooHot(ProbeEntity, BinarySensorEntity):
    """Whether the probe is hotter than it can take. Unknown if no limit is set."""

    _attr_device_class = BinarySensorDeviceClass.HEAT

    @property
    def is_on(self) -> bool | None:
        """Return the state."""
        return None if self.probe.limit is None else self.probe.too_hot

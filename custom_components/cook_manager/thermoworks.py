"""Find sensible defaults from an installed ThermoWorks Cloud integration.

This is the only file that knows about ThermoWorks, and only to pre-fill the setup form.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import COLORS, THERMOWORKS
from .engine import Role


@dataclass
class Found:
    """What was found, as entity ids."""

    probes: list[str] = field(default_factory=list)
    gateway_last_seen: str | None = None
    polling: str | None = None


def _is_gateway(hass: HomeAssistant, entity: er.RegistryEntry) -> bool:
    device = entity.device_id and dr.async_get(hass).async_get(entity.device_id)
    return bool(device and "gateway" in (device.model or "").lower())


def find(hass: HomeAssistant) -> Found:
    """Look through the entity registry."""
    found = Found()
    channels: dict[str | None, dict[str, str]] = {}
    for entity in er.async_get(hass).entities.values():
        if entity.platform != THERMOWORKS or entity.disabled_by:
            continue
        last_part = entity.unique_id.rsplit("-", 1)[-1]
        if entity.domain == "number" and entity.unique_id.endswith("_scan_interval"):
            found.polling = entity.entity_id
        elif entity.domain != "sensor":
            continue
        elif entity.unique_id.endswith("-last-seen") and _is_gateway(hass, entity):
            found.gateway_last_seen = entity.entity_id
        elif last_part.isdigit() and entity.original_device_class == "temperature":
            channels.setdefault(entity.device_id, {})[last_part] = entity.entity_id
    for by_number in channels.values():
        # Channel 0 is an RFX MEAT's own answer: the coldest of its four sensors
        found.probes += [by_number["0"]] if "0" in by_number else sorted(by_number.values())
    found.probes.sort()
    return found


def describe(hass: HomeAssistant, entity_id: str, taken: set[str]) -> tuple[str, Role, str]:
    """Suggest a name, role and color for a temperature sensor."""
    entity = er.async_get(hass).async_get(entity_id)
    device = entity and entity.device_id and dr.async_get(hass).async_get(entity.device_id)
    state = hass.states.get(entity_id)
    name = (
        (device and (device.name_by_user or device.name)) or (state and state.name) or entity_id
    )
    gateway = bool(entity and _is_gateway(hass, entity))
    if gateway:
        name = "Ambient"  # the wired probe plugs into the gateway, so it has no name of its own
    color = next((c for c in COLORS if c in name.lower().split()), None)
    if color is None and gateway:
        color = "yellow"
    if color is None or color in taken:
        color = next((c for c in COLORS if c not in taken), COLORS[0])
    return name, Role.AMBIENT if gateway else Role.MEAT, color

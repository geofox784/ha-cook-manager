"""Find sensible defaults from an installed ThermoWorks Cloud integration.

This is the only file that knows about ThermoWorks: what to pre-fill in the setup form, and
which other sensors are inside the same probe.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import COLORS, THERMOWORKS
from .engine import Role

RFX_MEAT = "rfx meat"
RFX_MEAT_LIMIT = 212.0  # °F, its rated internal limit: https://thermoworks.com/rfx-meat


@dataclass
class Found:
    """What was found, as entity ids."""

    probes: list[str] = field(default_factory=list)
    gateway_last_seen: str | None = None
    polling: str | None = None


def _model(hass: HomeAssistant, entity: er.RegistryEntry | None) -> str:
    if entity is None or entity.platform != THERMOWORKS or not entity.device_id:
        return ""
    device = dr.async_get(hass).async_get(entity.device_id)
    return ((device and device.model) or "").lower()


def _is_gateway(hass: HomeAssistant, entity: er.RegistryEntry) -> bool:
    return "gateway" in _model(hass, entity)


def _is_channel(entity: er.RegistryEntry) -> bool:
    """Return whether this is a channel's reading, rather than its alarm or a device sensor."""
    return (
        entity.domain == "sensor"
        and entity.unique_id.rsplit("-", 1)[-1].isdigit()
        and entity.original_device_class == "temperature"
    )


def is_rfx_meat(hass: HomeAssistant, entity_id: str) -> bool:
    """Return whether a sensor belongs to an RFX MEAT."""
    return _model(hass, er.async_get(hass).async_get(entity_id)) == RFX_MEAT


def product(device: dr.DeviceEntry) -> str:
    """Return what a device of any brand is, such as ThermoWorks RFX MEAT."""
    maker, model = device.manufacturer or "", device.model or ""
    if maker == "ThermoWorks":
        model = model.upper()  # it's all lowercase there
    if maker and model.lower().startswith(maker.lower()):
        maker = ""
    return f"{maker} {model}".strip() or device.name_by_user or device.name or ""


def rated_limit(hass: HomeAssistant, entity_id: str) -> float | None:
    """Return the most a probe can take in °F, if that's known."""
    return RFX_MEAT_LIMIT if is_rfx_meat(hass, entity_id) else None


def sensors_inside(hass: HomeAssistant, entity_id: str) -> list[str]:
    """Return every temperature sensor inside the same probe, including this one.

    Only an RFX MEAT has several. Other devices' channels are separate probes.
    """
    registry = er.async_get(hass)
    entity = registry.async_get(entity_id)
    if entity is None or not entity.device_id or _model(hass, entity) != RFX_MEAT:
        return [entity_id]
    return [
        entity_id,
        *(e.entity_id for e in er.async_entries_for_device(registry, entity.device_id)
          if e.platform == THERMOWORKS and _is_channel(e) and e.entity_id != entity_id),
    ]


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
        elif _is_channel(entity):
            channels.setdefault(entity.device_id, {})[last_part] = entity.entity_id
    for by_number in channels.values():
        # Channel 0 is an RFX MEAT's own answer: the coldest of its four sensors
        found.probes += [by_number["0"]] if "0" in by_number else sorted(by_number.values())
    found.probes.sort()
    return found


def describe(hass: HomeAssistant, entity_id: str, taken: list[str]) -> tuple[str, Role, str]:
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
        color = min(COLORS, key=taken.count)  # the first unused one, or one of the least used
    return name, Role.AMBIENT if gateway else Role.MEAT, color

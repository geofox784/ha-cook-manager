"""Cook Manager: alarms, cook sessions and rate of rise for any temperature probes."""

from __future__ import annotations

from pathlib import Path

import probatio as vol
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import ATTR_DEVICE_ID, ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType
from homeassistant.util.unit_conversion import TemperatureConverter

from . import demo_probes, websocket
from .const import DOMAIN, ISSUE_POLLING, PLATFORMS, SIGNAL_SETTINGS, VERSION
from .engine import Role
from .manager import CookManagerEntry, Manager, running_manager

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
CARD_URL = f"/{DOMAIN}/cook-manager-card.js"
ATTR_ENABLE = "enable"
AMBIENT_ONLY = {
    "low_alarm", "low_target", "low_alarm_triggered",
    "high_window", "high_delay", "low_window", "low_delay",
}


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the dashboard card and register the action."""
    card = Path(__file__).parent / "www" / "cook-manager-card.js"
    await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(card), False)])
    add_extra_js_url(hass, f"{CARD_URL}?v={VERSION}")

    websocket.async_register(hass)

    async def set_target(call: ServiceCall) -> None:
        """Set the same high alarm on the chosen probes, once."""
        if (manager := running_manager(hass)) is None:
            raise ServiceValidationError("Cook Manager isn't running")
        registry = dr.async_get(hass)
        probe_ids = []
        for device_id in call.data[ATTR_DEVICE_ID]:
            device = registry.async_get(device_id)
            found = [
                i for d, i in (device.identifiers if device else ())
                if d == DOMAIN and i in manager.subentries
            ]
            if not found:
                raise ServiceValidationError("Choose only Cook Manager probes")
            probe_ids += found
        target = TemperatureConverter.convert(
            call.data[ATTR_TEMPERATURE],
            hass.config.units.temperature_unit,
            UnitOfTemperature.FAHRENHEIT,
        )
        armed = True if call.data[ATTR_ENABLE] else None
        probes = [manager.engine.probes[i] for i in probe_ids]
        if any(manager.engine.crosses(p, p.high, armed, target) for p in probes):
            raise ServiceValidationError("The high alarm has to be above the low alarm")
        for probe_id in probe_ids:
            manager.apply(manager.engine.set_high(probe_id, manager.now(), armed, target))

    hass.services.async_register(
        DOMAIN, "set_target", set_target,
        vol.Schema({
            vol.Required(ATTR_DEVICE_ID): vol.All(cv.ensure_list, [cv.string]),
            vol.Required(ATTR_TEMPERATURE): vol.Coerce(float),
            vol.Optional(ATTR_ENABLE, default=True): cv.boolean,
        }),
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: CookManagerEntry) -> bool:
    """Start Cook Manager."""
    registry = er.async_get(hass)
    # The polling modes of 0.1.0 and 0.1.1, and a switch that became one of the alert settings
    for domain, key in (("select", "polling_mode"), ("switch", "almost_done")):
        if old := registry.async_get_entity_id(domain, DOMAIN, f"{entry.entry_id}_{key}"):
            registry.async_remove(old)
    demo_probes.update(hass, entry)
    entry.runtime_data = manager = Manager(hass, entry)
    await manager.async_start()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    for one in er.async_entries_for_config_entry(registry, entry.entry_id):
        probe = manager.engine.probes.get(one.config_subentry_id or "")
        if probe and probe.role is Role.MEAT and one.translation_key in AMBIENT_ONLY:
            registry.async_remove(one.entity_id)  # it measured air before
    entry.async_on_unload(entry.add_update_listener(_async_updated))
    # The card asks for the settings, which it can only have once this has returned
    entry.async_on_unload(entry.async_on_state_change(
        lambda: async_dispatcher_send(hass, SIGNAL_SETTINGS)
    ))
    return True


async def _async_updated(hass: HomeAssistant, entry: CookManagerEntry) -> None:
    """Start again with the new setup, unless only names or an alert's level changed."""
    if entry.runtime_data.setup == Manager.setup_of(entry):
        entry.runtime_data.rename_probes()
        async_dispatcher_send(hass, SIGNAL_SETTINGS)
        return
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: CookManagerEntry) -> bool:
    """Stop, saving the cook so it carries on after a reload."""
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.async_stop()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: CookManagerEntry) -> None:
    """Delete saved data."""
    ir.async_delete_issue(hass, DOMAIN, ISSUE_POLLING)
    await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}").async_remove()

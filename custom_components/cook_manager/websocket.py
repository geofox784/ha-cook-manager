"""What the dashboard card uses for settings that aren't entities."""

from __future__ import annotations

from typing import Any

import probatio as vol
from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.components import websocket_api
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import (
    async_dispatcher_connect,
    async_dispatcher_send,
)

from . import test_probes
from .const import (
    COLORS,
    CONF_COLOR,
    CONF_FIRST_NAME,
    CONF_LIMIT,
    CONF_LIMIT_ALERT,
    CONF_NOTIFY,
    CONF_ROLE,
    DOMAIN,
    SIGNAL_SETTINGS,
)
from .engine import Role
from .manager import Manager, phone_services, running_manager
from .settings import Level, What, from_shown


@callback
def async_register(hass: HomeAssistant) -> None:
    """Register the commands."""
    for command in (subscribe, change, change_probe, add_phone, use_test_probes):
        websocket_api.async_register_command(hass, command)


def _allowed(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> Manager | None:
    """Return the manager if this user may change settings, and otherwise say why not."""
    if (manager := running_manager(hass)) is None:
        connection.send_error(msg["id"], "not_running", "Cook Manager isn't running")
        return None
    # Someone who may only look at Cook Manager's entities may not change this either
    entity_id = er.async_get(hass).async_get_entity_id(
        "switch", DOMAIN, f"{manager.entry.entry_id}_critical_alerts"
    )
    if not connection.user.permissions.check_entity(entity_id or "", POLICY_CONTROL):
        connection.send_error(msg["id"], "unauthorized", "You aren't allowed to change settings")
        return None
    return manager


@websocket_api.websocket_command({vol.Required("type"): "cook_manager/settings/subscribe"})
@callback
def subscribe(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Send the settings now and after every change, or None while not running."""

    @callback
    def send() -> None:
        manager = running_manager(hass)
        settings = manager.describe_settings() if manager else None
        if settings and not connection.user.is_admin:
            del settings["more_phones"], settings["test_probes"]  # only for administrators
        connection.send_message(websocket_api.event_message(msg["id"], settings))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_SETTINGS, send)
    connection.send_result(msg["id"])
    send()


@websocket_api.websocket_command({
    vol.Required("type"): "cook_manager/settings/change",
    vol.Required("changes"): dict,
})
@callback
def change(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Change settings, all or none of them."""
    if (manager := _allowed(hass, connection, msg)) is None:
        return
    try:
        manager.change_settings(msg["changes"])
    except ValueError as err:
        connection.send_error(msg["id"], "invalid", str(err))
        return
    connection.send_result(msg["id"])


@websocket_api.websocket_command({
    vol.Required("type"): "cook_manager/probe/change",
    vol.Required("device_id"): cv.string,
    vol.Optional(CONF_ROLE): vol.Coerce(Role),
    vol.Optional(CONF_COLOR): vol.In(COLORS),
    vol.Optional(CONF_LIMIT): vol.Any(
        None, vol.All(vol.Coerce(float), vol.Range(min=0, max=2000))
    ),
    vol.Optional(CONF_LIMIT_ALERT): vol.Coerce(Level),
    vol.Optional(CONF_NAME): vol.All(cv.string, vol.Length(max=50)),
    vol.Optional("charted"): bool,
})
@callback
def change_probe(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Change a probe's own settings. Its role, color and limit take a reload."""
    if (manager := _allowed(hass, connection, msg)) is None:
        return
    device = dr.async_get(hass).async_get(msg["device_id"])
    probe_id = next(
        (i for d, i in (device.identifiers if device else ())
         if d == DOMAIN and i in manager.subentries), None,
    )
    if probe_id is None:
        connection.send_error(msg["id"], "invalid", "That isn't a Cook Manager probe")
        return
    if "charted" in msg:
        manager.engine.probes[probe_id].charted = msg["charted"]
        manager.apply()
        async_dispatcher_send(hass, SIGNAL_SETTINGS)
    sub = manager.entry.subentries[probe_id]
    changes: dict[str, Any] = {
        key: str(msg[key]) for key in (CONF_ROLE, CONF_COLOR, CONF_LIMIT_ALERT) if key in msg
    }
    if CONF_LIMIT in msg:
        limit = msg[CONF_LIMIT]
        changes[CONF_LIMIT] = None if limit is None else round(
            from_shown(What.TEMPERATURE, limit, manager.celsius), 1
        )
    title = sub.title
    if CONF_NAME in msg:  # an empty one brings back the first name
        first = manager.first_name(probe_id)
        title = msg[CONF_NAME].strip() or first
        changes[CONF_FIRST_NAME] = first
        dr.async_get(hass).async_update_device(msg["device_id"], name_by_user=None)
    hass.config_entries.async_update_subentry(
        manager.entry, sub, title=title, data={**sub.data, **changes}
    )
    connection.send_result(msg["id"])


@websocket_api.websocket_command({
    vol.Required("type"): "cook_manager/phone/add",
    vol.Required("service"): cv.string,
})
@websocket_api.require_admin
@callback
def add_phone(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Send alerts to one more phone."""
    if (manager := _allowed(hass, connection, msg)) is None:
        return
    if msg["service"] not in phone_services(hass):
        connection.send_error(msg["id"], "invalid", "That phone can't be reached")
        return
    phones = list(dict.fromkeys([*manager.phones, msg["service"]]))
    hass.config_entries.async_update_entry(
        manager.entry, options={**manager.entry.options, CONF_NOTIFY: phones}
    )
    connection.send_result(msg["id"])


@websocket_api.websocket_command({
    vol.Required("type"): "cook_manager/test_probes",
    vol.Required("on"): bool,
})
@websocket_api.require_admin
@callback
def use_test_probes(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Add made-up probes, or remove them."""
    if (manager := _allowed(hass, connection, msg)) is None:
        return
    (test_probes.add if msg["on"] else test_probes.remove)(hass, manager.entry)
    connection.send_result(msg["id"])

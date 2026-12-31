"""When silence from a probe means that it dropped out."""

from __future__ import annotations

from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .engine import Mode
from .entity import ProbeEntity
from .manager import CookManagerEntry


async def async_setup_entry(
    hass: HomeAssistant, entry: CookManagerEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the entities."""
    manager = entry.runtime_data
    for probe_id in manager.subentries:
        async_add_entities(
            [DropoutAlert(manager, probe_id, "dropout_alert")], config_subentry_id=probe_id
        )


class DropoutAlert(ProbeEntity, SelectEntity):
    """The mode that the probe is set to in the ThermoWorks app, or Custom."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = [mode.value for mode in Mode]  # noqa: RUF012

    @property
    def current_option(self) -> str:
        """Return the choice."""
        return self.probe.mode.value

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the mode that the probe's reports look like, if it's another one."""
        return {"suggested": self.probe.suggested}

    async def async_select_option(self, option: str) -> None:
        """Change the choice."""
        self.manager.apply(self.engine.set_mode(self.probe_id, Mode(option)))

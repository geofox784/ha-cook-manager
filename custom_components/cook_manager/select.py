"""Polling mode."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_POLLING
from .engine import Mode
from .entity import CookEntity
from .manager import CookManagerEntry


async def async_setup_entry(
    hass: HomeAssistant, entry: CookManagerEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the entity, if there is an interval to control."""
    if CONF_POLLING in entry.options:
        async_add_entities([PollingMode(entry.runtime_data, "polling_mode")])


class PollingMode(CookEntity, SelectEntity):
    """How often new readings are fetched. Changing it doesn't affect the cook."""

    _attr_options = [m.value for m in Mode]  # noqa: RUF012

    @property
    def current_option(self) -> str | None:
        """Return the mode, or None if the interval was set to something else."""
        return self.manager.polling_mode

    async def async_select_option(self, option: str) -> None:
        """Change the mode."""
        self.manager.apply(self.engine.set_mode(Mode(option), self.manager.now()))

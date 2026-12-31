"""When the cook started, which the user can change."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.datetime import DateTimeEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .entity import CookEntity
from .manager import CookManagerEntry


async def async_setup_entry(
    hass: HomeAssistant, entry: CookManagerEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the entity."""
    async_add_entities([StartTime(entry.runtime_data, "start_time")])


class StartTime(CookEntity, DateTimeEntity):
    """The start of the current or last cook. The card's chart follows it."""

    @property
    def native_value(self) -> datetime | None:
        """Return the time."""
        started = self.engine.started
        return None if started is None else dt_util.utc_from_timestamp(started)

    async def async_set_value(self, value: datetime) -> None:
        """Move the start."""
        try:
            self.engine.set_started(value.timestamp(), self.manager.now())
        except ValueError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key=f"start_time_{err}"
            ) from err
        self.manager.apply()

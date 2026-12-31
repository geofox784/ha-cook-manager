"""Start, end, and arm every meat probe at the master target."""

from __future__ import annotations

from collections.abc import Callable

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .engine import Engine, Notify
from .entity import CookEntity
from .manager import CookManagerEntry, Manager

BUTTONS: dict[str, Callable[[Engine, float], list[Notify]]] = {
    "start_cook": Engine.start,
    "end_cook": Engine.end,
    "apply_to_all": Engine.apply_master,
}


async def async_setup_entry(
    hass: HomeAssistant, entry: CookManagerEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the entities."""
    async_add_entities(CookButton(entry.runtime_data, key) for key in BUTTONS)


class CookButton(CookEntity, ButtonEntity):
    """A button."""

    def __init__(self, manager: Manager, key: str) -> None:
        """Remember what to do."""
        super().__init__(manager, key)
        self._press = BUTTONS[key]

    async def async_press(self) -> None:
        """Do it."""
        self.manager.apply(self._press(self.engine, self.manager.now()))

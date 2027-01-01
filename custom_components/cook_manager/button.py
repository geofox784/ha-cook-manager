"""Start, end, undo an end, and arm every food probe at the master target."""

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
    "undo_end": Engine.undo_end,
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
        self._key = key
        self._press = BUTTONS[key]

    @property
    def available(self) -> bool:
        """Return whether there's anything to undo."""
        return self._key != "undo_end" or self.engine.can_undo(self.manager.now())

    async def async_press(self) -> None:
        """Do it."""
        self.manager.apply(self._press(self.engine, self.manager.now()))

"""Fixes offered under Settings, Repairs."""

from __future__ import annotations

from typing import Any

import probatio as vol
from homeassistant.components.repairs import RepairsFlow, RepairsFlowResult
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .const import POLL_SECONDS


class PollingFlow(RepairsFlow):
    """Set the source's polling interval, once the user agrees."""

    def __init__(self, details: dict[str, str]) -> None:
        """Take the issue's details: which number to set, and what it is now."""
        self._details = details
        self._entity_id = details["entity_id"]

    async def async_step_init(self, _input: dict[str, Any] | None = None) -> RepairsFlowResult:
        """Start by asking."""
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Ask, then change it. If it doesn't take effect, the issue comes back."""
        if user_input is None:
            return self.async_show_form(
                step_id="confirm", data_schema=vol.Schema({}),
                description_placeholders=self._details,
            )
        try:
            await self.hass.services.async_call(
                self._entity_id.split(".")[0], "set_value",
                {"entity_id": self._entity_id, "value": POLL_SECONDS}, blocking=True,
            )
        except (HomeAssistantError, vol.Invalid):
            return self.async_abort(reason="failed", description_placeholders=self._details)
        return self.async_create_entry(data={})


async def async_create_fix_flow(
    hass: HomeAssistant, issue_id: str, data: dict[str, str | int | float | None] | None
) -> RepairsFlow:
    """Return the fix. The polling interval is the only issue that has one."""
    assert data
    return PollingFlow({key: str(value) for key, value in data.items()})

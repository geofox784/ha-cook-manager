"""Keeps recent source updates, to measure how long readings take to arrive.

Values are logged as the source gave them, before Cook Manager filters anything.
The log is only in memory, so it starts again when Cook Manager reloads.
"""

from __future__ import annotations

from collections import deque
from datetime import datetime
from typing import Any

from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.util import dt as dt_util

MAX_ROWS = 1500  # for each probe: 12 hours when polling every 30 seconds, 6 at every 15
COLUMNS = (
    "arrived", "temperature", "reading_saved", "channel_last_seen", "probe_last_seen",
    "scan_interval",
)


class ReadingLog:
    """A row for each update of one probe, whether or not anything changed."""

    def __init__(
        self, hass: HomeAssistant, temperature: str, last_seen: str | None, interval: str | None
    ) -> None:
        """Take the entity ids to log. The last two may not exist."""
        self._hass = hass
        self._temperature = temperature
        self._last_seen = last_seen
        self._interval = interval
        self._arrived: datetime | None = None  # set while a row is waiting to be written
        self._rows: deque[tuple[Any, ...]] = deque(maxlen=MAX_ROWS)

    @property
    def entities(self) -> list[str]:
        """Return the entities whose updates should be passed to `on_update`."""
        return [e for e in (self._temperature, self._last_seen) if e]

    @callback
    def on_update(self, _event: Event) -> None:
        """Note the time, and write a row once the source has updated all its entities."""
        if self._arrived is None:
            self._arrived = dt_util.utcnow()
            self._hass.loop.call_soon(self._write)

    @callback
    def _write(self) -> None:
        state = self._hass.states.get(self._temperature)
        attributes = state.attributes if state else {}
        self._rows.append((
            self._arrived.isoformat(timespec="milliseconds") if self._arrived else None,
            state.state if state else None,
            attributes.get("last_telemetry_saved"),
            attributes.get("last_seen"),
            self._state(self._last_seen),
            self._state(self._interval),
        ))
        self._arrived = None

    def _state(self, entity_id: str | None) -> str | None:
        state = self._hass.states.get(entity_id) if entity_id else None
        return state.state if state else None

    def dump(self) -> dict[str, Any]:
        """Return the log, oldest first. Each row is one line, to keep the download short."""
        return {
            "columns": ",".join(COLUMNS),
            "rows": [",".join("" if v is None else str(v) for v in row) for row in self._rows],
        }

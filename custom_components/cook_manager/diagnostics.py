"""Download diagnostics."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .const import CONF_NOTIFY
from .manager import CookManagerEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: CookManagerEntry
) -> dict[str, Any]:
    """Return everything useful, without the phones' names."""
    manager = entry.runtime_data
    now = manager.now()
    return {
        "options": {k: v for k, v in entry.options.items() if k != CONF_NOTIFY},
        "phones": len(manager.phones),
        "phones_off": len(manager.phones_off),
        "engine": manager.engine.dump(),
        "probes": {
            p.id: {
                **manager.subentries[p.id].data,
                "age": p.age(now),
                "connected": manager.engine.connected(p, now),
                "silent_after": p.silent_after + manager.engine.slow_poll,
                "stale_after": p.stale_after,
                "rate": manager.engine.rate(p, now),
                "history": [(round(t - now), v) for t, v in p.history],
                "reading_log": manager.logs[p.id].dump(),
            }
            for p in manager.engine.probes.values()
        },
        "gateway_ok": manager.engine.gateway_ok(now),
    }

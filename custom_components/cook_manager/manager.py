"""Connects the cooking engine to Home Assistant."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED, UnitOfTemperature
from homeassistant.core import CoreState, Event, HomeAssistant, State, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_state_report_event,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import TemperatureConverter

from .const import (
    CONF_GATEWAY,
    CONF_POLLING,
    CONF_ROLE,
    CONF_TEMPERATURE,
    DOMAIN,
    FREE_REQUESTS_PER_DAY,
    SUBENTRY_PROBE,
    THERMOWORKS,
)
from .engine import Effect, Engine, Mode, Notify, Probe, Role, SetPolling
from .notifications import ACTION_EVENT, Notifications
from .reading_log import ReadingLog

_LOGGER = logging.getLogger(__name__)

TICK = timedelta(seconds=15)
POLL_RETRY = 60  # seconds between attempts to change the interval
MIN_STALE = 180.0
FAHRENHEIT = UnitOfTemperature.FAHRENHEIT

type CookManagerEntry = ConfigEntry[Manager]


def _number(state: State | None) -> float | None:
    try:
        return float(state.state) if state else None
    except ValueError:
        return None


def _timestamp(value: Any) -> float | None:
    if isinstance(value, datetime):
        return value.timestamp()
    parsed = dt_util.parse_datetime(value) if isinstance(value, str) else None
    return parsed.timestamp() if parsed else None


class Manager:
    """Feeds readings to the engine and carries out what it asks for."""

    def __init__(self, hass: HomeAssistant, entry: CookManagerEntry) -> None:
        """Create the engine from the configured probes."""
        self.hass = hass
        self.entry = entry
        self.engine = Engine()
        self.engine.has_gateway = CONF_GATEWAY in entry.options
        self.engine.remind_fast = 86400 / entry.options[Mode.FAST] > FREE_REQUESTS_PER_DAY
        self.notifications = Notifications(self)
        self.hub_device_id = dr.async_get(hass).async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, entry.entry_id)},
            name="Cook Manager",
            entry_type=dr.DeviceEntryType.SERVICE,
        ).id
        self.subentries: dict[str, ConfigSubentry] = {
            s.subentry_id: s
            for s in entry.subentries.values()
            if s.subentry_type == SUBENTRY_PROBE
        }
        self._by_entity = {s.data[CONF_TEMPERATURE]: i for i, s in self.subentries.items()}
        for probe_id, sub in self.subentries.items():
            role = Role(sub.data[CONF_ROLE])
            target = 203.0 if role is Role.MEAT else 275.0
            self.engine.probes[probe_id] = Probe(probe_id, role, high_target=target)
        self.logs = {
            probe_id: ReadingLog(
                hass, entity_id, self._sibling(entity_id, "-last-seen"),
                entry.options.get(CONF_POLLING),
            )
            for entity_id, probe_id in self._by_entity.items()
        }
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self._listeners: list[Callable[[], None]] = []
        self._interval: float | None = None  # the last known actual polling interval
        self._wanted: int | None = None  # an interval that hasn't taken effect yet
        self._tried = 0.0
        self._poll_lock = asyncio.Lock()

    async def async_start(self) -> None:
        """Restore the last session and start listening."""
        if saved := await self._store.async_load():
            self.engine.load(saved)
            self._wanted = saved.get("wanted_interval")
        entry, options = self.entry, self.entry.options
        entities = list(self._by_entity)
        if entities:
            for track in (async_track_state_change_event, async_track_state_report_event):
                entry.async_on_unload(track(self.hass, entities, self._on_reading))
                for log in self.logs.values():
                    entry.async_on_unload(track(self.hass, log.entities, log.on_update))
        if others := [options[k] for k in (CONF_GATEWAY, CONF_POLLING) if k in options]:
            entry.async_on_unload(
                async_track_state_change_event(self.hass, others, self._on_other)
            )
        entry.async_on_unload(async_track_time_interval(self.hass, self._on_tick, TICK))
        entry.async_on_unload(
            self.hass.bus.async_listen(ACTION_EVENT, self.notifications.handle_action)
        )
        self._read_others()
        for entity_id in entities:
            self._read(entity_id, self.hass.states.get(entity_id))
        if self.hass.state is CoreState.running:
            self._check_missing()
        else:
            entry.async_on_unload(
                self.hass.bus.async_listen(EVENT_HOMEASSISTANT_STARTED, self._check_missing)
            )

    async def async_stop(self) -> None:
        """Save everything."""
        await self._store.async_save(self._dump())

    def _dump(self) -> dict[str, Any]:
        return self.engine.dump() | {"wanted_interval": self._wanted}

    # Helpers

    @staticmethod
    def now() -> float:
        """Return the current time."""
        return dt_util.utcnow().timestamp()

    def probe_name(self, probe_id: str) -> str:
        """Return a probe's name."""
        return self.subentries[probe_id].title

    def format_temperature(self, value: float | None) -> str:
        """Return a temperature in the user's own unit."""
        if value is None:
            return "unknown"
        unit = self.hass.config.units.temperature_unit
        return f"{TemperatureConverter.convert(value, FAHRENHEIT, unit):.0f}{unit}"

    @callback
    def listen(self, update: Callable[[], None]) -> Callable[[], None]:
        """Call `update` whenever anything may have changed."""
        self._listeners.append(update)
        return lambda: self._listeners.remove(update)

    @callback
    def apply(self, effects: Iterable[Effect] = (), save_in: float = 1) -> None:
        """Carry out effects, update entities and save."""
        for effect in effects:
            if isinstance(effect, Notify):
                self.hass.async_create_task(self.notifications.async_send(effect))
            elif isinstance(effect, SetPolling):
                self._wanted = int(self.entry.options[effect.mode])
                self._tried = 0
        self._change_polling()
        for update in list(self._listeners):
            update()
        self._store.async_delay_save(self._dump, save_in)

    # Readings

    @callback
    def _on_reading(self, event: Event) -> None:
        self._read(event.data["entity_id"], event.data["new_state"])

    @callback
    def _read(self, entity_id: str, new: State | None) -> None:
        value = _number(new)
        if new is None or value is None:
            return  # unavailable: the last reading simply gets older
        unit = new.attributes.get("unit_of_measurement", FAHRENHEIT)
        if unit not in TemperatureConverter.VALID_UNITS:
            return
        # Prefer when the source says it measured this. A frozen value keeps its old time.
        at = _timestamp(new.attributes.get("last_telemetry_saved")) or _timestamp(
            new.attributes.get("last_seen")
        )
        if at is None:
            at = new.last_reported.timestamp()
        probe_id = self._by_entity[entity_id]
        probe = self.engine.probes[probe_id]
        last = probe.last
        effects = self.engine.sample(
            probe_id, TemperatureConverter.convert(value, unit, FAHRENHEIT), at, self.now()
        )
        if effects or probe.last != last:
            self.apply(effects, save_in=1 if effects else 30)

    @callback
    def _on_other(self, _event: Event) -> None:
        self._read_others()
        self.apply(save_in=30)

    @callback
    def _read_others(self) -> None:
        """Read the gateway and the polling interval, and set how old is too old."""
        options = self.entry.options
        gateway = self.hass.states.get(options.get(CONF_GATEWAY, ""))
        if gateway and (seen := _timestamp(gateway.state)) is not None:
            self.engine.gateway_seen(min(seen, self.now()))
        interval = _number(self.hass.states.get(options.get(CONF_POLLING, "")))
        if interval is not None:
            if interval != self._interval:
                self._interval = interval
                if interval == self._wanted:
                    self._wanted = None
                elif self._wanted is None:
                    # Changed somewhere else; follow it if it's one of ours
                    for mode in Mode:
                        if options[mode] == interval and mode is not self.engine.mode:
                            self.engine.set_mode(mode, self.now())
                            break
            elif interval == self._wanted:
                self._wanted = None

        for probe_id, sub in self.subentries.items():
            transmit = self._transmit_interval(sub.data[CONF_TEMPERATURE])
            self.engine.probes[probe_id].stale_after = self._stale_after(transmit)
        self.engine.gateway_stale_after = self._stale_after(
            self._transmit_interval(options.get(CONF_GATEWAY, ""))
        )

    def _stale_after(self, transmit: float) -> float:
        """Allow for a missed transmission and a slow poll before calling a reading old."""
        return max(MIN_STALE, (self._interval or 0) + 2 * transmit + 60)

    def _transmit_interval(self, entity_id: str) -> float:
        """Return how often the device behind an entity reports, or 0 if unknown."""
        other = self._sibling(entity_id, "-transmit-interval")
        return (_number(self.hass.states.get(other)) or 0) if other else 0

    def _sibling(self, entity_id: str, suffix: str) -> str | None:
        """Return another ThermoWorks entity of the same device, by the end of its unique id."""
        registry = er.async_get(self.hass)
        entity = registry.async_get(entity_id)
        if entity is None or entity.device_id is None or entity.platform != THERMOWORKS:
            return None
        for other in er.async_entries_for_device(registry, entity.device_id):
            if other.unique_id.endswith(suffix):
                return other.entity_id
        return None

    @callback
    def _on_tick(self, _now: datetime) -> None:
        self._read_others()
        effects = self.engine.tick(self.now())
        self.apply(effects, save_in=1 if effects else 300)

    @callback
    def _check_missing(self, _event: Event | None = None) -> None:
        """Report sources that no longer exist, rather than guessing a replacement."""
        used = {**self._by_entity}
        for key in (CONF_GATEWAY, CONF_POLLING):
            if key in self.entry.options:
                used[self.entry.options[key]] = key
        registry = er.async_get(self.hass)
        for entity_id, owner in used.items():
            issue = f"missing_{owner}"
            if self.hass.states.get(entity_id) or registry.async_get(entity_id):
                ir.async_delete_issue(self.hass, DOMAIN, issue)
                continue
            ir.async_create_issue(
                self.hass, DOMAIN, issue,
                is_fixable=False,
                severity=ir.IssueSeverity.ERROR,
                translation_key="missing_entity",
                translation_placeholders={"entity_id": entity_id},
            )

    # Polling

    @property
    def polling_mode(self) -> Mode | None:
        """Return the polling mode, or None if the interval isn't one of the three."""
        mode = self.engine.mode
        if self._wanted is not None or self._interval == self.entry.options[mode]:
            return mode
        return None

    @callback
    def _change_polling(self) -> None:
        if CONF_POLLING not in self.entry.options:
            self._wanted = None
        elif self._wanted is not None and self.now() - self._tried >= POLL_RETRY:
            self._tried = self.now()
            self.hass.async_create_task(self._async_change_polling())

    async def _async_change_polling(self) -> None:
        """Set the interval on the source. Retried until the source shows it.

        ThermoWorks Cloud reloads when this changes, so its entities, including this one,
        briefly disappear. They stay away if its request limit has run out.
        """
        async with self._poll_lock:
            entity_id = self.entry.options[CONF_POLLING]
            state = self.hass.states.get(entity_id)
            wanted = self._wanted
            if wanted is None or _number(state) is None:
                return
            if _number(state) == wanted:
                self._wanted = None
                return
            try:
                await self.hass.services.async_call(
                    entity_id.split(".")[0], "set_value",
                    {"entity_id": entity_id, "value": wanted}, blocking=True,
                )
            except Exception as err:
                _LOGGER.warning("Couldn't set polling to %s s, will retry: %s", wanted, err)

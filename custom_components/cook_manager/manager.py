"""Connects the cooking engine to Home Assistant."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.config_entries import ConfigEntry, ConfigEntryState, ConfigSubentry
from homeassistant.const import CONF_NAME, EVENT_HOMEASSISTANT_STARTED, UnitOfTemperature
from homeassistant.core import CoreState, Event, HomeAssistant, State, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_state_report_event,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify
from homeassistant.util.unit_conversion import TemperatureConverter

from . import settings as setting_rules
from . import texts, thermoworks
from .const import (
    COLORS,
    CONF_COLOR,
    CONF_DEMO,
    CONF_FIRST_NAME,
    CONF_GATEWAY,
    CONF_LIMIT,
    CONF_LIMIT_ALERT,
    CONF_NOTIFY,
    CONF_POLLING,
    CONF_ROLE,
    CONF_TEMPERATURE,
    DOMAIN,
    ISSUE_POLLING,
    POLL_SECONDS,
    SIGNAL_SETTINGS,
    SUBENTRY_PROBE,
    THERMOWORKS,
    VERSION,
)
from .engine import Engine, Mode, Notify, Probe, Role
from .notifications import ACTION_EVENT, Notifications
from .reading_log import ReadingLog
from .settings import Level, What

TICK = timedelta(seconds=5)
MIN_STALE = 180.0
MIN_GATEWAY_STALE = 90.0  # a gateway reports every 30 seconds, so this allows one lost report
GATEWAY_TRANSMIT = 60.0  # the longest it can be set to, for when we don't know
FAHRENHEIT = UnitOfTemperature.FAHRENHEIT

type CookManagerEntry = ConfigEntry[Manager]


@callback
def running_manager(hass: HomeAssistant) -> Manager | None:
    """Return the manager, or None while Cook Manager isn't running."""
    entries = hass.config_entries.async_entries(DOMAIN)
    loaded = entries and entries[0].state is ConfigEntryState.LOADED
    return entries[0].runtime_data if loaded else None


def number_in(state: State | None) -> float | None:
    """Return an entity's state if it is a number."""
    try:
        return float(state.state) if state else None
    except ValueError:
        return None


def _timestamp(value: Any) -> float | None:
    if isinstance(value, datetime):
        return value.timestamp()
    parsed = dt_util.parse_datetime(value) if isinstance(value, str) else None
    return parsed.timestamp() if parsed else None


def phone_name(hass: HomeAssistant, service: str) -> str:
    """Return what the owner calls a phone, if the companion app says."""
    service = service.removeprefix("notify.")
    for entry in hass.config_entries.async_entries("mobile_app"):
        name = entry.data.get("device_name", "")
        if name and slugify(f"mobile_app_{name}") == service:
            return name
    return service.removeprefix("mobile_app_").replace("_", " ").capitalize()


@callback
def phone_services(hass: HomeAssistant) -> list[str]:
    """Return what can notify a phone or tablet with the Home Assistant app."""
    return sorted(
        name for name in hass.services.async_services().get("notify", {})
        if name.startswith("mobile_app_")
    )


class Manager:
    """Feeds readings to the engine and carries out what it asks for."""

    def __init__(self, hass: HomeAssistant, entry: CookManagerEntry) -> None:
        """Create the engine from the configured probes."""
        self.hass = hass
        self.entry = entry
        self.engine = Engine()
        self.engine.settings = setting_rules.defaults(self.celsius)
        self.phones: list[str] = entry.options.get(CONF_NOTIFY, [])
        self.phones_off: set[str] = set()
        self.setup = self.setup_of(entry)
        self.engine.has_gateway = CONF_GATEWAY in entry.options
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
        self._sensors: dict[str, list[str]] = {}  # every sensor in each probe
        self._inside: dict[str, list[str]] = {}  # the same, for probes with a limit
        for probe_id, sub in self.subentries.items():
            role = Role(sub.data[CONF_ROLE])
            probe = self.engine.probes[probe_id] = Probe(probe_id, role)
            if role is Role.AMBIENT:
                probe.high.target, probe.low.target = 300.0, 175.0
            if sub.data.get(CONF_DEMO):  # stays off phones, and doesn't start a cook by itself
                probe.demo, probe.notify = True, False
                probe.start_ready = probe.warm_ready = False
            entity_id = sub.data[CONF_TEMPERATURE]
            # Probes added before 0.1.3 have no choice saved, so they get the rated limit
            # An RFX MEAT ships in 3° mode. What it's really set to can't be read
            probe.mode = Mode.RFX_3 if thermoworks.is_rfx_meat(hass, entity_id) else Mode.CUSTOM
            self._sensors[probe_id] = thermoworks.sensors_inside(hass, entity_id)
            probe.limit = (
                sub.data[CONF_LIMIT] if CONF_LIMIT in sub.data
                else thermoworks.rated_limit(hass, entity_id)
            )
            if probe.limit is not None:
                self._inside[probe_id] = self._sensors[probe_id]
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

    async def async_start(self) -> None:
        """Restore the last session and start listening."""
        if saved := await self._store.async_load():
            self.engine.load(saved)
            self.phones_off = set(saved.get("phones_off", []))
        self.engine.since = self.now()  # nothing could be heard while we weren't running
        entry, options = self.entry, self.entry.options
        entities = list(self._by_entity)
        if entities:
            for track in (async_track_state_change_event, async_track_state_report_event):
                entry.async_on_unload(track(self.hass, entities, self._on_reading))
                for log in self.logs.values():
                    entry.async_on_unload(track(self.hass, log.entities, log.on_update))
        for probe_id, inside in self._inside.items():
            for track in (async_track_state_change_event, async_track_state_report_event):
                entry.async_on_unload(track(self.hass, inside, self._on_inside(probe_id)))
        if others := [options[k] for k in (CONF_GATEWAY, CONF_POLLING) if k in options]:
            entry.async_on_unload(
                async_track_state_change_event(self.hass, others, self._on_other)
            )
        entry.async_on_unload(async_track_time_interval(self.hass, self._on_tick, TICK))
        entry.async_on_unload(
            self.hass.bus.async_listen(ACTION_EVENT, self.notifications.handle_action)
        )
        if CONF_POLLING not in options:
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_POLLING)
        self._read_others()
        for entity_id in entities:
            self._read(entity_id, self.hass.states.get(entity_id))
        for probe_id in self._inside:
            self._read_inside(probe_id)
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
        return self.engine.dump() | {"phones_off": sorted(self.phones_off)}

    # Helpers

    @staticmethod
    def setup_of(entry: CookManagerEntry) -> Any:
        """Return everything in an entry that takes a reload to change. Names don't."""
        return dict(entry.options), {
            i: {k: v for k, v in s.data.items() if k not in (CONF_LIMIT_ALERT, CONF_FIRST_NAME)}
            for i, s in entry.subentries.items()
        }

    @property
    def celsius(self) -> bool:
        """Return whether the user's own unit is Celsius."""
        return self.hass.config.units.temperature_unit == UnitOfTemperature.CELSIUS

    @staticmethod
    def now() -> float:
        """Return the current time."""
        return dt_util.utcnow().timestamp()

    def probe_name(self, probe_id: str) -> str:
        """Return a probe's name."""
        return self.entry.subentries[probe_id].title

    def first_name(self, probe_id: str) -> str:
        """Return the name a probe had before it was renamed on the card."""
        return self.entry.subentries[probe_id].data.get(CONF_FIRST_NAME, self.probe_name(probe_id))

    def rename_probes(self) -> None:
        """Give every probe's device the name that its setup has now."""
        registry = dr.async_get(self.hass)
        for i in self.subentries:
            device = registry.async_get_device_by_identifier((DOMAIN, i), self.entry.entry_id)
            if device and device.name != self.probe_name(i):
                registry.async_update_device(device.id, name=self.probe_name(i))

    def limit_level(self, probe_id: str) -> Level:
        """Return how a probe's "too hot" alert is sent. Changing that takes no reload."""
        return Level(self.entry.subentries[probe_id].data.get(CONF_LIMIT_ALERT, Level.CRITICAL))

    def alarm_reaches_phone(self, probe: Probe) -> bool:
        """Return whether any phone is told when one of a probe's alarms triggers."""
        return (
            probe.notify and self.engine.settings.level(probe.role) is not Level.OFF
            and any(phone not in self.phones_off for phone in self.phones)
        )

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
    def apply(self, notes: Iterable[Notify] = (), save_in: float = 1) -> None:
        """Send notifications, update entities and save."""
        for note in notes:
            self.hass.async_create_task(self.notifications.async_send(note))
        for update in list(self._listeners):
            update()
        self._store.async_delay_save(self._dump, save_in)

    # Settings

    @callback
    def change_settings(self, changes: dict[str, Any]) -> None:
        """Change settings to what the user entered. Raises ValueError if one isn't allowed."""
        new = setting_rules.changed(self.engine.settings, changes, self.celsius)
        self.engine.change_settings(self.now(), new)
        self._read_others()
        self.apply()
        async_dispatcher_send(self.hass, SIGNAL_SETTINGS)

    @callback
    def change_probe(self, probe_id: str, changes: dict[str, Any]) -> None:
        """Change a probe's own settings. Its role, color and limit take a reload."""
        if "charted" in changes:
            self.engine.probes[probe_id].charted = changes["charted"]
            self.apply()
            async_dispatcher_send(self.hass, SIGNAL_SETTINGS)
        sub = self.entry.subentries[probe_id]
        data: dict[str, Any] = {
            key: str(changes[key]) for key in (CONF_ROLE, CONF_COLOR, CONF_LIMIT_ALERT)
            if key in changes
        }
        if CONF_LIMIT in changes:
            limit = changes[CONF_LIMIT]
            data[CONF_LIMIT] = None if limit is None else round(
                setting_rules.from_shown(What.TEMPERATURE, limit, self.celsius), 1
            )
        title = sub.title
        if CONF_NAME in changes:  # an empty one brings back the first name
            first = self.first_name(probe_id)
            title = changes[CONF_NAME].strip() or first
            data[CONF_FIRST_NAME] = first
        self.hass.config_entries.async_update_subentry(
            self.entry, sub, title=title, data={**sub.data, **data}
        )

    def describe_settings(self) -> dict[str, Any]:
        """Return everything that the card's gear needs besides entities."""
        registry = dr.async_get(self.hass)
        devices = {
            i: registry.async_get_device_by_identifier((DOMAIN, i), self.entry.entry_id)
            for i in self.engine.probes
        }
        gateway = self.battery_of(self.entry.options.get(CONF_GATEWAY, ""))
        chosen = {phone.removeprefix("notify.") for phone in self.phones}
        return {
            "version": VERSION,  # the card in an open browser can be older
            "settings": setting_rules.describe(self.engine.settings, self.celsius),
            "presets": {
                "presets": setting_rules.describe_presets(setting_rules.PRESETS, self.celsius),
                "ambient_presets": setting_rules.describe_presets(
                    setting_rules.AMBIENT_PRESETS, self.celsius
                ),
            },
            "texts": texts.describe(),
            "colors": COLORS,
            "probes": {
                d.id: {
                    "role": self.engine.probes[i].role,
                    "color": self.subentries[i].data[CONF_COLOR],
                    "first_name": self.first_name(i),
                    "charted": self.engine.probes[i].charted,
                    "battery": (
                        battery := self.battery_of(self.subentries[i].data[CONF_TEMPERATURE])
                    ),
                    "wired": battery is not None and battery == gateway,  # to the gateway
                    "limit": setting_rules.to_shown(
                        What.TEMPERATURE, self.engine.probes[i].limit, self.celsius
                    ),
                    "limit_alert": self.limit_level(i),
                }
                for i, d in devices.items() if d
            },
            "gateway_device": self.device_of(self.entry.options.get(CONF_GATEWAY)),
            "polling": None if self._interval in (None, POLL_SECONDS) else {
                "entity_id": self.entry.options.get(CONF_POLLING),
                "current": self._interval,
                "expected": POLL_SECONDS,
            },
            "demo_probes": any(s.data.get(CONF_DEMO) for s in self.subentries.values()),
            "more_phones": [
                {"service": service, "name": phone_name(self.hass, service)}
                for service in phone_services(self.hass) if service not in chosen
            ],
        }

    # Readings

    @callback
    def _on_reading(self, event: Event) -> None:
        self._read(event.data["entity_id"], event.data["new_state"])

    @staticmethod
    def _measured(new: State | None) -> tuple[float, float, float] | None:
        """Return a reading in °F, when it was measured and when its probe was last seen.

        A probe can be seen without a new measurement. But without any reading it doesn't count
        as seen: a probe wired to a gateway can be unplugged while the gateway is still there.
        """
        value = number_in(new)
        if new is None or value is None:
            return None
        unit = new.attributes.get("unit_of_measurement", FAHRENHEIT)
        if unit not in TemperatureConverter.VALID_UNITS:
            return None
        # Prefer when the source says it measured this. A frozen value keeps its old time.
        seen = _timestamp(new.attributes.get("last_seen"))
        at = _timestamp(new.attributes.get("last_telemetry_saved")) or seen
        if at is None:
            at = new.last_reported.timestamp()
        return TemperatureConverter.convert(value, unit, FAHRENHEIT), at, max(at, seen or 0)

    @callback
    def _read(self, entity_id: str, new: State | None) -> None:
        if (measured := self._measured(new)) is None:
            return  # unavailable: the last reading simply gets older
        value, at, seen = measured
        probe_id = self._by_entity[entity_id]
        probe = self.engine.probes[probe_id]
        last = probe.last
        self.engine.heard(probe_id, seen, self.now())
        notes = self.engine.sample(probe_id, value, at, self.now())
        if notes or probe.last != last:
            self.apply(notes, save_in=1 if notes else 30)

    def _on_inside(self, probe_id: str) -> Callable[[Event], None]:
        return callback(lambda _event: self._read_inside(probe_id))

    @callback
    def _read_inside(self, probe_id: str) -> None:
        """Check the hottest of a probe's sensors against what the probe can take."""
        probe = self.engine.probes[probe_id]
        measured = [self._measured(self.hass.states.get(e)) for e in self._inside[probe_id]]
        current = [m[0] for m in measured if m and self.now() - m[1] <= probe.stale_after]
        before = probe.too_hot
        notes = self.engine.check_limit(probe_id, max(current)) if current else []
        if probe.too_hot != before:
            self.apply(notes)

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
        interval = number_in(self.hass.states.get(options.get(CONF_POLLING, "")))
        if interval is not None:
            if interval != self._interval:  # the card warns about a wrong one
                self._interval = interval
                async_dispatcher_send(self.hass, SIGNAL_SETTINGS)
            self.engine.slow_poll = max(0.0, interval - POLL_SECONDS)
            self._check_interval(interval)

        for probe_id, sub in self.subentries.items():
            transmit = self._transmit_interval(sub.data[CONF_TEMPERATURE])
            probe = self.engine.probes[probe_id]
            probe.stale_after = max(
                MIN_STALE, (self._interval or 0) + 2 * transmit + 60,
                probe.silent_after + self.engine.slow_poll,
            )
        transmit = self._transmit_interval(options.get(CONF_GATEWAY, "")) or GATEWAY_TRANSMIT
        usual = max(MIN_GATEWAY_STALE, (self._interval or POLL_SECONDS) + 2 * transmit + 15)
        # A longer time only delays the alert. The probes are still known to be out of reach
        chosen = self.engine.settings.gateway_after
        self.engine.gateway_stale_after = usual if chosen is None else min(usual, chosen)
        self.engine.gateway_alert_after = chosen or 0

    @callback
    def _check_interval(self, interval: float) -> None:
        """Warn while the source doesn't poll at the expected interval."""
        if interval == POLL_SECONDS:
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_POLLING)
            return
        details = {
            "entity_id": self.entry.options[CONF_POLLING],
            "current": f"{interval:g}",
            "expected": str(POLL_SECONDS),
        }
        ir.async_create_issue(
            self.hass, DOMAIN, ISSUE_POLLING,
            data=dict(details),
            is_fixable=True,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_POLLING,
            translation_placeholders=details,
        )

    def _observe(self) -> list[Notify]:
        """Check whether each probe's reports fit its mode.

        This runs on the clock, so the source has updated all of a probe's sensors by then. It
        needs to know that polling is fast enough to tell one report from the next.
        """
        if self._interval is None or self._interval > POLL_SECONDS:
            return []
        notes: list[Notify] = []
        for probe_id, sub in self.subentries.items():
            main = self._measured(self.hass.states.get(sub.data[CONF_TEMPERATURE]))
            if main is None:
                continue
            sensors = {e: self._measured(self.hass.states.get(e)) for e in self._sensors[probe_id]}
            temperatures = {e: m[0] for e, m in sensors.items() if m}
            notes += self.engine.observe(probe_id, main[2], temperatures)
        return notes

    def device_of(self, entity_id: str | None) -> str | None:
        """Return the device that an entity belongs to."""
        found = er.async_get(self.hass).async_get(entity_id) if entity_id else None
        return found.device_id if found else None

    def _check_batteries(self) -> list[Notify]:
        """Check every battery once. A probe that is wired to the gateway has no own one."""
        batteries: dict[str | None, str | None] = {
            self.battery_of(self.entry.options.get(CONF_GATEWAY, "")): None
        }
        for probe_id, sub in self.subentries.items():
            batteries.setdefault(self.battery_of(sub.data[CONF_TEMPERATURE]), probe_id)
        notes: list[Notify] = []
        for battery, probe_id in batteries.items():
            level = number_in(self.hass.states.get(battery)) if battery else None
            if level is not None:
                notes += self.engine.check_battery(probe_id, level, self.now())
        return notes

    def _transmit_interval(self, entity_id: str) -> float:
        """Return how often the device behind an entity reports, or 0 if unknown."""
        other = self._sibling(entity_id, "-transmit-interval")
        return (number_in(self.hass.states.get(other)) or 0) if other else 0

    def battery_of(self, entity_id: str) -> str | None:
        """Return the battery level sensor of the device behind an entity, of any brand."""
        registry = er.async_get(self.hass)
        entity = registry.async_get(entity_id)
        if entity is None or entity.device_id is None:
            return None
        return next((
            other.entity_id for other in er.async_entries_for_device(registry, entity.device_id)
            if other.domain == "sensor"
            and SensorDeviceClass.BATTERY in (other.device_class, other.original_device_class)
        ), None)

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
        notes = self._observe() + self._check_batteries() + self.engine.tick(self.now())
        self.apply(notes, save_in=1 if notes else 300)

    @callback
    def _check_missing(self, _event: Event | None = None) -> None:
        """Report sources that no longer exist, rather than guessing a replacement."""
        used = {
            e: i for e, i in self._by_entity.items() if not self.subentries[i].data.get(CONF_DEMO)
        }  # a demo probe's own sensor is only added after this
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

"""Setup screens."""

from __future__ import annotations

from typing import Any

import probatio as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryData,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.const import CONF_NAME, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector
from homeassistant.util.unit_conversion import TemperatureConverter

from . import demo_probes, thermoworks
from .const import (
    COLORS,
    CONF_COLOR,
    CONF_DEMOS,
    CONF_GATEWAY,
    CONF_LIMIT,
    CONF_LIMIT_ALERT,
    CONF_NOTIFY,
    CONF_POLLING,
    CONF_PROBES,
    CONF_ROLE,
    CONF_TEMPERATURE,
    DOMAIN,
    SUBENTRY_PROBE,
)
from .engine import Role
from .manager import phone_services
from .settings import Level

_TEMPERATURE = {"domain": "sensor", "device_class": "temperature"}


def _connections(hass: HomeAssistant) -> dict[Any, Any]:
    return {
        vol.Optional(CONF_NOTIFY, default=[]): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=phone_services(hass), multiple=True, custom_value=True
            )
        ),
        vol.Optional(CONF_GATEWAY): selector.EntitySelector(
            selector.EntitySelectorConfig(
                filter={"domain": "sensor", "device_class": "timestamp"}
            )
        ),
        vol.Optional(CONF_POLLING): selector.EntitySelector(
            selector.EntitySelectorConfig(filter={"domain": ["number", "input_number"]})
        ),
    }


def _limit_fields(hass: HomeAssistant) -> dict[Any, Any]:
    unit = hass.config.units.temperature_unit
    return {
        vol.Optional(CONF_LIMIT): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=0, max=2000, step="any", unit_of_measurement=unit,
                mode=selector.NumberSelectorMode.BOX,
            )
        ),
        vol.Required(CONF_LIMIT_ALERT, default=Level.CRITICAL.value): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[level.value for level in Level], translation_key=CONF_LIMIT_ALERT,
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        ),
    }


def _shown_limit(hass: HomeAssistant, limit: float | None) -> float | None:
    """Return a limit in the user's unit."""
    unit = hass.config.units.temperature_unit
    return None if limit is None else round(
        TemperatureConverter.convert(limit, UnitOfTemperature.FAHRENHEIT, unit), 1
    )


def _saved_limit(hass: HomeAssistant, user_input: dict[str, Any]) -> dict[str, Any]:
    """Return what to save. An empty limit is saved too, so it isn't filled in again."""
    limit = user_input.get(CONF_LIMIT)
    if limit is not None:
        limit = round(TemperatureConverter.convert(
            limit, hass.config.units.temperature_unit, UnitOfTemperature.FAHRENHEIT
        ), 1)
    return {CONF_LIMIT: limit, CONF_LIMIT_ALERT: user_input[CONF_LIMIT_ALERT]}


class CookManagerConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up Cook Manager."""

    VERSION = 1

    def __init__(self) -> None:
        """Start with nothing chosen."""
        self._options: dict[str, Any] = {}
        self._probes: list[ConfigSubentryData] = []
        self._demos = False
        self._asked = 0  # how many probes' limits have been answered

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the settings screen."""
        return CookManagerOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Return the kinds of things that can be added."""
        return {SUBENTRY_PROBE: ProbeFlow}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose probes, phones and polling, pre-filled with what was found."""
        if user_input is not None:
            taken: list[str] = []
            for entity_id in dict.fromkeys(user_input.pop(CONF_PROBES, [])):
                name, role, color = thermoworks.describe(self.hass, entity_id, taken)
                taken.append(color)
                self._probes.append(
                    ConfigSubentryData(
                        data={CONF_TEMPERATURE: entity_id, CONF_ROLE: role.value,
                              CONF_COLOR: color},
                        subentry_type=SUBENTRY_PROBE,
                        title=name,
                        unique_id=entity_id,
                    )
                )
            self._demos = user_input.pop(CONF_DEMOS, False)
            self._options = user_input
            return await self.async_step_limit()

        found = thermoworks.find(self.hass)
        schema = vol.Schema({
            vol.Optional(CONF_PROBES, default=[]): selector.EntitySelector(
                selector.EntitySelectorConfig(filter=_TEMPERATURE, multiple=True)
            ),
            vol.Optional(CONF_DEMOS, default=False): selector.BooleanSelector(),
            **_connections(self.hass),
        })
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, {
                CONF_PROBES: found.probes,
                CONF_GATEWAY: found.gateway_last_seen,
                CONF_POLLING: found.polling,
            }),
        )


    async def async_step_limit(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask what each probe can take, one at a time."""
        if user_input is not None:
            probe = self._probes[self._asked]
            probe["data"] = {**probe["data"], **_saved_limit(self.hass, user_input)}
            self._asked += 1
        if self._asked == len(self._probes):
            demos = demo_probes.describe([p["data"][CONF_COLOR] for p in self._probes])
            return self.async_create_entry(
                title="Cook Manager", data={}, options=self._options,
                subentries=self._probes + (demos if self._demos else []),
            )
        probe = self._probes[self._asked]
        rated = thermoworks.rated_limit(self.hass, probe["data"][CONF_TEMPERATURE])
        return self.async_show_form(
            step_id="limit",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(_limit_fields(self.hass)),
                {CONF_LIMIT: _shown_limit(self.hass, rated)},
            ),
            description_placeholders={"name": probe["title"]},
            last_step=self._asked == len(self._probes) - 1,
        )


class CookManagerOptionsFlow(OptionsFlow):
    """Change phones, gateway and the polling interval entity."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the settings."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        schema = vol.Schema(_connections(self.hass))
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(schema, self.config_entry.options),
        )


class ProbeFlow(ConfigSubentryFlow):
    """Add or change one probe."""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Add a probe."""
        return self._step("user", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Change a probe. Its alarm settings are kept."""
        return self._step("reconfigure", user_input)

    @callback
    def _step(self, step_id: str, user_input: dict[str, Any] | None) -> SubentryFlowResult:
        entry = self._get_entry()
        current = self._get_reconfigure_subentry() if step_id == "reconfigure" else None
        others = [s for s in entry.subentries.values() if s is not current]
        errors: dict[str, str] = {}
        values: dict[str, Any] = {}
        if current:
            limit = (
                current.data[CONF_LIMIT] if CONF_LIMIT in current.data
                else thermoworks.rated_limit(self.hass, current.data[CONF_TEMPERATURE])
            )
            values = {
                CONF_NAME: current.title, **current.data,
                CONF_LIMIT: _shown_limit(self.hass, limit),
            }
        else:
            values = {CONF_COLOR: min(COLORS, key=[s.data[CONF_COLOR] for s in others].count)}

        if user_input is not None:
            values = user_input
            entity_id = user_input[CONF_TEMPERATURE]
            if any(s.data[CONF_TEMPERATURE] == entity_id for s in others):
                errors[CONF_TEMPERATURE] = "already_used"
            else:
                data = {k: v for k, v in user_input.items() if k != CONF_NAME}
                data |= _saved_limit(self.hass, user_input)
                name = user_input[CONF_NAME]
                if current:
                    return self.async_update_and_abort(
                        entry, current, title=name, data=data, unique_id=entity_id
                    )
                if data[CONF_LIMIT] is None:  # the form couldn't suggest one before the sensor
                    data[CONF_LIMIT] = thermoworks.rated_limit(self.hass, entity_id)
                return self.async_create_entry(title=name, data=data, unique_id=entity_id)

        def choose(options: list[str], key: str) -> selector.SelectSelector:
            return selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=options, translation_key=key,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            )

        schema = vol.Schema({
            vol.Required(CONF_NAME): selector.TextSelector(),
            vol.Required(CONF_TEMPERATURE): selector.EntitySelector(
                selector.EntitySelectorConfig(filter=_TEMPERATURE)
            ),
            vol.Required(CONF_ROLE, default=Role.MEAT.value): choose(
                [r.value for r in Role], "role"
            ),
            vol.Required(CONF_COLOR, default=COLORS[0]): choose(COLORS, "color"),
            **_limit_fields(self.hass),
        })
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(schema, values),
            errors=errors,
        )

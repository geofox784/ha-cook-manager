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
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector

from . import thermoworks
from .const import (
    COLORS,
    CONF_COLOR,
    CONF_GATEWAY,
    CONF_NOTIFY,
    CONF_POLLING,
    CONF_PROBES,
    CONF_ROLE,
    CONF_TEMPERATURE,
    DEFAULT_INTERVALS,
    DOMAIN,
    SUBENTRY_PROBE,
)
from .engine import Role

_TEMPERATURE = {"domain": "sensor", "device_class": "temperature"}


def _connections(hass: HomeAssistant) -> dict[Any, Any]:
    phones = sorted(
        name for name in hass.services.async_services().get("notify", {})
        if name.startswith("mobile_app_")
    )
    return {
        vol.Optional(CONF_NOTIFY, default=[]): selector.SelectSelector(
            selector.SelectSelectorConfig(options=phones, multiple=True, custom_value=True)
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


class CookManagerConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up Cook Manager."""

    VERSION = 1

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
            taken: set[str] = set()
            probes: list[ConfigSubentryData] = []
            for entity_id in dict.fromkeys(user_input.pop(CONF_PROBES, [])):
                name, role, color = thermoworks.describe(self.hass, entity_id, taken)
                taken.add(color)
                probes.append(
                    ConfigSubentryData(
                        data={CONF_TEMPERATURE: entity_id, CONF_ROLE: role.value,
                              CONF_COLOR: color},
                        subentry_type=SUBENTRY_PROBE,
                        title=name,
                        unique_id=entity_id,
                    )
                )
            return self.async_create_entry(
                title="Cook Manager",
                data={},
                options=DEFAULT_INTERVALS | user_input,
                subentries=probes,
            )

        found = thermoworks.find(self.hass)
        schema = vol.Schema({
            vol.Optional(CONF_PROBES, default=[]): selector.EntitySelector(
                selector.EntitySelectorConfig(filter=_TEMPERATURE, multiple=True)
            ),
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


class CookManagerOptionsFlow(OptionsFlow):
    """Change phones, gateway and polling."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the settings."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        seconds = selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=15, max=3600, step=1, unit_of_measurement="s",
                mode=selector.NumberSelectorMode.BOX,
            )
        )
        schema = vol.Schema({
            **_connections(self.hass),
            **{vol.Required(k, default=v): seconds for k, v in DEFAULT_INTERVALS.items()},
        })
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
            values = {CONF_NAME: current.title, **current.data}
        elif free := [c for c in COLORS if c not in {s.data[CONF_COLOR] for s in others}]:
            values = {CONF_COLOR: free[0]}

        if user_input is not None:
            values = user_input
            entity_id = user_input[CONF_TEMPERATURE]
            if any(s.data[CONF_TEMPERATURE] == entity_id for s in others):
                errors[CONF_TEMPERATURE] = "already_used"
            else:
                data = {k: v for k, v in user_input.items() if k != CONF_NAME}
                name = user_input[CONF_NAME]
                if current:
                    return self.async_update_and_abort(
                        entry, current, title=name, data=data, unique_id=entity_id
                    )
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
        })
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(schema, values),
            errors=errors,
        )

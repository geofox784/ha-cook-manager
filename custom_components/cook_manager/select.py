"""Settings with a few choices."""

from __future__ import annotations

from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import COLORS, CONF_COLOR, CONF_LIMIT_ALERT, CONF_ROLE
from .engine import Mode, Role
from .entity import CookEntity, ProbeEntity
from .manager import CookManagerEntry, Manager
from .settings import RULES, Level, Range


async def async_setup_entry(
    hass: HomeAssistant, entry: CookManagerEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the entities."""
    manager = entry.runtime_data
    async_add_entities(Setting(manager, key) for key, rule in RULES.items() if rule.choices)
    for probe_id in manager.subentries:
        async_add_entities(
            [
                DropoutAlert(manager, probe_id),
                # The card has the role and the color under those names already
                ProbeSetting(manager, probe_id, "measures", CONF_ROLE, list(Role)),
                ProbeSetting(manager, probe_id, "probe_color", CONF_COLOR, COLORS),
                ProbeSetting(manager, probe_id, "limit_alert", CONF_LIMIT_ALERT, list(Level)),
            ],
            config_subentry_id=probe_id,
        )


class Setting(CookEntity, SelectEntity):
    """One setting for all probes."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, manager: Manager, key: str) -> None:
        """Take the choices from the setting's rule."""
        super().__init__(manager, key)
        self._key = key
        self._attr_options = [
            choice.value for choice in RULES[key].choices or ()
            # Near alarms needs a low and a high one, which only ambient probes have
            if (key, choice) != ("meat_chart_range", Range.ALARMS)
        ]
        self._attr_entity_registry_enabled_default = "chart" not in key and key != "layout"
        self.explain(key)

    @property
    def current_option(self) -> str:
        """Return the choice."""
        return getattr(self.engine.settings, self._key).value

    async def async_select_option(self, option: str) -> None:
        """Change the choice."""
        self.change_settings({self._key: option})


class ProbeSetting(ProbeEntity, SelectEntity):
    """What is kept with a probe's setup."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self, manager: Manager, probe_id: str, key: str, saved_as: str, options: list[str]
    ) -> None:
        """Remember where it's kept."""
        super().__init__(manager, probe_id, key)
        self._saved_as = saved_as
        self._attr_options = [str(option) for option in options]
        self.explain(saved_as)

    @property
    def current_option(self) -> str:
        """Return the choice."""
        if self._saved_as == CONF_LIMIT_ALERT:
            return self.manager.limit_level(self.probe_id).value
        return self.manager.entry.subentries[self.probe_id].data[self._saved_as]

    async def async_select_option(self, option: str) -> None:
        """Change the choice."""
        self.manager.change_probe(self.probe_id, {self._saved_as: option})
        self.async_write_ha_state()


class DropoutAlert(ProbeEntity, SelectEntity):
    """The mode that the probe is set to in the ThermoWorks app, or Custom."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = [mode.value for mode in Mode]  # noqa: RUF012

    def __init__(self, manager: Manager, probe_id: str) -> None:
        """Set the ids."""
        super().__init__(manager, probe_id, "dropout_alert")
        self.explain("dropout_alert")

    @property
    def current_option(self) -> str:
        """Return the choice."""
        return self.probe.mode.value

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the mode that the probe's reports look like, if it's another one."""
        return {"suggested": self.probe.suggested, **self._attr_extra_state_attributes}

    async def async_select_option(self, option: str) -> None:
        """Change the choice."""
        self.manager.apply(self.engine.set_mode(self.probe_id, Mode(option)))

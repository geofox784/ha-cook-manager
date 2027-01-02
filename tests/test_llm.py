"""What AI assistants can see and do, through Home Assistant's own API for them."""

import json

import probatio as vol
import pytest
from homeassistant.components.homeassistant.const import DATA_EXPOSED_ENTITIES
from homeassistant.components.homeassistant.exposed_entities import (
    async_expose_entity,
)
from homeassistant.const import UnitOfTemperature
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import llm
from homeassistant.setup import async_setup_component

from custom_components.cook_manager.const import DOMAIN

from .test_integration import ACTIVE, Kitchen

ASSISTANT = "conversation"
ALL = ("switch.red_high_alarm", "number.pit_high_alarm_temperature",
       "number.pit_low_alarm_temperature", "button.cook_manager_cook_start",
       "button.cook_manager_cook_end")


class Assistant:
    """An AI assistant that is connected to Home Assistant."""

    def __init__(self, kitchen):
        self.k, self.hass, self.user_id = kitchen, kitchen.hass, None

    def expose(self, *entity_ids, on=True):
        for entity_id in entity_ids:
            async_expose_entity(self.hass, ASSISTANT, entity_id, on)

    async def api(self):
        return await llm.async_get_api(self.hass, "assist", llm.LLMContext(
            platform="test", context=Context(user_id=self.user_id), language="en",
            assistant=ASSISTANT, device_id=None))

    async def tools(self):
        return {t.name.removeprefix(f"{DOMAIN}__"): t for t in (await self.api()).tools
                if t.name.startswith(DOMAIN)}

    async def call(self, tool, _api=None, **args):
        result = await (_api or await self.api()).async_call_tool(
            llm.ToolInput(f"{DOMAIN}__{tool}", args))
        await self.hass.async_block_till_done()
        json.dumps(result.data)
        return result

    async def probe(self, name, **args):
        data = (await self.call("get_status")).data
        return next(p for p in data["probes"] if p["name"] == name)


@pytest.fixture
async def kitchen(hass, freezer):
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "conversation", {})
    # Like a home where the user picks each entity
    hass.data[DATA_EXPOSED_ENTITIES].async_set_expose_new_entities(ASSISTANT, False)
    return await Kitchen(hass, freezer).start()


@pytest.fixture
async def ai(kitchen):
    return Assistant(kitchen)


async def test_only_what_is_exposed_is_offered(ai):
    assert await ai.tools() == {}
    assert "Cook Manager" not in (await ai.api()).api_prompt
    ai.expose("sensor.red_rate_of_rise_per_hour")
    assert set(await ai.tools()) == {"get_status"}
    assert "Cook Manager" in (await ai.api()).api_prompt
    assert [p["name"] for p in (await ai.call("get_status")).data["probes"]] == ["Red"]
    ai.expose("number.pit_low_alarm_temperature")
    tool = (await ai.tools())["set_alarm"]
    with pytest.raises(vol.Invalid):
        tool.parameters({"probes": ["Red"]})
    with pytest.raises(HomeAssistantError, match="high alarm on Pit"):
        await ai.call("set_alarm", probes=["Pit"])
    ai.expose("button.cook_manager_cook_start")
    assert set(await ai.tools()) == {"get_status", "set_alarm", "start_cook"}
    ai.expose("button.cook_manager_cook_end")
    assert set(await ai.tools()) == {
        "get_status", "set_alarm", "start_cook", "end_cook", "undo_end_cook"}
    assert await ai.hass.config_entries.async_unload(ai.k.entry.entry_id)
    assert await ai.tools() == {}


async def test_taking_access_away_works_at_once(ai):
    ai.expose(*ALL)
    api = await ai.api()
    ai.expose(*ALL, on=False)
    for tool, args in (("set_alarm", {"probes": ["Red"]}), ("start_cook", {}), ("end_cook", {})):
        with pytest.raises(HomeAssistantError):
            await ai.call(tool, _api=api, **args)
    assert ai.k.state(ACTIVE) == "off" and ai.k.state("switch.red_high_alarm") == "off"


async def test_tools_can_be_described_to_a_model(ai):
    ai.expose(*ALL)
    api = await ai.api()
    for tool in (await ai.tools()).values():
        assert tool.integration == DOMAIN and tool.title and tool.description
        schema = vol.to_openapi(
            tool.parameters, custom_serializer=api.custom_serializer, openapi_version="3.1.0")
        json.dumps(schema)
    schema = vol.to_openapi((await ai.tools())["set_alarm"].parameters,
                            custom_serializer=api.custom_serializer, openapi_version="3.1.0")
    fields = schema["properties"]
    assert fields["probes"]["items"]["enum"] == ["Red", "Pit"]
    assert fields["alarm"]["enum"] == ["high", "low"] and schema["required"] == ["probes"]
    assert (fields["temperature"]["minimum"], fields["temperature"]["maximum"]) == (32, 600)
    assert {n for n, t in (await ai.tools()).items() if t.annotations.read_only} == {"get_status"}


async def test_status(ai):
    k = ai.k
    ai.expose(*ALL)
    await k.do("set_value", "number.red_high_alarm_temperature", value=150)
    for n in range(24):
        await k.run(0.5, red=60 + n, pit=250)
    data = (await ai.call("get_status")).data
    assert data["temperature_unit"] == "°F" and data["gateway_reporting"] is True
    assert data["cook"]["active"] and data["cook"]["minutes_so_far"] == 12
    red = await ai.probe("Red")
    assert red["temperature"] == 83 and red["reporting"] and red["change_per_hour"] == 120
    assert red["high_alarm"] == {"temperature": 150, "armed": True, "triggered": False}
    assert "low_alarm" not in red and "warnings" not in red
    assert "low_alarm" in await ai.probe("Pit")
    await k.run(10, pit=250)
    red = await ai.probe("Red")
    assert "temperature" not in red and red["last_known_temperature"] == 83
    assert not red["reporting"] and "isn't reporting" in red["warnings"][0]


async def test_set_and_disarm_alarms(ai):
    k = ai.k
    ai.expose(*ALL)
    await k.run(1, red=90, pit=250)
    result = await ai.call("set_alarm", probes=["Red"], temperature=150)
    assert not result.error and result.data["cook"]["active"]
    assert k.state("number.red_high_alarm_temperature") == "150.0"
    assert k.state("switch.red_high_alarm") == "on" and k.state(ACTIVE) == "on"
    await ai.call("set_alarm", probes=["Pit"], alarm="low", temperature=225)
    assert k.state("switch.pit_low_alarm") == "on" and k.state("switch.pit_high_alarm") == "off"
    await k.run(1, red=151, pit=250)
    assert k.titles == ["Red is at 151°F"]
    assert (await ai.probe("Red"))["high_alarm"]["triggered"]
    await ai.call("set_alarm", probes=["Red"], armed=False)
    assert k.state("switch.red_high_alarm") == "off"
    assert k.state("number.red_high_alarm_temperature") == "150.0"
    await ai.call("set_alarm", probes=["Red", "Pit"], temperature=280, armed=False)
    assert k.state("number.pit_high_alarm_temperature") == "280.0"
    assert k.state("switch.pit_high_alarm") == "off"
    for bad in (9000, float("nan"), "hot"):
        with pytest.raises(vol.Invalid):
            await ai.call("set_alarm", probes=["Red"], temperature=bad)


async def test_an_alarm_that_cannot_work_is_not_promised(ai, kitchen):
    k = ai.k
    ai.expose(*ALL)
    await k.run(1, red=100, pit=250)
    await k.do("turn_off", "switch.red_in_use")
    with pytest.raises(HomeAssistantError, match="Nothing was changed"):
        await ai.call("set_alarm", probes=["Pit", "Red"], temperature=150)
    assert k.state("switch.pit_high_alarm") == "off"
    await k.do("turn_on", "switch.red_in_use")
    await k.do("turn_off", "switch.cook_manager_alerts_to_test")
    await ai.call("set_alarm", probes=["Red"], temperature=150)
    assert "No phone will be notified" in (await ai.probe("Red"))["warnings"][0]


async def test_start_end_and_undo(ai):
    k = ai.k
    ai.expose(*ALL)
    assert (await ai.call("end_cook")).error and (await ai.call("undo_end_cook")).error
    assert not (await ai.call("start_cook")).error
    assert k.state(ACTIVE) == "on" and (await ai.call("start_cook")).error
    await ai.call("set_alarm", probes=["Red"], temperature=150)
    ended = await ai.call("end_cook")
    assert k.state(ACTIVE) == "off" and k.state("switch.red_high_alarm") == "off"
    assert ended.data["cook"]["end_can_be_undone"] and "ended" in ended.data["cook"]
    await ai.call("undo_end_cook")
    assert k.state(ACTIVE) == "on" and k.state("switch.red_high_alarm") == "on"


async def test_celsius(ai):
    k = ai.k
    k.hass.config.units = k.hass.config.units.__class__(
        "test", accumulated_precipitation="mm", area="m²", conversions={}, length="km",
        mass="g", pressure="Pa", temperature=UnitOfTemperature.CELSIUS, volume="L",
        wind_speed="m/s")
    ai.expose(*ALL)
    k.temp("sensor.red_temp", 212)
    await k.run(1, red=212)
    await ai.call("set_alarm", probes=["Red"], temperature=110)
    red = await ai.probe("Red")
    assert red["temperature"] == 100 and red["high_alarm"]["temperature"] == 110
    assert k.entry.runtime_data.engine.probes[
        next(iter(k.entry.runtime_data.subentries))].high.target == pytest.approx(230)


async def test_people_without_control_cannot_change_anything(ai, hass_admin_user):
    ai.expose(*ALL)
    ai.user_id = hass_admin_user.id
    await ai.call("start_cook")
    hass_admin_user.groups = []
    for tool, args in (("set_alarm", {"probes": ["Red"]}), ("end_cook", {})):
        with pytest.raises(Unauthorized):
            await ai.call(tool, **args)
    assert ai.k.state(ACTIVE) == "on" and ai.k.state("switch.red_high_alarm") == "off"


async def test_names_are_the_users_and_never_ambiguous(ai):
    ai.expose(*ALL)
    registry = dr.async_get(ai.hass)
    for entity_id in ("switch.red_high_alarm", "number.pit_high_alarm_temperature"):
        registry.async_update_device(
            er.async_get(ai.hass).async_get(entity_id).device_id, name_by_user="Brisket")
    await ai.call("set_alarm", probes=["Brisket 2"], temperature=300)
    assert ai.k.state("number.pit_high_alarm_temperature") == "300.0"
    assert ai.k.state("switch.red_high_alarm") == "off"

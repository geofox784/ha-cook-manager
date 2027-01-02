"""Cook Manager inside Home Assistant."""

import json
import re
from datetime import timedelta
from pathlib import Path

import pytest
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_system import METRIC_SYSTEM, US_CUSTOMARY_SYSTEM
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.cook_manager import demo_probes, texts
from custom_components.cook_manager.const import DOMAIN
from custom_components.cook_manager.diagnostics import async_get_config_entry_diagnostics
from custom_components.cook_manager.settings import RULES

RED, PIT = "sensor.red_temp", "sensor.pit_temp"
GATEWAY, POLL = "sensor.gw_seen", "input_number.poll"
ROOT = Path("custom_components/cook_manager")
CARD = (ROOT / "www/cook-manager-card.js").read_text()
MANIFEST = json.loads((ROOT / "manifest.json").read_text())


class Kitchen:
    """A running integration with fake sources and a controllable clock."""

    def __init__(self, hass, freezer):
        self.hass, self.freezer = hass, freezer
        self.phone = async_mock_service(hass, "notify", "mobile_app_test")
        self.gateway_up = True
        self.entry = MockConfigEntry(
            domain=DOMAIN, title="Cook Manager",
            options={"notify": ["mobile_app_test"],
                     "gateway_last_seen": GATEWAY, "polling_interval_entity": POLL},
            subentries_data=[
                ConfigSubentryData(data={"temperature_entity": e, "role": r, "color": c},
                                   subentry_type="probe", title=t, unique_id=e)
                for e, r, c, t in ((RED, "meat", "red", "Red"), (PIT, "ambient", "yellow", "Pit"))
            ],
        )

    async def start(self):
        self.hass.config.units = US_CUSTOMARY_SYSTEM
        assert await async_setup_component(
            self.hass, "input_number",
            {"input_number": {"poll": {"min": 15, "max": 86400, "initial": 300}}})
        self.temp(RED, 40)
        self.entry.add_to_hass(self.hass)
        assert await self.hass.config_entries.async_setup(self.entry.entry_id)
        await self.hass.async_block_till_done()
        return self

    def temp(self, entity_id, value, unit="°F", **attrs):
        now = dt_util.utcnow().isoformat()
        self.hass.states.async_set(entity_id, str(value), {
            "unit_of_measurement": unit, "device_class": "temperature",
            "last_telemetry_saved": now, **attrs})

    async def run(self, minutes, **temps):
        for _ in range(int(minutes * 2)):
            self.freezer.tick(timedelta(seconds=30))
            if self.gateway_up:
                self.hass.states.async_set(GATEWAY, dt_util.utcnow().isoformat())
            for name, value in temps.items():
                self.temp({"red": RED, "pit": PIT}[name], value)
            async_fire_time_changed(self.hass)
            await self.hass.async_block_till_done()

    async def do(self, service, entity_id, **data):
        domain = entity_id.split(".")[0]
        await self.hass.services.async_call(
            domain, service, {"entity_id": entity_id, **data}, blocking=True)
        await self.hass.async_block_till_done()

    async def tap(self, title, **typed):
        action = next(a["action"] for c in reversed(self.phone)
                      for a in c.data["data"].get("actions", []) if a["title"] == title)
        self.hass.bus.async_fire("mobile_app_notification_action", {"action": action, **typed})
        await self.hass.async_block_till_done()

    def state(self, entity_id):
        return self.hass.states.get(entity_id).state

    @property
    def titles(self):
        return [c.data["title"] for c in self.phone if "title" in c.data]


@pytest.fixture
async def kitchen(hass: HomeAssistant, freezer):
    return await Kitchen(hass, freezer).start()


ACTIVE = "binary_sensor.cook_manager_cook_active"


async def test_alarm_starts_cook_and_notifies(kitchen):
    k = kitchen
    assert k.state(ACTIVE) == "off"
    await k.do("set_value", "number.red_high_alarm_temperature", value=150)
    assert k.state(ACTIVE) == "on" and k.state("switch.red_high_alarm") == "on"
    await k.run(5, red=135)
    await k.run(4, red=151)
    assert k.titles == ["Red is at 151°F"]
    assert k.state("binary_sensor.red_high_alarm_triggered") == "on"
    data = k.phone[0].data["data"]
    assert data["notification_icon"] == "mdi:thermometer-alert"
    assert data["push"] == {"interruption-level": "time-sensitive"}
    await k.tap("End cook")
    assert k.state(ACTIVE) == "off"
    assert k.state("switch.red_high_alarm") == "off"
    assert k.state("number.red_high_alarm_temperature") == "150.0"
    assert k.state("binary_sensor.red_high_alarm_triggered") == "off"
    assert len(k.phone) == 2  # the other phones' copies are cleared
    assert k.phone[1].data == {
        "message": "clear_notification", "data": {"tag": data["tag"]}}


async def test_alert_buttons(kitchen):
    k = kitchen
    await k.do("set_value", "number.red_high_alarm_temperature", value=150)
    await k.run(1, red=135)
    await k.run(1, red=157)
    assert [a["title"] for a in k.phone[0].data["data"]["actions"]] == [
        "End cook", "+5 °F", "Disarm this alarm"]
    old = k.phone[0].data["data"]["actions"][1]["action"]
    await k.tap("+5 °F")
    assert k.state("number.red_high_alarm_temperature") == "155.0"
    assert k.titles == ["Red is at 157°F"] * 2
    k.hass.bus.async_fire("mobile_app_notification_action", {"action": old})  # another phone
    await k.hass.async_block_till_done()
    assert k.state("number.red_high_alarm_temperature") == "155.0"
    await k.run(5, red=157)
    assert k.phone[-1].data["message"] == "Reminder: it reached its 155°F target."
    await k.tap("Disarm this alarm")
    assert k.state("switch.red_high_alarm") == "off"
    assert k.phone[-1].data["message"] == "clear_notification"


async def test_pit_alert(kitchen):
    k = kitchen
    await k.do("set_value", "number.pit_high_alarm_temperature", value=300)
    await k.do("set_value", "number.pit_high_alarm_warning_zone_time", value=2)
    await k.run(1, pit=250)
    await k.run(3, pit=290)
    assert k.phone[0].data["message"] == (
        "It's been in the warning zone for 2 min, close to its high limit of 300°F.")
    assert [a["title"] for a in k.phone[0].data["data"]["actions"]] == [
        "End cook", "Disarm this alarm"]
    assert k.state("binary_sensor.pit_high_alarm_triggered") == "on"
    await k.run(1, pit=301)
    assert k.phone[-1].data["message"] == (
        "It reached its high limit of 300°F, and has been too hot for 3 min.")
    await k.run(1, pit=260)
    assert k.state("binary_sensor.pit_high_alarm_triggered") == "off"
    await k.do("set_value", "number.pit_low_alarm_temperature", value=200)
    await k.run(1, pit=190)
    assert k.phone[-1].data["message"] == "It dropped to its low limit of 200°F."
    await k.tap("Disarm this alarm")
    assert k.state("switch.pit_low_alarm") == "off" and k.state("switch.pit_high_alarm") == "on"


async def test_one_failing_phone_does_not_stop_the_others(kitchen):
    k = kitchen

    async def fail(_call):
        raise RuntimeError

    k.hass.services.async_register("notify", "mobile_app_broken", fail)
    k.hass.config_entries.async_update_entry(k.entry, options={
        **k.entry.options, "notify": ["mobile_app_gone", "mobile_app_broken", "mobile_app_test"]})
    await k.hass.async_block_till_done()
    await k.do("set_value", "number.red_high_alarm_temperature", value=150)
    await k.run(1, red=151)
    assert k.titles == ["Red is at 151°F"]


async def test_real_docked_probe_is_not_current(kitchen):
    """From real RFX diagnostics: a docked probe still says NORMAL with a day-old reading."""
    k = kitchen
    k.temp(RED, 150, last_telemetry_saved=(dt_util.utcnow() - timedelta(hours=36)).isoformat(),
           last_seen=dt_util.utcnow().isoformat())
    await k.hass.async_block_till_done()
    await k.run(10)
    assert k.entry.runtime_data.engine.probes[k.entry.runtime_data._by_entity[RED]].value == 40
    assert k.state("binary_sensor.red_connected") == "off" and k.titles == []


async def test_critical_alerts_are_optional(kitchen):
    k = kitchen
    await k.do("turn_on", "switch.cook_manager_critical_food_and_ambient_alarms")
    await k.do("set_value", "number.red_high_alarm_temperature", value=150)
    await k.run(2, red=135)
    await k.run(2, red=151)
    assert k.phone[0].data["data"]["push"]["sound"]["critical"] == 1


async def test_no_alarm_prompt_and_its_buttons(kitchen):
    k = kitchen
    await k.run(2, red=95)
    await k.run(5, red=101)
    assert k.titles == ["Red is heating up"] and k.state(ACTIVE) == "off"
    await k.tap("Start cook")
    assert k.state(ACTIVE) == "on" and k.state("switch.red_high_alarm") == "off"
    await k.do("press", "button.cook_manager_cook_end")
    await k.run(2, red=80)
    await k.tap("Set high alarm", reply_text="150")  # old notification
    assert k.state(ACTIVE) == "off"
    await k.run(2, red=102)
    button = k.phone[-1].data["data"]["actions"][0]
    assert button["behavior"] == "textInput" and "°F" in button["textInputPlaceholder"]
    for wrong in ({}, {"reply_text": "hot"}, {"reply_text": "900"}, {"reply_text": "-5"}):
        await k.tap("Set high alarm", **wrong)
        assert k.phone[-1].data["message"].startswith("Enter a temperature from 32°F to 600°F. ")
        assert k.state("switch.red_high_alarm") == "off"
    await k.tap("Set high alarm", reply_text=" 195.5 °F")
    assert k.state(ACTIVE) == "on" and k.state("switch.red_high_alarm") == "on"
    assert k.state("number.red_high_alarm_temperature") == "195.5"


async def test_unavailable_blip_is_harmless(kitchen):
    k = kitchen
    await k.do("turn_on", "switch.red_high_alarm")
    await k.run(12, red=150)
    rate = k.state("sensor.red_rate_of_rise_per_hour")
    k.hass.states.async_set(RED, "unavailable")
    await k.hass.async_block_till_done()
    assert k.state("binary_sensor.red_connected") == "on"
    await k.run(1, red=150)
    assert k.state("sensor.red_rate_of_rise_per_hour") == rate != "unknown"
    assert k.titles == []


async def test_put_away_ends_and_resume(kitchen):
    k = kitchen
    await k.do("turn_on", "switch.red_high_alarm")
    await k.run(5, red=150)
    k.hass.states.async_set(RED, "unavailable")
    await k.run(35)
    assert k.titles == ["Red stopped reporting", "Cook ended"]
    assert k.state(ACTIVE) == "off" and k.state("switch.red_high_alarm") == "off"
    undo = "button.cook_manager_cook_undo_end"
    assert k.state(undo) != "unavailable"
    started = k.state("datetime.cook_manager_cook_started_time")
    await k.tap("Undo")
    assert k.state(ACTIVE) == "on" and k.state("switch.red_high_alarm") == "on"
    assert k.state(undo) == "unavailable"
    assert k.state("datetime.cook_manager_cook_started_time") == started
    assert k.phone[-1].data["message"] == "clear_notification"


async def test_cook_comes_back_after_a_reload(kitchen):
    k = kitchen
    await k.do("turn_on", "switch.red_high_alarm")
    await k.run(5, red=150)
    await k.run(40)
    assert k.state(ACTIVE) == "off"
    assert await k.hass.config_entries.async_reload(k.entry.entry_id)
    await k.run(1, red=160)
    assert k.state(ACTIVE) == "on" and k.state("switch.red_high_alarm") == "on"
    assert k.titles[-1] == "Cook resumed"


async def test_ending_from_one_alert_offers_undo(kitchen):
    k = kitchen
    await k.do("set_value", "number.red_high_alarm_temperature", value=150)
    await k.do("set_value", "number.pit_high_alarm_temperature", value=275)
    await k.run(1, red=151, pit=250)
    await k.tap("End cook")
    assert k.titles == ["Red is at 151°F", "Cook ended"]
    await k.tap("Undo")
    assert k.state(ACTIVE) == "on" and k.state("switch.pit_high_alarm") == "on"


async def test_start_time_can_be_changed(kitchen):
    k = kitchen
    start = "datetime.cook_manager_cook_started_time"
    with pytest.raises(ServiceValidationError):
        await k.do("set_value", start, datetime=dt_util.utcnow().isoformat())
    await k.do("press", "button.cook_manager_cook_start")
    early = dt_util.utcnow().replace(microsecond=0) - timedelta(hours=2)
    await k.do("set_value", start, datetime=early.isoformat())
    assert dt_util.parse_datetime(k.state(start)) == early
    assert dt_util.parse_datetime(k.state("sensor.cook_manager_cook_started")) == early
    with pytest.raises(ServiceValidationError):
        await k.do("set_value", start, datetime=(dt_util.utcnow() + timedelta(hours=1)).isoformat())


async def test_dropout_settings(kitchen):
    k = kitchen
    select, custom = "select.red_dropout_alert", "number.red_dropout_time"
    k.hass.states.async_set(POLL, "30")
    assert k.state(select) == "custom" and float(k.state(custom)) == 4  # not an RFX MEAT
    await k.do("select_option", select, option="rfx_1")
    await k.do("turn_on", "switch.red_high_alarm")
    await k.run(2, red=150)
    await k.run(1)
    assert k.titles == [] and k.state("binary_sensor.red_connected") == "on"
    await k.run(0.5)
    assert k.titles == ["Red stopped reporting"]
    assert k.state("binary_sensor.red_connected") == "off"
    assert k.phone[-1].data["data"]["priority"] == "high"
    await k.do("set_value", custom, value=2.5)
    assert k.state(select) == "custom"
    assert await k.hass.config_entries.async_reload(k.entry.entry_id)
    await k.hass.async_block_till_done()
    assert k.state(select) == "custom" and float(k.state(custom)) == 2.5


async def test_mode_suggestion_and_its_button(kitchen):
    k = kitchen
    select = "select.red_dropout_alert"
    k.hass.states.async_set(POLL, "30")
    await k.do("select_option", select, option="rfx_3")
    await k.run(4, red=70)
    assert k.titles == ["Red looks like it's in 1° mode"]
    assert k.phone[0].data["message"] == (
        "It reports about every 30 seconds, but its dropout alert is set for 3° mode. "
        "Switching makes that alert come sooner.")
    assert k.hass.states.get(select).attributes["suggested"] == "rfx_1"
    await k.tap("Switch to 1° mode")
    assert k.state(select) == "rfx_1"
    assert k.hass.states.get(select).attributes["suggested"] is None


async def test_unplugged_wired_probe_is_a_dropout(kitchen):
    """The gateway's own Last Seen carries on, but there is no temperature."""
    k = kitchen
    k.hass.states.async_set(POLL, "30")
    await k.do("turn_on", "switch.pit_high_alarm")
    await k.run(2, pit=225)
    k.hass.states.async_set(PIT, "unavailable", {"last_seen": dt_util.utcnow().isoformat()})
    await k.run(5)
    assert k.titles == ["Pit stopped reporting"]


async def test_gateway_outage(kitchen):
    k = kitchen
    await k.do("turn_on", "switch.red_high_alarm")
    await k.run(5, red=150, pit=225)
    k.gateway_up = False
    await k.run(60)
    assert k.titles == ["Lost contact with the gateway"] and k.state(ACTIVE) == "on"
    assert k.state("binary_sensor.cook_manager_gateway") == "off"


async def test_reload_keeps_cook(kitchen):
    k = kitchen
    await k.do("turn_on", "switch.red_high_alarm")
    started = k.state("sensor.cook_manager_cook_started")
    assert await k.hass.config_entries.async_reload(k.entry.entry_id)
    await k.hass.async_block_till_done()
    assert k.state(ACTIVE) == "on" and k.state("sensor.cook_manager_cook_started") == started


def polling_issue(k):
    return ir.async_get(k.hass).async_get_issue(DOMAIN, "polling_interval")


async def test_wrong_interval_warns_and_can_be_fixed(kitchen, hass_client):
    k = kitchen
    await async_setup_component(k.hass, "repairs", {})
    issue = polling_issue(k)
    assert issue.is_fixable and issue.translation_placeholders["current"] == "300"
    await k.do("press", "button.cook_manager_cook_start")
    assert k.state(POLL) == "300.0"  # never changed without asking
    client = await hass_client()
    r = await client.post("/api/repairs/issues/fix",
                          json={"handler": DOMAIN, "issue_id": "polling_interval"})
    flow = await r.json()
    assert flow["step_id"] == "confirm"
    assert flow["description_placeholders"] == {
        "entity_id": POLL, "current": "300", "expected": "30"}
    r = await client.post(f"/api/repairs/issues/fix/{flow['flow_id']}", json={})
    assert (await r.json())["type"] == "create_entry"
    await k.run(1)
    assert k.state(POLL) == "30.0" and polling_issue(k) is None
    k.hass.states.async_set(POLL, "unavailable")  # ThermoWorks Cloud reloading
    await k.run(1)
    assert polling_issue(k) is None
    k.hass.states.async_set(POLL, "15")
    await k.run(1)
    assert polling_issue(k).translation_placeholders["current"] == "15"


async def test_old_polling_entity_is_removed(kitchen):
    k = kitchen
    registry = er.async_get(k.hass)
    old = registry.async_get_or_create(
        "select", DOMAIN, f"{k.entry.entry_id}_polling_mode", config_entry=k.entry)
    assert await k.hass.config_entries.async_reload(k.entry.entry_id)
    assert registry.async_get(old.entity_id) is None


async def test_slow_polling_is_not_called_silence(kitchen):
    k = kitchen
    await k.do("turn_on", "switch.red_high_alarm")
    for _ in range(6):
        k.temp(RED, 150)
        await k.run(5)
    assert k.titles == []


async def test_celsius_source(kitchen):
    k = kitchen
    await k.do("set_value", "number.red_high_alarm_temperature", value=150)
    k.temp(RED, 55, unit="°C")
    await k.run(1)
    k.temp(RED, 55, unit="°C")
    await k.run(1)
    assert k.titles == []
    k.temp(RED, 66, unit="°C")
    await k.run(1)
    assert k.titles == ["Red is at 151°F"]


async def test_set_target_on_chosen_probes(kitchen):
    k = kitchen
    devices = dr.async_entries_for_config_entry(dr.async_get(k.hass), k.entry.entry_id)
    red = next(d for d in devices if d.name == "Red")
    await k.hass.services.async_call(
        DOMAIN, "set_target", {"device_id": [red.id], "temperature": 165}, blocking=True)
    assert k.state("number.red_high_alarm_temperature") == "165.0"
    assert k.state("switch.red_high_alarm") == "on"
    assert k.state("number.pit_high_alarm_temperature") == "300.0"


async def test_missing_source_is_reported(kitchen):
    k = kitchen
    issues = {i[1] for i in ir.async_get(k.hass).issues
              if i[0] == DOMAIN and i[1].startswith("missing_")}
    pit = next(s.subentry_id for s in k.entry.subentries.values() if s.title == "Pit")
    assert f"missing_{pit}" in issues and len(issues) == 2  # and the gateway, not yet seen


async def test_meat_probe_has_no_low_alarm(kitchen):
    assert kitchen.hass.states.get("switch.red_low_alarm") is None
    assert kitchen.hass.states.get("switch.pit_low_alarm")


async def test_add_change_and_configure(kitchen):
    k, flows = kitchen, kitchen.hass.config_entries
    r = await flows.subentries.async_init((k.entry.entry_id, "probe"), context={"source": "user"})
    bad = {"name": "Blue", "temperature_entity": RED, "role": "meat", "color": "blue",
           "limit_alert": "regular"}
    r = await flows.subentries.async_configure(r["flow_id"], bad)
    assert r["errors"] == {"temperature_entity": "already_used"}
    r = await flows.subentries.async_configure(
        r["flow_id"], bad | {"temperature_entity": "sensor.blue"})
    assert r["type"] == "create_entry"
    await k.hass.async_block_till_done()
    assert k.hass.states.get("switch.blue_in_use")
    r = await flows.options.async_init(k.entry.entry_id)
    r = await flows.options.async_configure(
        r["flow_id"], {"notify": []})
    assert r["type"] == "create_entry"
    await k.hass.async_block_till_done()
    assert polling_issue(k) is None  # there is no interval to check any more


async def test_reading_log(hass, freezer):
    """Every update is logged once, with the probe's own last seen time from the same update."""
    source = MockConfigEntry(domain="thermoworks_cloud")
    source.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id, identifiers={("thermoworks_cloud", "red")})
    seen = "sensor.red_seen"
    for entity_id, unique_id in ((RED, "tw-red-0"), (seen, "tw-red-last-seen")):
        er.async_get(hass).async_get_or_create(
            "sensor", "thermoworks_cloud", unique_id, config_entry=source, device_id=device.id,
            suggested_object_id=entity_id.split(".")[1])
    k = await Kitchen(hass, freezer).start()

    async def rows():
        diagnostics = await async_get_config_entry_diagnostics(hass, k.entry)
        log = next(p for p in diagnostics["probes"].values()
                   if p["temperature_entity"] == RED)["reading_log"]
        return [dict(zip(log["columns"].split(","), r.split(","), strict=True))
                for r in log["rows"]]

    before = len(await rows())
    saved = dt_util.utcnow().isoformat()
    for second in (30, 60):  # the reading doesn't change, but the probe is still heard from
        freezer.tick(timedelta(seconds=30))
        k.temp(RED, 150, last_telemetry_saved=saved, last_seen=f"channel {second}")
        hass.states.async_set(seen, f"device {second}")
        await hass.async_block_till_done()
    freezer.tick(timedelta(seconds=30))
    k.temp(RED, 150, last_telemetry_saved=saved, last_seen="channel 60")  # nothing new at all
    await hass.async_block_till_done()
    hass.states.async_set(RED, "unavailable")
    await hass.async_block_till_done()

    new = (await rows())[before:]
    assert [r["temperature"] for r in new] == ["150", "150", "150", "unavailable"]
    assert [r["reading_saved"] for r in new] == [saved, saved, saved, ""]
    assert [r["channel_last_seen"] for r in new[:3]] == ["channel 30", "channel 60", "channel 60"]
    assert [r["probe_last_seen"] for r in new[:3]] == ["device 30", "device 60", "device 60"]
    assert {r["scan_interval"] for r in new} == {"300.0"}
    arrived = [dt_util.parse_datetime(r["arrived"]) for r in new]
    assert arrived[1] - arrived[0] == arrived[2] - arrived[1] == timedelta(seconds=30)


def add_rfx_meat(hass):
    """Register an RFX MEAT: channel 0, a second sensor, and an alarm threshold."""
    source = MockConfigEntry(domain="thermoworks_cloud")
    source.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id, identifiers={("thermoworks_cloud", "red")},
        model="rfx meat", name="Red")
    for entity_id, unique_id in ((RED, "tw-red-0"), ("sensor.red_tip", "tw-red-3"),
                                 ("sensor.red_alarm", "tw-red-3-high-alarm")):
        er.async_get(hass).async_get_or_create(
            "sensor", "thermoworks_cloud", unique_id, config_entry=source, device_id=device.id,
            suggested_object_id=entity_id.split(".")[1], original_device_class="temperature")


async def test_probe_limit_checks_the_hottest_sensor(hass, freezer):
    add_rfx_meat(hass)
    k = await Kitchen(hass, freezer).start()  # set up before limits existed
    k.temp("sensor.red_alarm", 500)
    k.temp("sensor.red_tip", 211)
    await k.run(1, red=90)
    assert k.titles == [] and k.state("binary_sensor.red_max_temperature_exceeded") == "off"
    k.temp("sensor.red_tip", 214)
    await hass.async_block_till_done()
    assert k.titles == ["Red: max temperature exceeded"] and k.state(ACTIVE) == "off"
    assert k.phone[0].data["data"]["push"]["interruption-level"] == "critical"
    assert k.state("binary_sensor.red_max_temperature_exceeded") == "on"
    assert k.state("binary_sensor.pit_max_temperature_exceeded") == "unknown"

    red = next(s for s in k.entry.subentries.values() if s.title == "Red")
    flows = hass.config_entries.subentries
    r = await flows.async_init((k.entry.entry_id, "probe"), context={
        "source": "reconfigure", "subentry_id": red.subentry_id})
    suggested = {str(f): f.description["suggested_value"] for f in r["data_schema"].schema
                 if f.description and "suggested_value" in f.description}
    assert suggested["max_temperature"] == 212
    r = await flows.async_configure(r["flow_id"], {
        "name": "Red", "temperature_entity": RED, "role": "meat", "color": "red",
        "limit_alert": "regular"})  # emptied
    await hass.async_block_till_done()
    red = k.entry.subentries[red.subentry_id]
    assert red.data["max_temperature"] is None and red.data["limit_alert"] == "regular"
    assert k.state("binary_sensor.red_max_temperature_exceeded") == "unknown"


async def test_rfx_meat_starts_in_3_degree_mode(hass, freezer):
    add_rfx_meat(hass)
    await Kitchen(hass, freezer).start()
    assert hass.states.get("select.red_dropout_alert").state == "rfx_3"


async def test_setup_asks_for_each_probes_limit(hass, freezer):
    add_rfx_meat(hass)
    async_mock_service(hass, "notify", "mobile_app_test")
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    r = await hass.config_entries.flow.async_configure(
        r["flow_id"], {"probes": [RED, PIT], "notify": ["mobile_app_test"]})
    assert r["step_id"] == "limit" and r["description_placeholders"] == {"name": "Red"}
    r = await hass.config_entries.flow.async_configure(
        r["flow_id"], {"max_temperature": 100, "limit_alert": "critical"})  # °C in this one
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"limit_alert": "off"})
    assert r["type"] == "create_entry"
    await hass.async_block_till_done()
    red, pit = r["result"].subentries.values()
    assert (red.data["max_temperature"], red.data["limit_alert"]) == (212, "critical")
    assert pit.data["max_temperature"] is None
    hass.states.async_set("sensor.red_tip", "101", {"unit_of_measurement": "°C"})
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.red_max_temperature_exceeded").state == "on"


async def test_settings_are_kept(kitchen):
    k = kitchen
    await k.do("turn_off", "switch.cook_manager_reminders")
    await k.do("set_value", "number.cook_manager_reminders_food_every", value=3)
    await k.do("set_value", "number.cook_manager_alert_almost_done_by", value=7)
    await k.do("set_value", "number.pit_low_alarm_warning_zone", value=40)
    assert await k.hass.config_entries.async_reload(k.entry.entry_id)
    await k.hass.async_block_till_done()
    assert k.state("switch.cook_manager_reminders") == "off"
    assert float(k.state("number.cook_manager_reminders_food_every")) == 3
    assert float(k.state("number.cook_manager_alert_almost_done_by")) == 7
    assert float(k.state("number.pit_low_alarm_warning_zone")) == 40


class Card:
    """The dashboard card's side of the settings."""

    def __init__(self, client):
        self.client, self.settings, self.last = client, [], None

    async def ask(self, kind, **data):
        await self.client.send_json_auto_id({"type": f"cook_manager/{kind}", **data})
        while True:  # changes are sent to us before the answer
            msg = await self.client.receive_json()
            if msg["type"] == "result":
                return msg
            self.settings.append(msg["event"])

    def value(self, key):
        return self.settings[-1]["settings"][key]["value"]


@pytest.fixture
async def card(kitchen, hass_ws_client):
    card = Card(await hass_ws_client(kitchen.hass))
    assert (await card.ask("settings/subscribe"))["success"]
    card.settings.append((await card.client.receive_json())["event"])
    return card


async def test_card_reads_and_changes_settings(kitchen, card):
    k = kitchen
    assert card.value("alert_meat") == "regular" and card.value("gateway_after") is None
    assert (await card.ask("settings/change", changes={
        "alert_meat": "critical", "critical_volume": 50, "raise_by": 2, "max_target": 900,
        "reminder_every": 7}))["success"]
    assert card.value("alert_meat") == "critical"
    assert k.state("switch.cook_manager_critical_food_and_ambient_alarms") == "off"  # ambient
    assert float(k.state("number.cook_manager_reminders_food_every")) == 7
    assert k.hass.states.get("number.red_high_alarm_temperature").attributes["max"] == 900
    await k.do("set_value", "number.red_high_alarm_temperature", value=150)
    await k.run(1, red=151)
    data = k.phone[0].data["data"]
    assert data["push"]["sound"]["volume"] == 0.5 and data["actions"][1]["title"] == "+2 °F"
    refused = await card.ask("settings/change", changes={"alert_meat": "off", "cold": 300})
    assert refused["error"]["code"] == "invalid" and card.value("alert_meat") == "critical"
    assert await k.hass.config_entries.async_reload(k.entry.entry_id)
    await k.hass.async_block_till_done()
    assert (await card.ask("settings/change", changes={"reminder_every": 8}))["success"]
    assert card.value("alert_meat") == "critical" and card.value("reminder_every") == 8


async def test_settings_entities_and_the_gear_agree(kitchen, card):
    k = kitchen
    await k.do("turn_on", "switch.cook_manager_critical_food_and_ambient_alarms")
    await k.do("select_option", "select.cook_manager_alert_almost_done", option="off")
    await k.do("set_value", "number.cook_manager_alert_almost_done_by", value=6)
    assert (await card.ask("settings/change", changes={}))["success"]
    assert [card.value(f"alert_{a}") for a in ("meat", "ambient", "almost_done")] == [
        "critical", "critical", "off"]
    assert card.value("almost_degrees") == 6
    await card.ask("settings/change", changes={"alert_ambient": "off"})
    await k.do("turn_off", "switch.cook_manager_critical_food_and_ambient_alarms")
    await card.ask("settings/change", changes={})
    assert (card.value("alert_meat"), card.value("alert_ambient")) == ("regular", "off")


async def test_alerts_that_are_off_are_not_sent(kitchen, card):
    k = kitchen
    await card.ask("settings/change", changes={
        "alert_almost_done": "off", "alert_cook_ended": "off", "alert_hot_no_alarm": "off"})
    await k.run(1, red=120)
    assert k.titles == []
    await k.do("set_value", "number.red_high_alarm_temperature", value=150)
    await k.run(1, red=145)
    await k.do("turn_off", "switch.red_high_alarm")
    await k.run(3, red=145)
    assert k.titles == [] and k.state(ACTIVE) == "off"  # it still ends
    assert k.state("button.cook_manager_cook_undo_end") != "unavailable"


async def test_phone_switches(kitchen):
    k = kitchen
    phone = "switch.cook_manager_alerts_to_test"
    assert k.state(phone) == "on"
    await k.do("set_value", "number.red_high_alarm_temperature", value=150)
    await k.run(1, red=151)
    assert len(k.titles) == 1
    await k.do("turn_off", phone)
    await k.run(6, red=151)
    assert len(k.titles) == 1  # no reminder
    await k.do("turn_off", "switch.red_high_alarm")
    assert k.phone[-1].data["message"] == "clear_notification"
    assert await k.hass.config_entries.async_reload(k.entry.entry_id)
    await k.hass.async_block_till_done()
    assert k.state(phone) == "off"
    k.hass.config_entries.async_update_entry(k.entry, options={**k.entry.options, "notify": []})
    await k.hass.async_block_till_done()
    assert er.async_get(k.hass).async_get(phone) is None


async def test_max_temperature_alert_can_be_changed_without_a_reload(
    hass, freezer, hass_ws_client
):
    add_rfx_meat(hass)
    k = await Kitchen(hass, freezer).start()
    card = Card(await hass_ws_client(hass))
    await card.ask("settings/subscribe")
    card.settings.append((await card.client.receive_json())["event"])
    manager = k.entry.runtime_data
    limits = {i: p["limit"] for i, p in card.settings[-1]["probes"].items()}
    [red] = [i for i, limit in limits.items() if limit]
    [pit] = [i for i, limit in limits.items() if not limit]  # not an RFX MEAT
    assert (await card.ask("probe/change", device_id=red, limit_alert="regular"))["success"]
    await hass.async_block_till_done()
    assert k.entry.runtime_data is manager
    k.temp("sensor.red_tip", 214)
    await hass.async_block_till_done()
    assert k.phone[0].data["data"]["push"] == {"interruption-level": "time-sensitive"}
    other = er.async_get(hass).async_get(RED).device_id
    refused = await card.ask("probe/change", device_id=other, limit_alert="off")
    assert refused["error"]["code"] == "invalid"
    assert (await card.ask("probe/change", device_id=pit, max_temperature=500))["success"]
    await hass.async_block_till_done()
    k.temp(PIT, 501)
    await hass.async_block_till_done()
    assert k.titles[-1] == "Pit: max temperature exceeded"
    assert (await card.ask("probe/change", device_id=pit, max_temperature=None))["success"]
    await hass.async_block_till_done()
    assert k.state("binary_sensor.pit_max_temperature_exceeded") == "unknown"


async def test_a_probe_can_be_hidden_in_the_chart(kitchen, card):
    k = kitchen
    red = er.async_get(k.hass).async_get("switch.red_in_use").device_id
    assert card.settings[-1]["probes"][red]["charted"]
    assert (await card.ask("probe/change", device_id=red, charted=False))["success"]
    assert not card.settings[-1]["probes"][red]["charted"]
    for service in ("turn_off", "turn_on"):
        await k.hass.services.async_call(
            "switch", service, {"entity_id": "switch.red_in_use"}, blocking=True
        )
    assert (await card.client.receive_json())["event"]["probes"][red]["charted"]


async def test_many_probes_share_the_colors_evenly(hass):
    sensors = [f"sensor.probe_{n}" for n in range(11)]
    for s in sensors:
        hass.states.async_set(s, "70", {"device_class": "temperature", "unit_of_measurement": "°F"})
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    r = await hass.config_entries.flow.async_configure(
        r["flow_id"], {"probes": sensors, "notify": []})
    while r["type"] == "form":  # each probe's limit
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {"limit_alert": "off"})
    await hass.async_block_till_done()
    colors = [s.data["color"] for s in r["result"].subentries.values()]
    assert len(set(colors[:8])) == 8 and colors[8:] == colors[:3]


async def test_only_people_with_control_can_change_settings(kitchen, card, hass_admin_user):
    hass_admin_user.groups = []
    refused = await card.ask("settings/change", changes={"reminders": False})
    assert refused["error"]["code"] == "unauthorized"


async def test_card_can_tell_that_it_is_old(card):
    version = re.search(r'const VERSION = "(.+?)"', CARD)[1]
    assert card.settings[-1]["version"] == version == MANIFEST["version"]


def test_the_card_explains_every_setting():
    rows = set(re.findall(r'"(\w+)"', " ".join(re.findall(r"\ball\(([^)]*)\)", CARD))))
    charts = {key for key in RULES if "chart_" in key}
    shared = {key for key in charts if key.startswith("chart_")}
    lists = {"presets", "ambient_presets", "probe_order"}
    assert rows == set(RULES) - lists - charts
    assert set(texts.SETTINGS) == rows | shared
    assert set(texts.CHART) == {key.split("_chart_")[1] for key in charts - shared}
    for name, keys in (("CHART_KEYS", set(texts.CHART)), ("CHARTS_KEYS", shared)):
        line = re.search(rf"const {name} = \[(.*)\];", CARD)[1]
        assert set(re.findall(r'"(\w+)"', line)) == keys


async def test_probe_can_be_switched_between_food_and_air(kitchen, card):
    k = kitchen
    registry = er.async_get(k.hass)
    await k.do("set_value", "number.pit_high_alarm_temperature", value=250)
    await k.do("set_value", "number.pit_low_alarm_warning_zone", value=40)
    pit = next(i for i, p in card.settings[-1]["probes"].items() if p["role"] == "ambient")
    assert (await card.ask("probe/change", device_id=pit, role="meat", color="teal"))["success"]
    await k.hass.async_block_till_done()
    assert k.state(ACTIVE) == "on" and k.state("switch.pit_high_alarm") == "on"
    assert k.hass.states.get("sensor.pit_rate_of_rise_per_hour").attributes["color"] == "teal"
    low = ("switch.pit_low_alarm", "number.pit_low_alarm_temperature",
           "number.pit_low_alarm_warning_zone", "number.pit_high_alarm_warning_zone_time",
           "binary_sensor.pit_low_alarm_triggered")
    assert not any(registry.async_get(e) for e in low)
    assert (await card.ask("probe/change", device_id=pit, role="ambient"))["success"]
    await k.hass.async_block_till_done()
    assert all(registry.async_get(e) for e in low)
    assert float(k.state("number.pit_low_alarm_warning_zone")) == 25
    assert not (await card.ask("probe/change", device_id=pit, color="pink"))["success"]


async def test_probe_can_be_renamed_without_a_reload(kitchen, card):
    k = kitchen
    manager = k.entry.runtime_data
    await k.do("set_value", "number.red_high_alarm_temperature", value=150)
    red = er.async_get(k.hass).async_get("number.red_high_alarm_temperature").device_id
    registry = dr.async_get(k.hass)
    registry.async_update_device(red, name_by_user="Probe 1")
    for name, now in (("  Chicken ", "Chicken"), ("Burger", "Burger")):
        assert (await card.ask("probe/change", device_id=red, name=name))["success"]
        await k.hass.async_block_till_done()
        device = registry.async_get(red)
        assert (device.name, device.name_by_user) == (now, None)
    assert card.settings[-1]["probes"][red]["first_name"] == "Red"
    assert k.entry.runtime_data is manager
    await k.run(1, red=151)
    assert k.titles == ["Burger is at 151°F"]
    assert not (await card.ask("probe/change", device_id=red, name="x" * 51))["success"]
    assert (await card.ask("probe/change", device_id=red, name=""))["success"]
    await k.hass.async_block_till_done()
    assert registry.async_get(red).name == "Red"


async def test_phone_can_be_added_from_the_card(kitchen, card, hass_admin_user):
    k = kitchen
    async_mock_service(k.hass, "notify", "mobile_app_tablet")
    await card.ask("settings/change", changes={})
    assert card.settings[-1]["more_phones"] == [{"service": "mobile_app_tablet", "name": "Tablet"}]
    assert not (await card.ask("phone/add", service="mobile_app_gone"))["success"]
    assert (await card.ask("phone/add", service="mobile_app_tablet"))["success"]
    await k.hass.async_block_till_done()
    assert k.entry.options["notify"] == ["mobile_app_test", "mobile_app_tablet"]
    assert k.state("switch.cook_manager_alerts_to_tablet") == "on"
    await card.ask("settings/change", changes={})
    assert card.settings[-1]["more_phones"] == []
    hass_admin_user.groups = []
    refused = await card.ask("phone/add", service="mobile_app_tablet")
    assert refused["error"]["code"] == "unauthorized"


async def test_a_silent_probe_says_when_it_was_last_seen(kitchen):
    k, red = kitchen, "binary_sensor.red_connected"
    await k.run(1, red=60)
    seen = dt_util.utcnow()
    assert "last_seen" not in k.hass.states.get(red).attributes
    await k.run(10)
    state = k.hass.states.get(red)
    assert state.state == "off"
    assert dt_util.parse_datetime(state.attributes["last_seen"]) == seen


async def test_high_alarm_stays_above_the_low_one(kitchen):
    k = kitchen
    await k.do("set_value", "number.pit_low_alarm_temperature", value=225)
    for value in (225, 150):
        with pytest.raises(ServiceValidationError, match="above the low alarm"):
            await k.do("set_value", "number.pit_high_alarm_temperature", value=value)
    assert k.state("switch.pit_high_alarm") == "off"
    device = er.async_get(k.hass).async_get("number.pit_high_alarm_temperature").device_id
    with pytest.raises(ServiceValidationError):
        await k.hass.services.async_call(
            DOMAIN, "set_target", {"device_id": device, "temperature": 200}, blocking=True)
    await k.do("set_value", "number.pit_high_alarm_temperature", value=300)
    with pytest.raises(ServiceValidationError):
        await k.do("set_value", "number.pit_low_alarm_temperature", value=300)
    await k.do("turn_off", "switch.pit_low_alarm")  # then it isn't in the way
    await k.do("set_value", "number.pit_high_alarm_temperature", value=200)
    with pytest.raises(ServiceValidationError):
        await k.do("turn_on", "switch.pit_low_alarm")


async def test_end_of_cook_says_how_long_alarms_were_disarmed(kitchen):
    k = kitchen
    for minutes, text in ((1, "1 minute"), (3, "3 minutes")):
        k.entry.runtime_data.change_settings({"no_alarm_end": minutes})
        await k.do("turn_on", "switch.red_high_alarm")
        await k.do("turn_off", "switch.red_high_alarm")
        await k.run(minutes + 1)
        assert f"All alarms have been disarmed for {text}." in k.phone[-1].data["message"]


async def test_rate_of_rise_per_minute(kitchen):
    k = kitchen
    for n in range(30):
        await k.run(0.5, red=50 + n)  # 2 °F a minute
    state = k.hass.states.get("sensor.red_rate_of_rise_per_minute")
    assert float(state.state) == pytest.approx(2, abs=0.05)
    assert state.attributes["unit_of_measurement"] == "°F/min"
    assert float(k.state("sensor.red_rate_of_rise_per_hour")) == pytest.approx(120, abs=3)


async def test_card_hears_about_the_polling_interval(kitchen, card):
    assert card.settings[-1]["polling"] == {"entity_id": POLL, "current": 300, "expected": 30}
    kitchen.hass.states.async_set(POLL, "30")
    await kitchen.hass.async_block_till_done()
    assert (await card.client.receive_json())["event"]["polling"] is None


async def test_demo_probes_come_and_go(kitchen, card):
    k = kitchen
    assert card.settings[-1]["demo_probes"] is False
    before = set(k.hass.states.async_entity_ids())
    assert (await card.ask("demo_probes", on=True))["success"]
    await k.hass.async_block_till_done()
    await k.run(1)
    assert len(k.entry.subentries) == 7
    assert k.state("binary_sensor.demo_ambient_connected") == "on"
    described = k.entry.runtime_data.describe_settings()["probes"].values()
    batteries = [p["battery"] for p in described]
    assert batteries.count(None) == 2  # the sources of Red and Pit have no device
    assert sorted(int(k.state(b)) for b in batteries if b) == [5, 20, 35, 60, 100]
    assert 149 < float(k.state("sensor.cook_manager_demo_probe_1")) < 206
    assert k.state(ACTIVE) == "off" and k.titles == []
    tests = [i for i, s in k.entry.subentries.items() if s.data.get("demo")]
    assert not {i for _, i in ir.async_get(k.hass).issues} & {f"missing_{i}" for i in tests}
    await k.do("set_value", "number.demo_chicken_high_alarm_temperature", value=100)
    assert k.state("binary_sensor.demo_chicken_high_alarm_triggered") == "on" and k.titles == []
    await k.do("press", "button.cook_manager_cook_end")
    demo_probes.remove(k.hass, k.entry)
    await k.hass.async_block_till_done()
    assert set(k.hass.states.async_entity_ids()) - {GATEWAY} == before


async def test_low_battery_alerts(hass, freezer):
    """The gateway's battery is told about once, and not again for the probe wired to it."""
    other = MockConfigEntry(domain="other")
    other.add_to_hass(hass)
    for name, entity_ids in (("red", [RED]), ("gateway", [PIT, GATEWAY])):
        device = dr.async_get(hass).async_get_or_create(
            config_entry_id=other.entry_id, identifiers={("other", name)})
        for entity_id in (*entity_ids, f"sensor.{name}_battery"):
            er.async_get(hass).async_get_or_create(
                "sensor", "other", entity_id, suggested_object_id=entity_id.split(".")[1],
                device_id=device.id,
                original_device_class="battery" if "battery" in entity_id else None)
    k = await Kitchen(hass, freezer).start()
    for name in ("red", "gateway"):
        hass.states.async_set(f"sensor.{name}_battery", "50")
    await k.run(1, red=70, pit=70)
    assert k.titles == []
    hass.states.async_set("sensor.red_battery", "15")
    hass.states.async_set("sensor.gateway_battery", "20")
    await k.run(2, red=70, pit=70)
    assert sorted(k.titles) == ["Red has a low battery", "The gateway has a low battery"]
    probes = k.entry.runtime_data.describe_settings()["probes"].values()
    assert [(p["battery"], p["wired"]) for p in probes] == [
        ("sensor.red_battery", False), ("sensor.gateway_battery", True)]
    k.entry.runtime_data.change_settings({"alert_battery": "off", "battery_low": 60})
    k.entry.runtime_data.engine.low_batteries.clear()
    await k.run(1, red=70, pit=70)
    assert len(k.titles) == 2


async def test_test_probes_of_0_1_11_become_demo_probes(hass, freezer):
    k = Kitchen(hass, freezer)
    k.entry = MockConfigEntry(domain=DOMAIN, title="Cook Manager", subentries_data=[
        ConfigSubentryData(
            data={"temperature_entity": f"sensor.cook_manager_test_probe_{n}", "role": "meat",
                  "color": "red", "max_temperature": None, "test": n},
            subentry_type="probe", title="Test ribs", unique_id=f"t{n}") for n in (1, 2)])
    await k.start()
    subs = k.entry.subentries.values()
    assert len(subs) == 5 and all(s.data["demo"] and s.title.startswith("Demo ") for s in subs)
    assert len(k.entry.runtime_data.engine.probes) == 5
    assert float(k.state("sensor.cook_manager_demo_probe_1")) > 100


async def test_card_gets_the_countdown_and_the_gateway_device(hass, freezer):
    other = MockConfigEntry(domain="other")
    other.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=other.entry_id, identifiers={("other", "gateway")})
    er.async_get(hass).async_get_or_create(
        "sensor", "other", "g", suggested_object_id=GATEWAY.split(".")[1], device_id=device.id)
    k = await Kitchen(hass, freezer).start()
    assert k.entry.runtime_data.describe_settings()["gateway_device"] == device.id
    await k.run(1, pit=250)
    await k.do("turn_on", "switch.pit_high_alarm")
    sensor = "binary_sensor.pit_high_alarm_triggered"
    await k.run(1, pit=290)
    until = dt_util.parse_datetime(hass.states.get(sensor).attributes["zone_until"])
    assert 120 <= (until - dt_util.utcnow()).total_seconds() <= 180
    await k.run(4, pit=290)
    assert k.state(sensor) == "on" and "zone_until" not in hass.states.get(sensor).attributes


async def test_first_setup_offers_demo_probes(hass):
    hass.states.async_set(RED, "70", {"device_class": "temperature", "unit_of_measurement": "°F"})
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    offer = next(k for k in r["data_schema"].schema if k == "demo_probes")
    assert offer.default() is False
    r = await hass.config_entries.flow.async_configure(
        r["flow_id"], {"probes": [RED], "demo_probes": True, "notify": []})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"limit_alert": "off"})
    await hass.async_block_till_done()
    subs = r["result"].subentries.values()
    assert [bool(s.data.get("demo")) for s in subs] == [False] + [True] * 5
    assert len({s.data["color"] for s in subs}) == 6 and "demo_probes" not in r["result"].options
    assert hass.states.get("sensor.cook_manager_demo_probe_1") is not None
    demo_probes.add(hass, r["result"])  # they're all there already
    assert len(r["result"].subentries) == 6


async def test_every_setting_is_an_entity_with_an_explanation(kitchen):
    k = kitchen
    registry = er.async_get(k.hass)
    mine = er.async_entries_for_config_entry(registry, k.entry.entry_id)
    ids = {e.unique_id.removeprefix(f"{k.entry.entry_id}_"): e for e in mine}
    names = {"reminder_every": "reminder_interval", "almost_degrees": "almost_done_degrees"}
    for key in set(RULES) - {"presets", "ambient_presets", "probe_order"}:
        entity = ids[names.get(key, key)]
        assert entity.entity_category == "config" and entity.original_name, key
        assert (entity.disabled_by is not None) == ("chart" in key or key == "layout"), key
    for entity in mine:
        state = k.hass.states.get(entity.entity_id)
        if state and entity.domain in ("number", "select", "switch"):
            assert state.attributes["explanation"], entity.entity_id


async def test_settings_can_be_changed_from_their_entities(kitchen, card):
    k = kitchen
    await k.do("select_option", "select.cook_manager_alert_gateway_lost", option="critical")
    await k.do("set_value", "number.cook_manager_cook_end_cooled_below", value=70)
    after = "number.cook_manager_alert_gateway_after"
    assert float(k.state(after)) == 0
    await k.do("set_value", after, value=12)
    assert (await card.ask("settings/change", changes={"whole_degrees": True}))["success"]
    assert k.state("switch.cook_manager_card_whole_degrees") == "on"
    assert [card.value(key) for key in ("alert_gateway", "cold", "gateway_after")] == [
        "critical", 70, 12]
    await k.do("set_value", after, value=0)
    assert k.entry.runtime_data.engine.settings.gateway_after is None
    with pytest.raises(ServiceValidationError, match="lower than both"):
        await k.do("set_value", "number.cook_manager_cook_end_cooled_below", value=150)


async def test_setting_entities_use_celsius(kitchen):
    k = kitchen
    k.hass.config.units = METRIC_SYSTEM
    assert await k.hass.config_entries.async_reload(k.entry.entry_id)
    await k.hass.async_block_till_done()
    cold, settings = "number.cook_manager_cook_end_cooled_below", lambda: (
        k.entry.runtime_data.engine.settings)
    await k.do("set_value", cold, value=20)
    await k.do("set_value", "number.cook_manager_alert_almost_done_by", value=5)
    assert settings().cold == pytest.approx(68) and settings().almost_degrees == pytest.approx(9)
    assert k.hass.states.get(cold).attributes["unit_of_measurement"] == "°C"
    assert float(k.state(cold)) == 20


async def test_probe_settings_can_be_changed_from_their_entities(kitchen):
    k = kitchen
    await k.do("set_value", "number.red_max_device_temperature", value=212)
    await k.do("select_option", "select.red_color", option="teal")
    await k.do("select_option", "select.red_max_temperature_exceeded_alert", option="regular")
    assert k.state("select.red_max_temperature_exceeded_alert") == "regular"
    red = next(s for s in k.entry.subentries.values() if s.title == "Red").data
    assert (red["max_temperature"], red["color"], red["limit_alert"]) == (212, "teal", "regular")
    await k.do("set_value", "number.red_max_device_temperature", value=0)
    assert k.state("binary_sensor.red_max_temperature_exceeded") == "unknown"
    await k.do("select_option", "select.red_measures", option="ambient")
    assert k.state("select.red_measures") == "ambient" and k.state("switch.red_low_alarm") == "off"


async def test_probe_page_has_the_battery_and_a_link_to_the_real_device(kitchen):
    k = kitchen
    other = MockConfigEntry(domain="other")
    other.add_to_hass(k.hass)
    device = dr.async_get(k.hass).async_get_or_create(
        config_entry_id=other.entry_id, identifiers={("other", "red")},
        manufacturer="ThermoWorks", model="rfx meat")
    registry = er.async_get(k.hass)
    k.hass.states.async_remove(RED)
    for kind, name in (("temperature", "red_temp"), ("battery", "red_battery")):
        registry.async_get_or_create(
            "sensor", "other", name, suggested_object_id=name, config_entry=other,
            device_id=device.id, original_device_class=kind)
    k.hass.states.async_set("sensor.red_battery", "64")
    assert await k.hass.config_entries.async_reload(k.entry.entry_id)
    await k.hass.async_block_till_done()
    battery = next(e.entity_id for e in er.async_entries_for_config_entry(
        registry, k.entry.entry_id) if e.translation_key == "battery")
    assert float(k.state(battery)) == 64
    ids = (registry.async_get(f"switch.{name}_in_use").device_id for name in ("red", "pit"))
    red, pit = (dr.async_get(k.hass).async_get(one) for one in ids)
    assert red.configuration_url == f"homeassistant://config/devices/device/{device.id}"
    assert pit.configuration_url is None
    assert (red.model, pit.model) == ("Probe, reads from ThermoWorks RFX MEAT", "Probe")

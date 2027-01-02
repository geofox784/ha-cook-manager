"""Whole cooks simulated against the engine."""

import random

import pytest

from custom_components.cook_manager.engine import (
    EndReason,
    Engine,
    Kind,
    Mode,
    Notify,
    Probe,
    Role,
)
from custom_components.cook_manager.settings import (
    AMBIENT_PRESETS,
    PRESETS,
    RULES,
    Level,
    Settings,
    changed,
    defaults,
    describe,
    dump,
    load,
)

T0 = 1_800_000_000.0


class Sim:
    """An engine with a clock."""

    def __init__(self, *probes, gateway=True, extras=False):
        self.e = Engine()
        if not extras:  # keep these out of tests about something else
            self.e.settings.reminders = False
            self.e.settings.almost_degrees = 0  # it never comes
        self.e.has_gateway = gateway
        for p in probes or (Probe("red"),):
            self.e.probes[p.id] = p
        self.t = T0
        self.gateway_up = gateway
        self.notes: list[Notify] = []

    def take(self, effects):
        self.notes += [x for x in effects if isinstance(x, Notify)]
        return effects

    def run(self, minutes, step=30, **temps):
        """Advance, reporting each probe's temperature (a number or a function of minutes)."""
        n = int(minutes * 60 / step)
        for i in range(1, n + 1):
            self.t += step
            if self.gateway_up:
                self.e.gateway_seen(self.t)
            for pid, temp in temps.items():
                value = temp(i * step / 60) if callable(temp) else temp
                self.take(self.e.sample(pid, value, self.t, self.t))
            self.take(self.e.tick(self.t))
        return self

    def alarm(self, pid="red", target=203.0):
        self.take(self.e.set_high(pid, self.t, True, target))
        return self

    def kinds(self):
        return [n.kind for n in self.notes]


def set_(s, **changes):
    """Change settings, as shown in °F and minutes."""
    s.e.change_settings(s.t, changed(s.e.settings, changes, celsius=False))
    return s


def ramp(a, b, mins):
    return lambda m: a + (b - a) * min(1, m / mins)


# Alarms

def test_high_alarm_once_per_crossing():
    s = Sim().alarm(target=150).run(60, red=ramp(40, 160, 60))
    assert s.kinds() == [Kind.HIGH_ALARM]
    assert s.notes[0].target == 150 and s.notes[0].value >= 150
    s.run(10, red=ramp(160, 140, 10))
    assert len(s.notes) == 1  # not on the way down
    s.run(10, red=ramp(140, 155, 10))
    assert len(s.notes) == 2


def test_hovering_at_target_does_not_repeat():
    s = Sim().alarm(target=150).run(10, red=149)
    for i in range(40):
        s.run(1, red=150.2 if i % 2 else 149.4)
    assert s.kinds() == [Kind.HIGH_ALARM]


def test_target_at_or_below_the_reading_triggers_at_once():
    s = Sim().alarm(target=203).run(5, red=160).alarm(target=160)
    assert s.kinds() == [Kind.HIGH_ALARM] and s.e.probes["red"].high.triggered
    s.alarm(target=160)  # nothing changed
    assert len(s.notes) == 1
    s.alarm(target=150)
    assert s.kinds() == [Kind.HIGH_ALARM] * 2
    s.alarm(target=180).run(4, red=160)  # above the reading again
    assert s.kinds()[2:] == [Kind.HANDLED] and not s.e.probes["red"].high.triggered


def test_old_reading_does_not_trigger_a_new_alarm():
    s = Sim().run(5, red=95).run(10).alarm(target=90)
    assert s.kinds() == []
    s.run(1, red=96)
    assert s.kinds() == [Kind.HIGH_ALARM]


def test_reminders_repeat_until_handled_even_if_meat_cools_or_goes_silent():
    s = Sim(extras=True).alarm(target=150).run(2, red=135).run(11, red=151)
    assert [n.reminder for n in s.notes] == [False, True, True]
    s.run(5, red=120)
    assert s.notes[-1].reminder and s.notes[-1].value == 120
    s.notes.clear()
    s.run(6)
    assert [n.kind for n in s.notes if n.reminder] == [Kind.HIGH_ALARM]
    assert s.notes[-1].age or s.notes[0].age  # it says the reading is old
    s.notes.clear()
    s.take(s.e.set_high("red", s.t, armed=False))
    s.run(10, red=151)  # and the cook ends, as no alarm is armed
    assert s.kinds() == [Kind.HANDLED, Kind.COOK_ENDED]


def test_reminder_settings():
    s = Sim(extras=True)
    s.e.settings.reminder_every = 120
    s.alarm(target=150).run(5, red=151)
    assert len(s.notes) == 3
    s.e.settings.reminders = False
    s.run(30, red=151)
    assert len(s.notes) == 3 and s.e.probes["red"].high.triggered


def test_reminders_stop_when_the_cook_ends_by_itself():
    s = Sim(extras=True).alarm(target=150).run(10, red=151).run(35)
    assert s.kinds()[-1] is Kind.COOK_ENDED
    count = len(s.notes)
    assert len(s.run(30).notes) == count


def test_reminders_carry_on_after_a_restart():
    s = Sim(extras=True).alarm(target=150).run(1, red=151)
    new = Sim()
    new.e.load(s.e.dump())
    new.t = s.t + 60
    new.run(5, red=152)
    assert [n.reminder for n in new.notes] == [True]


def test_almost_done_once_before_the_target():
    s = Sim(extras=True).alarm(target=203).run(30, red=ramp(150, 194, 30)).run(20, red=193.5)
    assert s.kinds() == [Kind.ALMOST_DONE] and s.notes[0].value >= 193
    s.alarm(target=200).run(5, red=194)  # already that close when set
    assert len(s.notes) == 1
    s.run(1, red=201)
    assert s.kinds() == [Kind.ALMOST_DONE, Kind.HIGH_ALARM]
    s = Sim(extras=True).alarm(target=203)
    set_(s, almost_degrees=20).run(30, red=ramp(150, 185, 30))
    assert s.kinds() == [Kind.ALMOST_DONE] and s.notes[0].value < 185


def pit(**kw):
    return Sim(Probe("pit", Role.AMBIENT, **kw))


def test_ambient_waits_in_the_warning_zone_and_not_at_the_target():
    s = pit().alarm("pit", 300).run(5, pit=250).run(2, pit=290)
    s.run(1, pit=270).run(2, pit=299)  # back in range starts the time again
    assert s.notes == []
    s.run(2, pit=290)
    assert s.kinds() == [Kind.HIGH_ALARM] and s.notes[0].past_for >= 180
    s.run(1, pit=300).run(5, pit=310)  # worse than it was
    assert len(s.notes) == 2
    s.run(1, pit=260)
    assert not s.e.probes["pit"].high.triggered
    s = pit().alarm("pit", 300).run(5, pit=250).run(0.5, pit=300)
    assert s.kinds() == [Kind.HIGH_ALARM]


def test_without_a_warning_zone_only_the_target_counts():
    s = set_(pit(), warning_zone=False).alarm("pit", 300)
    s.e.set_low("pit", s.t, True, 200)
    s.run(20, pit=295).run(20, pit=205)
    assert s.notes == []
    s.run(1, pit=200).run(1, pit=250).run(1, pit=300)
    assert s.kinds() == [Kind.LOW_ALARM, Kind.HIGH_ALARM]


def test_ambient_time_runs_out_between_readings():
    s = pit().alarm("pit", 300).run(5, pit=250)
    s.e.probes["pit"].stale_after = 600
    s.run(8, pit=280).run(3)
    assert s.kinds() == [Kind.HIGH_ALARM]


def test_open_lid_is_fine_but_a_dying_fire_is_not():
    s = pit()
    s.e.set_low("pit", s.t, True, 200)
    s.run(10, pit=250).run(2, pit=205).run(10, pit=245)
    assert s.notes == []
    s.run(4, pit=215)
    assert s.kinds() == [Kind.LOW_ALARM]
    s.run(5, pit=199)
    assert s.kinds() == [Kind.LOW_ALARM] * 2


def test_ambient_reminders_stop_when_back_in_range():
    s = pit().alarm("pit", 300).run(1, pit=250)
    s.e.settings.reminders = True
    s.run(6, pit=310)
    assert [n.reminder for n in s.notes] == [False, True]
    assert len(s.run(20, pit=250).notes) == 2


def test_low_alarm_ignores_a_reading_from_the_last_cook():
    s = pit().run(5, pit=250).run(60)
    s.e.set_low("pit", s.t, True, 200)
    assert Kind.LOW_ALARM not in s.run(20, pit=70).kinds()


def test_probe_limit_needs_no_alarm_or_cook():
    s = Sim(Probe("red", in_use=False, limit=212.0))
    for hottest in (211, 212, 215, 211, 209, 213):
        s.take(s.e.check_limit("red", hottest))
    assert s.kinds() == [Kind.TOO_HOT] * 2 and s.notes[0].target == 212
    assert not s.e.active and s.e.probes["red"].too_hot


def test_target_reached_during_outage_still_sounds():
    s = Sim().alarm(target=203).run(5, red=198).run(10).run(1, red=206)
    assert Kind.HIGH_ALARM in s.kinds()


def test_target_reached_during_restart_still_sounds():
    s = Sim().alarm(target=203).run(5, red=198)
    new = Sim()
    new.e.load(s.e.dump())
    new.t = s.t + 600
    new.run(1, red=206)
    assert new.e.active and Kind.HIGH_ALARM in new.kinds()


def test_restart_does_not_repeat_an_alarm():
    s = Sim().alarm(target=150).run(5, red=145).run(5, red=151)
    new = Sim()
    new.e.load(s.e.dump())
    new.t = s.t
    assert new.run(5, red=152).notes == []


def test_alarms_saved_by_0_1_1_are_kept():
    old = {"high_target": 150.0, "low_target": 225.0, "low_enabled": False, "low_armed": True}
    e = Sim(Probe("a"), Probe("b")).e
    e.load({"cook": {"active": True, "started": T0, "mode": "fast", "fast_told": False}, "probes": {
        "a": old | {"high_enabled": True, "high_armed": False, "start_armed": False},
        "b": old | {"high_enabled": False, "high_armed": True, "start_armed": True},
    }})
    a, b = e.probes.values()
    assert e.active and (a.high.armed, a.high.ready, a.start_ready) == (True, False, False)
    assert (b.high.armed, b.high.ready, b.low.armed, b.low.ready) == (False, True, False, True)


def test_alarms_saved_by_0_1_2_are_kept():
    e = Sim(Probe("pit", Role.AMBIENT)).e
    e.load({"cook": {}, "probes": {"pit": {
        "high_armed": True, "high_target": 260.0, "high_ready": False,
        "low_armed": False, "low_target": 225.0, "low_ready": True, "start_ready": False,
    }}})
    p = e.probes["pit"]
    # The warning zone of 25° started at the target then, and now ends there
    assert (p.high.armed, p.high.target, p.high.ready) == (True, 285, False)
    assert (p.low.armed, p.low.target, p.low.ready) == (False, 200, True)
    assert p.high.zone == 25 and p.high.delay == 180 and not p.start_ready


def test_stale_and_repeated_readings_ignored():
    s = Sim().alarm(target=150).run(5, red=140)
    assert s.e.sample("red", 200, s.t - 1000, s.t) == []
    assert s.e.sample("red", 200, s.t, s.t) == []
    s.t += 1000
    assert s.e.sample("red", 200, s.t - 500, s.t) == []
    assert s.e.probes["red"].value == 140


def test_big_jump_is_believed_at_once():
    s = Sim().alarm(target=203).run(5, red=60).run(0.5, red=210)
    assert s.kinds() == [Kind.HIGH_ALARM] and s.e.probes["red"].value == 210


def test_same_temperature_again_is_a_new_reading():
    s = Sim().alarm(target=203).run(30, red=150)
    assert s.e.probes["red"].last == s.t and s.notes == []


def test_disarmed_alarm_and_muted_probe():
    s = Sim(Probe("red", notify=False)).alarm(target=150).run(20, red=ramp(140, 160, 10))
    s.e.set_high("red", s.t, False)
    s.run(1, red=140).run(1, red=160)
    assert s.kinds() == [Kind.COOK_ENDED]


def test_ambient_low_alarm_waits_until_it_is_hot():
    s = Sim(Probe("pit", Role.AMBIENT))
    s.e.set_low("pit", s.t, True, 200)
    s.run(30, pit=ramp(60, 250, 30))
    assert s.e.active and s.notes == []
    s.run(10, pit=ramp(250, 201, 10))
    assert s.kinds() == [Kind.LOW_ALARM]


def test_alarms_work_without_a_cook():
    s = Sim(Probe("pit", Role.AMBIENT)).run(5, pit=250)
    s.alarm("pit", 300)
    s.e.set_low("pit", s.t, True, 200)
    s.e.active = False
    s.run(5, pit=301).run(5, pit=199)
    assert not s.e.active and s.kinds() == [Kind.HIGH_ALARM, Kind.LOW_ALARM]


def test_meat_has_no_low_alarm():
    s = Sim()
    s.e.set_low("red", s.t, True, 150)
    s.alarm(target=203).run(5, red=160).run(5, red=140)
    assert s.notes == []


# Starting

def test_arming_alarm_starts_cook():
    e = Sim().e
    e.set_high("red", T0, True)
    assert e.active


def test_hot_meat_without_alarm_asks_once():
    s = Sim().run(30, red=ramp(70, 130, 30))
    assert s.kinds() == [Kind.HOT_NO_ALARM] and not s.e.active
    s.run(5, red=70).run(5, red=95).run(5, red=105)
    assert s.kinds() == [Kind.HOT_NO_ALARM] * 2


def test_arming_a_low_alarm_starts_a_cook_and_keeps_it():
    s = pit()
    s.take(s.e.set_low("pit", s.t, True, 200))
    assert s.e.active
    s.alarm("pit", 300).take(s.e.set_high("pit", s.t, armed=False))
    assert s.run(20, pit=250).e.active
    s.take(s.e.set_low("pit", s.t, armed=False))
    assert not s.run(6, pit=250).e.active


def test_start_time_can_be_moved():
    s = Sim()
    with pytest.raises(ValueError, match="no_cook"):
        s.e.set_started(s.t, s.t)
    s.alarm().run(30, red=150)
    s.e.set_started(s.t - 10 * 3600, s.t)
    assert s.e.started == s.t - 10 * 3600 and s.run(5, red=150).e.active
    s.e.set_started(s.t - 60, s.t)
    with pytest.raises(ValueError, match="future"):
        s.e.set_started(s.t + 60, s.t)
    assert s.e.started == s.t - 60


def test_an_ambient_probe_in_the_sun_does_not_start_a_cook():
    s = Sim(Probe("pit", Role.AMBIENT)).run(30, pit=118)
    assert not s.e.active
    assert s.run(1, pit=121).e.active


def test_ambient_starts_cook_and_unused_probe_does_not():
    assert Sim(Probe("pit", Role.AMBIENT)).run(10, pit=ramp(70, 200, 10)).e.active
    assert not Sim(Probe("pit", Role.AMBIENT, in_use=False)).run(10, pit=200).e.active


# Ending

def test_cold_brisket_does_not_end_the_cook():
    s = Sim(Probe("red"), Probe("pit", Role.AMBIENT)).alarm()
    s.run(180, red=ramp(38, 79, 180), pit=225)
    assert s.e.active and s.notes == []


def test_cools_down_and_ends_disarming_alarm():
    s = Sim().alarm(target=203).run(60, red=ramp(40, 160, 60)).run(20, red=ramp(160, 70, 10))
    assert not s.e.active
    assert s.notes[-1].reason is EndReason.COLD
    p = s.e.probes["red"]
    assert not p.high.armed and p.high.target == 203


def test_undo_brings_back_the_cook_its_start_and_its_alarms():
    s = Sim(Probe("red"), Probe("blue"), Probe("pit", Role.AMBIENT), extras=True)
    s.alarm("red", 150).alarm("blue", 140).run(20, red=120, blue=145, pit=250)
    s.e.set_low("pit", s.t, True, 200)
    s.take(s.e.set_high("red", s.t, armed=False))
    started, cook = s.e.started, s.e.cook_id
    s.run(20, red=70, blue=70, pit=250)
    assert not s.e.active and s.notes[-1].reason is EndReason.COLD
    assert not any(p.armed for p in s.e.probes.values())
    s.notes.clear()
    new = Sim(*(Probe(p.id, p.role) for p in s.e.probes.values()), extras=True)
    new.e.load(s.e.dump())  # a restart in between
    new.t = s.t + 600
    new.take(new.e.undo_end(new.t))
    assert new.kinds() == [Kind.HANDLED]  # the notification with the button
    assert (new.e.active, new.e.started, new.e.cook_id) == (True, started, cook)
    red, blue, p = new.e.probes.values()
    assert [red.armed, blue.armed, p.high.armed, p.low.armed] == [False, True, False, True]
    assert blue.high.triggered  # it had gone off, so reminders carry on
    new.notes.clear()
    new.run(30, red=70, blue=70, pit=250)
    assert new.e.active and all(n.reminder for n in new.notes)  # doesn't end again at once
    assert new.take(new.e.undo_end(new.t)) == []


def test_undo_is_gone_after_a_new_cook_or_half_a_day():
    s = Sim().alarm().run(5, red=150)
    s.take(s.e.end(s.t))
    assert s.e.can_undo(s.t) and not s.e.can_undo(s.t + 13 * 3600)
    s.alarm()
    assert not s.e.can_undo(s.t)


def test_ending_from_an_alert_offers_undo_only_if_others_were_armed():
    s = Sim(Probe("red"), Probe("blue")).alarm("red", 150).alarm("blue").run(5, red=151, blue=140)
    s.notes.clear()
    s.take(s.e.end_from_alert(s.t, s.e.probes["red"].high))
    assert s.kinds() == [Kind.HANDLED, Kind.COOK_ENDED]
    assert s.notes[-1].reason is EndReason.BY_HAND
    s.take(s.e.undo_end(s.t))
    s.take(s.e.set_high("blue", s.t, armed=False))
    s.notes.clear()
    s.take(s.e.end_from_alert(s.t, s.e.probes["red"].high))
    assert s.kinds() == [Kind.HANDLED]


def test_probe_that_returns_hot_brings_the_cook_back():
    s = Sim().alarm().run(30, red=150).run(35)
    started = s.e.started
    assert s.kinds() == [Kind.PROBE_SILENT, Kind.COOK_ENDED] and not s.e.active
    s.run(1, red=160)
    assert s.kinds()[2:] == [Kind.COOK_RESUMED]
    assert s.e.active and s.e.started == started and s.e.probes["red"].high.armed
    s.run(1, red=204)
    assert s.kinds()[-1] is Kind.HIGH_ALARM


def test_a_long_custom_time_also_delays_the_end():
    s = Sim(Probe("red", mode=Mode.CUSTOM, custom_after=3600)).alarm().run(5, red=150).run(55)
    assert s.e.active and s.run(6).kinds() == [Kind.PROBE_SILENT, Kind.COOK_ENDED]


def test_probe_that_returns_cold_does_not():
    s = Sim().alarm().run(30, red=150).run(35).run(5, red=70)
    assert not s.e.active
    s.run(10, red=ramp(70, 150, 10))  # the next cook
    assert s.kinds()[-1] is Kind.HOT_NO_ALARM and not s.e.active


def test_probe_put_in_charger_ends_the_cook():
    s = Sim().alarm(target=150).run(60, red=ramp(40, 155, 60)).run(29)
    assert s.e.active
    s.run(5)
    assert not s.e.active and s.notes[-1].reason is EndReason.PUT_AWAY


def test_one_probe_still_cooking_keeps_it_going():
    s = Sim(Probe("red"), Probe("blue")).alarm("red").alarm("blue")
    s.run(30, red=140, blue=140).run(60, red=70, blue=150)
    assert s.e.active


def test_probe_in_drawer_is_not_reported_missing():
    s = Sim(Probe("red"), Probe("blue")).alarm().run(60, red=120)
    assert s.notes == []


def test_gateway_outage_warns_once_and_only_ends_after_two_hours():
    s = Sim().alarm().run(30, red=150)
    s.gateway_up = False
    s.run(110)
    assert s.kinds() == [Kind.GATEWAY_SILENT] and s.e.active
    s.run(15)
    assert not s.e.active and s.notes[-1].reason is EndReason.OUTAGE


def test_frozen_wired_reading_is_not_fresh():
    s = Sim(Probe("pit", Role.AMBIENT)).run(10, pit=200)
    s.gateway_up = False
    s.alarm("pit", 300)
    frozen = s.t
    for _ in range(20):
        s.t += 30
        s.take(s.e.sample("pit", 200, frozen, s.t) + s.e.tick(s.t))
    assert not s.e.probes["pit"].fresh(s.t) and s.kinds() == [Kind.GATEWAY_SILENT]


def test_silent_probe_warns_and_recovers():
    s = Sim(Probe("red"), Probe("blue")).alarm("red").alarm("blue")
    s.run(5, red=150, blue=150).run(10, blue=150)
    assert s.kinds() == [Kind.PROBE_SILENT] and s.e.active
    s.run(5, red=151, blue=150).run(5, blue=150)
    assert s.kinds() == [Kind.PROBE_SILENT] * 2


@pytest.mark.parametrize(("mode", "seconds"), [
    (Mode.RFX_1, 75), (Mode.RFX_1_5, 120), (Mode.RFX_3, 240), (Mode.CUSTOM, 600)])
def test_dropout_alert_time(mode, seconds):
    s = Sim(Probe("red", mode=mode, custom_after=600)).alarm().run(5, red=150)
    s.run(seconds / 60, step=5)
    assert s.notes == []
    assert s.run(0.2, step=5).kinds() == [Kind.PROBE_SILENT]


def test_only_probes_with_an_armed_alarm_alert():
    s = Sim(Probe("red"), Probe("blue")).alarm("red").run(5, red=150, blue=90)
    assert s.run(10, red=150).notes == []
    s.alarm("blue")  # it was already silent
    assert s.run(10, red=150).notes == []
    s.run(1, red=150, blue=90).run(10, red=150)
    assert s.kinds() == [Kind.PROBE_SILENT]


def test_dropout_goes_by_last_seen():
    s = Sim().alarm().run(5, red=150)
    for _ in range(40):
        s.t += 30
        s.e.gateway_seen(s.t)
        s.e.heard("red", s.t, s.t)
        s.take(s.e.tick(s.t))
    assert s.notes == [] and s.e.probes["red"].last < s.t - 600


def test_restart_does_not_count_as_silence():
    s = Sim(Probe("red", mode=Mode.RFX_1)).alarm().run(5, red=150)
    new = Sim(Probe("red"))
    new.e.load(s.e.dump())
    new.t = new.e.since = s.t + 3600
    assert new.e.probes["red"].mode is Mode.RFX_1
    assert new.run(1).notes == [] and new.e.active
    assert new.run(1).kinds() == [Kind.PROBE_SILENT]


def test_gateway_going_down_is_one_alert():
    s = Sim(Probe("a", mode=Mode.RFX_1), Probe("b", mode=Mode.RFX_1), Probe("c"))
    s.e.gateway_stale_after = 90
    for i in "abc":
        s.alarm(i)
    s.run(5, a=150, b=150, c=150)
    s.gateway_up = False
    s.run(20, step=5)
    assert s.kinds() == [Kind.GATEWAY_SILENT]
    s.gateway_up = True
    s.run(1, step=5).run(20, a=150, b=150)  # c doesn't come back
    assert [(n.kind, n.probe_id) for n in s.notes[1:]] == [(Kind.PROBE_SILENT, "c")]


def test_all_probes_silent_without_a_gateway_is_an_outage():
    s = Sim(Probe("red"), Probe("blue"), gateway=False).alarm("red").alarm("blue")
    s.run(5, red=150, blue=150).run(60)
    assert s.kinds() == [Kind.ALL_SILENT] and s.e.active
    s.run(2, red=150, blue=150).run(20, blue=150)
    assert s.kinds() == [Kind.ALL_SILENT, Kind.PROBE_SILENT]


def reports(s, every, count=5, change=0.0, start=150.0):
    for i in range(count):
        s.t += every
        s.take(s.e.observe("red", s.t, {"tip": start + i * change, "handle": 90.0}))
    return s


@pytest.mark.parametrize(("every", "looks"), [
    (31, Mode.RFX_1), (62, Mode.RFX_1_5), (184, None), (100, None)])
def test_mode_suggestion(every, looks):
    s = reports(Sim(), every)
    assert s.e.probes["red"].suggested is looks
    assert [n.mode for n in s.notes] == ([looks] if looks else [])


def test_mode_suggestion_ignores_changing_temperatures_and_custom():
    assert reports(Sim(), 30, change=1.2).notes == []
    assert reports(Sim(Probe("red", mode=Mode.CUSTOM)), 30).notes == []
    assert reports(Sim(), 30, count=3).notes == []  # only two gaps


def test_mode_suggestion_goes_away():
    s = reports(Sim(), 30)
    s.take(s.e.set_mode("red", Mode.RFX_1))
    assert s.kinds() == [Kind.MODE_MISMATCH, Kind.HANDLED]
    assert reports(s, 30).kinds() == [Kind.MODE_MISMATCH, Kind.HANDLED]
    assert reports(s, 180).kinds()[2:] == [Kind.MODE_MISMATCH]


def test_disarming_alarms_ends_after_grace_only_if_one_was_used():
    s = Sim().alarm().run(5, red=150)
    s.e.set_high("red", s.t, False)
    s.run(0.5, red=150)
    assert s.e.active
    s.run(1, red=150)
    assert s.notes[-1].reason is EndReason.ALARMS_OFF
    s = Sim()
    s.take(s.e.start(s.t))
    assert s.run(60, red=150).e.active


def test_manual_end_disarms_alarms_keeps_targets_and_is_silent():
    s = Sim().alarm(target=195).run(5, red=150)
    s.take(s.e.end(s.t))
    p = s.e.probes["red"]
    assert not s.e.active and not p.high.armed and p.high.target == 195
    assert s.run(30, red=150).notes == []


def test_resume_leaves_alarms_disarmed():
    s = Sim().alarm().run(5, red=150)
    s.take(s.e.end(s.t))
    s.take(s.e.start(s.t))
    assert s.e.active and not s.e.probes["red"].high.armed


# Master target

def test_apply_master_is_one_time_and_meat_in_use_only():
    e = Sim(Probe("a"), Probe("b", in_use=False), Probe("pit", Role.AMBIENT)).e
    e.master_target = 165
    e.apply_master(T0)
    e.master_target = 180
    assert [p.high.target for p in e.probes.values()] == [165, 203, 203]
    assert [p.high.armed for p in e.probes.values()] == [True, False, False]


def test_prompt_also_comes_during_a_cook():
    s = Sim(Probe("red"), Probe("blue")).alarm("red").run(30, red=60, blue=ramp(70, 130, 30))
    assert s.kinds() == [Kind.HOT_NO_ALARM] and s.notes[0].probe_id == "blue"


# Rate of rise

@pytest.mark.parametrize("rate", [-60, 0, 8, 120])
def test_rate_with_irregular_noisy_readings(rate):
    rng = random.Random(1)
    s, p, start = Sim(), None, T0
    for _ in range(60):
        s.t += rng.uniform(20, 60)
        v = round(150 + rate * (s.t - start) / 3600 + rng.gauss(0, 0.05), 1)
        s.e.sample("red", v, s.t, s.t)
        p = s.e.probes["red"]
    assert p.rate(s.t) == pytest.approx(rate, abs=1.5)


def test_rate_unknown_when_it_would_mislead():
    s = Sim()
    p = s.e.probes["red"]
    assert p.rate(s.t) is None
    assert s.run(3, red=150) and p.rate(s.t) is None  # too little history
    s.run(10, red=150)
    assert p.rate(s.t) == pytest.approx(0)
    s.run(5)
    assert p.rate(s.t) is None  # stale
    s.run(1, red=170)
    assert p.rate(s.t) is None  # the gap isn't a climb


# Settings

def test_settings_saved_by_0_1_4_are_kept_except_the_old_ambient_time():
    e = Sim(Probe("pit", Role.AMBIENT)).e
    alarm = {"armed": True, "target": 260.0, "window": 30.0, "delay": 600.0}
    old = {
        "cook": {"critical": True, "reminders": False, "reminder_every": 120.0,
                 "almost_done": False, "almost_degrees": 7.0},
        "probes": {"pit": {"high": alarm, "low": alarm | {"delay": 420.0}}},
    }
    e.load(old)
    s, p = e.settings, e.probes["pit"]
    assert s.alert_meat is s.alert_ambient is Level.CRITICAL
    assert s.alert_almost_done is Level.OFF and s.alert_gateway is Level.REGULAR
    assert (s.reminders, s.reminder_every, s.ambient_reminder_every) == (False, 120, 120)
    assert s.almost_degrees == 7
    assert (p.high.delay, p.high.zone, p.low.delay) == (180, 30, 420)
    assert (p.high.target, p.low.target) == (290, 230)  # alerts come at the same readings
    p.high.delay = 600.0  # chosen by hand after the update
    new = Sim(Probe("pit", Role.AMBIENT)).e
    new.load(e.dump())
    assert new.probes["pit"].high.target == 290  # only once
    assert new.settings == s and new.probes["pit"].high.delay == 600


def test_a_meat_probe_that_becomes_ambient_gets_the_usual_zone():
    meat = Sim().alarm(target=250).e.dump()
    for saved in (meat, {k: v for k, v in meat.items() if k != "settings"}):
        e = Sim(Probe("red", Role.AMBIENT)).e
        e.load(saved)
        p = e.probes["red"]
        assert (p.high.zone, p.high.delay, p.low.delay) == (25, 180, 180)
        assert p.high.armed and p.high.target == 250


def test_every_setting_survives_being_shown_and_saved():
    for celsius in (False, True):
        shown = {k: d["value"] for k, d in describe(defaults(celsius), celsius).items()}
        shown |= {"presets": [{"name": "Tri-tip", "temperature": 55}], "gateway_after": 5,
                  "ambient_presets": [{"name": "Jerky", "temperature": 75}],
                  "probe_order": ["b", "a"], "ambient_chart_range": "alarms"}
        new = changed(Settings(), shown, celsius)
        assert {k: d["value"] for k, d in describe(new, celsius).items()} == shown
        assert load(Settings(), dump(new)) == new
    assert shown["raise_by"] == 3 and shown["ambient_margin"] == 30 and shown["max_target"] == 315.6
    assert new.presets[0]["target"] == pytest.approx(131)


@pytest.mark.parametrize("changes", [
    {"nothing": 1}, {"reminder_every": 0}, {"reminder_every": None}, {"reminder_every": "5"},
    {"reminder_every": True}, {"reminders": 1}, {"alert_meat": "loud"}, {"cold": 100},
    {"ambient_hot": 75}, {"meat_chart_low": 200, "meat_chart_high": 100},
    {"presets": [{"name": " ", "temperature": 130}]}, {"presets": [{"name": "Steak"}]},
    {"reminder_every": float("nan")}, {"probe_order": "a"}, {"probe_order": [1]},
    {"layout": "under"}, {"chart_time_every": 0},
])
def test_settings_that_make_no_sense_are_refused(changes):
    with pytest.raises(ValueError):
        changed(Settings(), changes, celsius=False)


def test_a_probe_hidden_in_the_chart_is_back_once_it_is_added_again():
    s = Sim(Probe("red"), Probe("blue"))
    for p in s.e.probes.values():
        p.charted = False
    s.e.set_in_use("red", False, s.t)
    s.e.set_in_use("red", True, s.t)
    new = Engine()
    new.probes = {i: Probe(i) for i in ("red", "blue")}
    new.load(s.e.dump())
    assert [p.charted for p in new.probes.values()] == [True, False]


def test_time_settings_of_either_chart_from_before_0_1_9_are_kept_for_both():
    new = load(Settings(), {"meat_chart_time": "clock", "ambient_chart_time": "elapsed",
                            "meat_chart_lines": True, "ambient_chart_lines": False,
                            "ambient_chart_time_every": None})
    assert (new.chart_time, new.chart_lines, new.chart_time_every) == ("elapsed", True, None)
    saved = {"chart_time": "clock", "ambient_chart_time": "elapsed"}
    assert load(Settings(), saved).chart_time == "clock"


def test_a_chart_range_from_before_0_1_8_stays_fixed():
    new = load(Settings(), {"meat_chart_low": 50.0, "ambient_chart_low": None})
    assert (new.meat_chart_range, new.ambient_chart_range) == ("fixed", "fit")
    assert load(new, {"meat_chart_low": 50.0, "meat_chart_range": "fit"}).meat_chart_range == "fit"


def test_presets_are_all_allowed_targets():
    assert all(RULES["presets"].low < t < 212 for cuts in PRESETS.values() for _, t in cuts)
    usual = Settings()
    assert all(
        RULES["ambient_presets"].low < t - usual.ambient_margin
        and t + usual.ambient_margin <= usual.max_target
        for ones in AMBIENT_PRESETS.values() for _, t in ones
    )


def test_without_automatic_start_only_the_button_starts_a_cook():
    s = set_(Sim(Probe("red"), Probe("pit", Role.AMBIENT)), auto_start=False)
    s.alarm("red", 150).run(5, red=145, pit=250)
    assert not s.e.active
    s.run(1, red=151, pit=250)
    assert s.kinds() == [Kind.HIGH_ALARM]  # alarms don't need a cook
    s.take(s.e.start(s.t))
    assert s.e.active


def test_without_automatic_end_a_cook_goes_on():
    s = set_(Sim(), auto_end=False).alarm().run(5, red=150)
    s.take(s.e.set_high("red", s.t, False))
    s.run(20, red=70).run(200)
    assert s.e.active and Kind.COOK_ENDED not in s.kinds()
    s.take(s.e.end(s.t))
    assert not s.e.active


def test_start_and_end_follow_the_settings():
    s = set_(Sim(Probe("pit", Role.AMBIENT)), ambient_hot=150, meat_hot=130, cold=100, cold_for=10)
    s.run(5, pit=140)
    assert not s.e.active
    s.run(5, pit=155)
    assert s.e.active
    s.run(9, pit=95)
    assert s.e.active
    s.run(2, pit=95)
    assert not s.e.active and s.notes[-1].reason is EndReason.COLD
    s = set_(Sim(), silent_end=60, no_alarm_end=10).alarm().run(5, red=150).run(55)
    assert s.e.active
    assert not s.run(10).e.active
    s = set_(Sim(gateway=False), outage_end=240, no_alarm_end=10).alarm().run(5, red=150)
    s.take(s.e.set_high("red", s.t, False))
    assert s.run(9, red=150).e.active and not s.run(2, red=150).e.active


def test_each_automatic_start_can_be_turned_off():
    probes = lambda: (Probe("red"), Probe("pit", Role.AMBIENT))  # noqa: E731
    s = set_(Sim(*probes()), start_armed=False).alarm().run(1, red=90)
    assert not s.e.active
    assert s.run(1, red=101).e.active
    s = set_(Sim(*probes()), start_armed=False, start_meat_hot=False).alarm().run(5, red=150)
    assert not s.e.active
    assert s.run(1, pit=200).e.active
    s = set_(Sim(*probes()), start_ambient_hot=False).run(5, pit=200)
    assert not s.e.active
    assert s.alarm().e.active


def test_warming_up_has_its_own_temperature():
    s = set_(Sim(), warm_at=80, meat_hot=130).run(5, red=85).run(5, red=140)
    assert s.kinds() == [Kind.HOT_NO_ALARM] and s.notes[0].value == 85 and not s.e.active
    s.run(5, red=72).run(5, red=85)  # not cool enough to ask again
    assert len(s.notes) == 1
    s.run(5, red=60).run(5, red=85)
    assert len(s.notes) == 2
    s = set_(Sim(), warm_at=150, start_armed=False).run(5, red=140)
    assert s.kinds() == []
    assert s.run(5, red=80).alarm().run(5, red=110).run(5, red=160).e.active and s.notes == []


def test_warming_up_keeps_the_temperature_it_shared():
    assert load(Settings(), {"meat_hot": 90.0}).warm_at == 90
    assert load(Settings(), {"meat_hot": 90.0, "warm_at": 70.0}).warm_at == 70
    s = Sim().run(5, red=120)
    saved = s.e.dump()
    del saved["probes"]["red"]["warm_ready"]
    new = Sim()
    new.e.load(saved)
    assert not new.e.probes["red"].warm_ready


def test_each_automatic_end_can_be_turned_off():
    def cook(**changes):
        return set_(Sim(), **changes).alarm().run(5, red=150)

    assert cook(end_cold=False).run(60, red=70).e.active
    assert not cook(end_silent=False).run(60, red=70).e.active
    assert cook(end_silent=False).run(300).e.active
    s = cook(end_no_alarm=False)
    s.take(s.e.set_high("red", s.t, False))
    assert s.run(10, red=150).e.active
    s = cook(end_outage=False)
    s.gateway_up = False
    assert s.run(300).e.active
    s = cook()
    s.gateway_up = False
    assert s.run(150, red=150).e.active  # a probe still reports
    assert not s.run(121).e.active


def test_ambient_reminders_have_their_own_time():
    s = Sim(Probe("red"), Probe("pit", Role.AMBIENT), extras=True)
    set_(s, ambient_reminder_every=2, reminder_every=10)
    s.alarm("red", 150).alarm("pit", 300).run(1, red=120, pit=250).run(9, red=151, pit=310)
    reminded = [n.probe_id for n in s.notes if n.reminder]
    assert reminded == ["pit"] * 4


def test_a_longer_gateway_time_rides_out_a_short_outage():
    s = Sim(Probe("a", mode=Mode.RFX_1))
    s.e.gateway_stale_after, s.e.gateway_alert_after = 90, 600
    s.alarm("a").run(5, a=150)
    s.gateway_up = False
    s.run(8, step=5)
    assert s.e.gateway_ok(s.t) is False
    s.gateway_up = True
    s.run(2, a=150)
    assert s.notes == []
    s.gateway_up = False
    s.run(11, step=5)
    assert s.kinds() == [Kind.GATEWAY_SILENT]


def test_rate_follows_its_window_at_once():
    s = set_(Sim(), rate_window=3).run(2, red=ramp(100, 110, 2))
    p = s.e.probes["red"]
    assert s.e.rate(p, s.t) == pytest.approx(300)
    s.run(30, red=110)
    assert s.e.rate(p, s.t) == pytest.approx(0)
    assert s.e.rate(set_(s, rate_window=60).e.probes["red"], s.t) > 1


def test_low_battery_is_told_once_until_charged():
    s = Sim().run(1, red=70)
    check = lambda level: s.take(s.e.check_battery("red", level, s.t))  # noqa: E731
    check(21)
    assert s.kinds() == []
    for level in (20, 19, 21, 20):
        check(level)
    assert s.kinds() == [Kind.LOW_BATTERY]
    data = s.e.dump()
    s.e.low_batteries = []
    s.e.load(data)
    check(18)  # a restart doesn't repeat it
    assert s.kinds() == [Kind.LOW_BATTERY]
    check(90)
    set_(s, battery_low=50)
    check(45)
    assert s.kinds() == [Kind.LOW_BATTERY, Kind.HANDLED, Kind.LOW_BATTERY]


def test_low_battery_of_a_silent_or_muted_probe_is_not_told():
    s = Sim().run(1, red=150).run(10)
    assert s.e.check_battery("red", 5, s.t) == []  # docked, so it's an old level
    s.run(1, red=150)
    s.e.probes["red"].notify = False
    assert s.e.check_battery("red", 5, s.t) == []
    assert [n.probe_id for n in s.e.check_battery(None, 5, s.t)] == [None]
    s.gateway_up = False
    s.run(10)
    s.e.low_batteries = []
    assert s.e.check_battery(None, 5, s.t) == []


def test_countdown_in_the_warning_zone():
    s = Sim(Probe("pit", Role.AMBIENT))
    pit = s.e.probes["pit"]
    pit.high.zone, pit.high.delay = 25, 180
    s.run(1, pit=250).alarm("pit", 300)
    until = lambda: s.e.zone_until(pit, pit.high, s.t)  # noqa: E731
    assert until() is None
    s.run(1, pit=280)
    assert until() == s.t - 30 + 180
    s.run(1, pit=260)
    assert until() is None  # back out
    s.run(1, pit=280).run(3, pit=280)
    assert pit.high.triggered and until() is None


def test_demo_probes_do_not_keep_a_real_cook_going():
    for demo in (True, False):
        s = Sim(Probe("red"), Probe("show", demo=demo)).alarm()
        s.run(5, red=150, show=150).run(60, red=70, show=150)
        assert s.e.active is not demo
    s = Sim(Probe("show", demo=True)).alarm("show").run(5, show=150).run(60, show=150)
    assert s.e.active


def test_settings_of_0_1_11_keep_their_values():
    new = load(Settings(), {
        "smoker_presets": [{"name": "Jerky", "target": 165}], "smoker_margin": 40,
        "meat_chart_range": "readings", "ambient_chart_range": "alarms",
    })
    assert (new.ambient_presets[0]["name"], new.ambient_margin) == ("Jerky", 40)
    assert (new.meat_chart_range, new.ambient_chart_range) == ("fit", "alarms")

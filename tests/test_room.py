"""Verhalten eines Raums."""

import pytest
from homeassistant.core import State
from pytest_homeassistant_custom_component.common import mock_restore_cache

from custom_components.lichtsteuerung.buttons import Command, parse_action

from .conftest import HOLD, LAMP, PIR, PIR2, STRIP

NIGHT = ("Nacht", {"time": "23:00:00", "brightness": 10, "lights": [STRIP]})
DAY = ("Tag", {"time": "07:00:00", "brightness": 100})


async def test_motion_delay_dim_off(room):
    await room.setup()
    await room.set(PIR, "on")
    assert room.on() and room.status == "auto"
    await room.wait(600)
    assert room.on()
    await room.set(PIR, "off")
    await room.wait(104)
    assert room.status == "auto"
    await room.wait(2)
    assert room.status == "dim" and room.pct() == 33
    await room.wait(16)
    assert not room.on() and room.status == "off"


async def test_delay_in_seconds(room):
    """10 Sekunden heißt 10 Sekunden, das Abdimmen zählt mit."""
    await room.setup()
    room.entry.runtime_data.delay_minutes = 10 / 60
    await room.set(PIR, "on")
    await room.set(PIR, "off")
    await room.wait(6)
    assert room.status == "auto"
    await room.wait(1)
    assert room.status == "dim"
    await room.wait(4)
    assert not room.on()


async def test_motion_while_dimming_restores(room):
    await room.setup()
    await room.set(PIR, "on")
    await room.set(PIR, "off")
    await room.wait(121)
    assert room.status == "dim"
    await room.set(PIR, "on")
    assert room.pct() == 100 and room.status == "auto"


async def test_manual_off_blocks_motion_until_empty(room):
    await room.setup()
    await room.set(PIR, "on")
    await room.wait(20)
    room.lamp(LAMP, "off")
    room.lamp(STRIP, "off")
    await room.hass.async_block_till_done()
    assert room.status == "manual_off"
    await room.set(PIR, "off")
    await room.set(PIR, "on")
    assert not room.on()
    await room.set(PIR, "off")
    await room.wait(1801)
    assert room.status == "off"
    await room.set(PIR, "on")
    assert room.on()


async def test_manual_off_right_after_motion(room):
    """Direkt verbundener Schalter schaltet kurz nach der Automatik wieder aus."""
    await room.setup(lights=(LAMP,))
    await room.set(PIR, "on")
    await room.wait(1)
    room.lamp(LAMP, "off")
    await room.hass.async_block_till_done()
    await room.wait(6)
    assert room.status == "manual_off"


async def test_stale_report_is_not_manual(room):
    """Verspätete Meldung einer Lampe gilt nicht als Handbedienung."""
    await room.setup(lights=(LAMP,), warn_seconds=0)
    await room.set(PIR, "on")
    await room.set(PIR, "off")
    await room.wait(121)
    room.lamp(LAMP, "on", 20)
    await room.hass.async_block_till_done()
    room.lamp(LAMP, "off")
    await room.hass.async_block_till_done()
    await room.wait(6)
    assert room.status == "off"


async def test_lost_off_command_is_repeated(room):
    await room.setup(lights=(LAMP,), warn_seconds=0)
    await room.set(PIR, "on")
    await room.wait(6)
    await room.set(PIR, "off")
    room.dead.add(LAMP)
    await room.wait(121)
    assert room.on()
    room.dead.clear()
    await room.wait(6)
    assert not room.on() and room.status == "off"


async def test_app_change_in_grace_is_manual(room):
    await room.setup(lights=(LAMP,))
    await room.set(PIR, "on")
    room.lamp(LAMP, "off", user="lars")
    await room.hass.async_block_till_done()
    assert room.status == "manual_off"


async def test_changing_brightness_keeps_automation(room):
    """Heller oder dunkler stellen verhindert das Ausschalten nicht."""
    await room.setup(lights=(LAMP,))
    await room.set(PIR, "on")
    await room.wait(10)
    room.lamp(LAMP, "on", 100, user="ich")
    await room.hass.async_block_till_done()
    assert room.status == "auto"
    await room.set(PIR, "off")
    await room.wait(106)
    assert room.status == "dim"
    await room.set(PIR, "on")
    assert room.pct() == 39  # So hell wie selbst eingestellt
    await room.set(PIR, "off")
    await room.wait(106)
    await room.wait(16)
    assert not room.on()


async def test_reload_keeps_automation(room):
    """Einstellungen speichern bei brennendem Licht hält es nicht fest."""
    await room.setup(lights=(LAMP,))
    await room.set(PIR, "on")
    room.hass.config_entries.async_update_entry(
        room.entry, options={**room.entry.options, "outside": "motion"}
    )
    await room.hass.async_block_till_done()
    assert room.status == "auto"


async def test_off_is_repeated_until_it_works(room):
    await room.setup(lights=(LAMP,), warn_seconds=0)
    await room.set(PIR, "on")
    await room.wait(31)
    await room.set(PIR, "off")
    room.dead.add(LAMP)
    await room.wait(121)
    for _ in range(3):
        await room.wait(6)
    assert room.on()
    room.dead.clear()
    await room.wait(6)
    assert not room.on() and room.status == "off"


async def test_real_switch_after_confirmed_command(room):
    """Bestätigte Befehle verdecken keine echte Handbedienung."""
    await room.setup(lights=(LAMP,), warn_seconds=0)
    room.entry.runtime_data.delay_minutes = 10 / 60
    await room.set(PIR, "on")
    await room.set(PIR, "off")
    await room.wait(11)
    await room.wait(6)
    assert room.status == "off"
    room.lamp(LAMP, "on")
    await room.hass.async_block_till_done()
    assert room.status == "manual_on"


async def test_lux_and_sun(room):
    await room.set("sensor.lux", "200")
    await room.setup(only_dark=True, lux_sensor="sensor.lux")
    await room.set(PIR, "on")
    assert not room.on()
    await room.set("sensor.lux", "10")
    assert room.on()


async def test_sun_fallback(room):
    await room.setup(only_dark=True)
    await room.set("sun.sun", "above_horizon", elevation=14)
    await room.set(PIR, "on")
    assert not room.on()
    await room.set("sun.sun", "below_horizon", elevation=-5)
    assert room.on()


async def test_pet_two_sensors(room):
    await room.setup(motion=(PIR, PIR2), min_sensors=2)
    await room.set(PIR, "on")
    assert not room.on()
    await room.set(PIR2, "on")
    assert room.on()
    await room.set(PIR2, "off")
    await room.wait(600)
    assert room.status == "auto"


async def test_pet_confirm(room):
    await room.setup(confirm_seconds=5)
    await room.set(PIR, "on")
    await room.wait(3)
    await room.set(PIR, "off")
    await room.wait(10)
    assert not room.on()
    await room.set(PIR, "on")
    await room.wait(6)
    assert room.on()


async def test_pet_nobody_home(room):
    await room.set("person.lars", "not_home")
    await room.setup(persons=["person.lars"])
    await room.set(PIR, "on")
    assert not room.on()
    await room.set("person.lars", "home")
    assert room.on()
    await room.set("person.lars", "not_home")
    await room.wait(121)
    await room.wait(16)
    assert not room.on()


async def test_hold_sensor_only_holds(room):
    await room.setup(hold_sensors=[HOLD])
    await room.set(HOLD, "on")
    assert not room.on()
    await room.set(PIR, "on")
    await room.set(PIR, "off")
    await room.wait(600)
    assert room.status == "auto"


async def test_schedule_night(room):
    await room.setup([DAY, NIGHT])
    await room.set(PIR, "on")
    assert room.pct() == 100
    room.freezer.move_to("2026-12-16 21:59:50+00:00")
    await room.wait(15)  # 23:00 Uhr in Berlin
    segment = room.hass.states.get("sensor.licht_flur_zeitabschnitt")
    assert segment.state == "Nacht"
    assert segment.attributes["next_segment"] == "Tag"
    assert not room.on(LAMP) and room.pct(STRIP) == 10
    assert room.status == "auto"


async def test_schedule_hold_mode(room):
    """Nachts darf der Hund laufen: nur der Schalter macht an."""
    await room.setup([("Nacht", {"time": "00:00:00", "mode": "hold", "delay": 1})])
    await room.set(PIR, "on")
    assert not room.on()
    room.entry.runtime_data.handle_command(Command.ON)
    await room.hass.async_block_till_done()
    assert room.on()
    await room.set(PIR, "off")
    await room.wait(61)
    assert not room.on()


async def test_schedule_fixed_on_without_sensors(room):
    """Außenlicht: ab Sonnenuntergang an, um 23 Uhr aus."""
    await room.setup(
        [
            ("Abend", {"start_type": "sunset", "mode": "on", "brightness": 50}),
            ("Aus", {"time": "23:00:00", "mode": "off"}),
        ],
        motion=(),
    )
    assert not room.on()
    room.freezer.move_to("2026-12-16 14:50:00+00:00")
    await room.wait(1)
    assert not room.on()
    room.freezer.move_to("2026-12-16 15:00:00+00:00")
    await room.wait(1)
    assert room.pct() == 50
    room.freezer.move_to("2026-12-16 22:00:01+00:00")
    await room.wait(1)
    await room.wait(1)
    assert not room.on()


async def test_schedule_weekdays(room):
    """Mittwoch bis Freitag Werktag, ab Samstag der Wochenendplan."""
    work = ["mon", "tue", "wed", "thu", "fri"]
    await room.setup(
        [
            ("Werktag", {"time": "06:00:00", "days": work}),
            ("Wochenende", {"time": "09:00:00", "days": ["sat", "sun"]}),
        ]
    )
    ctl = room.entry.runtime_data
    assert ctl.segment.name == "Werktag"
    room.freezer.move_to("2026-12-19 07:59:00+00:00")
    await room.wait(1)
    assert ctl.segment.name == "Werktag"
    room.freezer.move_to("2026-12-19 08:00:01+00:00")
    await room.wait(1)
    assert ctl.segment.name == "Wochenende"
    assert ctl.next_segment.name == "Werktag"


async def test_buttons(room):
    await room.setup()
    press = room.entry.runtime_data.handle_command
    for command, on, status in (
        (Command.TOGGLE, True, "manual_on"),
        (Command.DARKER, True, "manual_on"),
        (Command.TOGGLE, False, "manual_off"),
        (Command.ON, True, "manual_on"),
        (Command.OFF, False, "manual_off"),
        (Command.RESUME, False, "off"),
    ):
        press(command)
        await room.hass.async_block_till_done()
        assert (room.on(), room.status) == (on, status), command


async def test_button_keeps_brightness(room):
    """Aus und wieder an ändert die Helligkeit nicht."""
    await room.setup([DAY, NIGHT])
    ctl = room.entry.runtime_data

    async def press(command):
        ctl.handle_command(command)
        await room.hass.async_block_till_done()

    await press(Command.TOGGLE)
    assert room.pct() == 100  # Plan
    room.lamp(LAMP, "on", 77, user="ich")
    room.lamp(STRIP, "on", 128, user="ich")
    await room.hass.async_block_till_done()
    await press(Command.ON)
    assert (room.pct(LAMP), room.pct(STRIP)) == (30, 50)
    for _ in range(2):
        await press(Command.TOGGLE)
        assert not room.on()
        await press(Command.TOGGLE)
        assert (room.pct(LAMP), room.pct(STRIP)) == (30, 50)
    await press(Command.OFF)
    room.freezer.move_to("2026-12-16 22:00:01+00:00")
    await room.wait(1)
    await press(Command.TOGGLE)
    assert room.pct(STRIP) == 10  # Nachts gilt wieder der Plan


async def test_button_ignores_plan_without_automatic(room):
    """Ohne Automatik bestimmt der Zeitplan keine Helligkeit."""
    await room.setup([DAY], lights=(LAMP,))
    ctl = room.entry.runtime_data
    ctl.set_enabled(False)
    room.calls.clear()
    ctl.handle_command(Command.TOGGLE)
    await room.hass.async_block_till_done()
    assert room.on() and "brightness_pct" not in room.calls[0][1]
    room.lamp(LAMP, "on", 51, user="ich")
    await room.hass.async_block_till_done()
    ctl.handle_command(Command.TOGGLE)
    await room.hass.async_block_till_done()
    ctl.handle_command(Command.TOGGLE)
    await room.hass.async_block_till_done()
    assert room.pct() == 20


async def test_warning_level_is_not_remembered(room):
    """Die Vorwarnung vor dem Ausschalten ist keine gewünschte Helligkeit."""
    await room.setup([DAY], lights=(LAMP,))
    await room.set(PIR, "on")
    room.entry.runtime_data.delay_minutes = 1
    await room.set(PIR, "off")
    await room.wait(61)
    assert room.status == "dim" and room.pct() == 33
    await room.wait(20)
    assert not room.on()
    room.entry.runtime_data.handle_command(Command.ON)
    await room.hass.async_block_till_done()
    assert room.pct() == 100


PRESET = {
    "light": "on",
    "brightness": 100,
    "kelvin": 6000,
    "pause": True,
    "again": "auto",
}


async def test_preset_button_pauses_automatic(room):
    """Erster Druck: kaltweiß und Automatik aus. Zweiter Druck: Automatik an."""
    await room.setup([("Nacht", {"time": "00:00:00", "brightness": 10})])
    ctl = room.entry.runtime_data
    switch = next(
        s.entity_id
        for s in room.hass.states.async_all("switch")
        if "flur" in s.entity_id
    )

    async def press(key="taste 1", **data):
        ctl._press_preset(key, {**PRESET, **data})
        await room.hass.async_block_till_done()
        return ctl.enabled

    await room.set(PIR, "on")
    assert room.pct() == 10
    room.calls.clear()
    assert await press() is False
    assert room.pct() == 100 and room.calls[0][1]["color_temp_kelvin"] == 6000
    assert room.hass.states.get(switch).state == "off"
    await room.set(PIR, "off")
    await room.wait(3 * 3600)
    assert room.on()  # Bleibt an, bis wieder gedrückt wird
    assert await press() is True
    assert room.pct() == 10 and room.status == "auto"
    assert room.hass.states.get(switch).state == "on"
    await room.wait(121)
    await room.wait(16)
    assert not room.on()
    await room.set(PIR, "on")
    assert room.on()

    # Eine andere Taste wechselt die Einstellung, statt sie zurückzunehmen
    assert await press() is False
    assert await press("taste 2", brightness=50, again="off") is False
    assert room.pct() == 50
    assert await press("taste 2", again="off") is True
    assert not room.on() and room.status == "manual_off"

    # In der App ausgeschaltet: der Druck stellt erst einmal das Licht ein
    ctl.set_enabled(False)
    assert await press() is False and room.pct() == 100
    # Doppelklick "Zurück zur Automatik" beendet die Pause ebenfalls
    ctl.handle_command(Command.RESUME)
    assert ctl.enabled


async def test_preset_without_pause_and_after_restart(room):
    await room.setup(lights=(LAMP,))
    ctl = room.entry.runtime_data
    preset = {**PRESET, "pause": False, "brightness": 40}
    ctl._press_preset("t 1", preset)
    await room.hass.async_block_till_done()
    assert ctl.enabled and room.pct() == 40 and room.status == "manual_on"
    ctl._press_preset("t 1", preset)
    await room.hass.async_block_till_done()
    assert room.status == "auto"
    # Nur die Automatik umschalten
    keep = {**PRESET, "light": "keep"}
    ctl._press_preset("t 2", keep)
    assert not ctl.enabled and room.on()
    ctl._presets.clear()  # Wie nach einem Neustart
    ctl._press_preset("t 2", keep)
    assert ctl.enabled


async def test_automatic_switch_and_number(room):
    await room.setup()
    switch = next(
        s.entity_id
        for s in room.hass.states.async_all("switch")
        if "flur" in s.entity_id
    )
    call = room.hass.services.async_call
    await call("switch", "turn_off", {"entity_id": switch}, blocking=True)
    await room.set(PIR, "on")
    assert not room.on()
    await call("switch", "turn_on", {"entity_id": switch}, blocking=True)
    await room.hass.async_block_till_done()
    assert room.on()
    number = room.hass.states.async_all("number")[0].entity_id
    await call("number", "set_value", {"entity_id": number, "value": 10}, blocking=True)
    await room.set(PIR, "off")
    await room.wait(500)
    assert room.status == "auto"


@pytest.mark.parametrize(
    ("before", "lit", "after"),
    [
        ("auto", "on", "auto"),
        ("manual_on", "on", "manual_on"),
        ("manual_off", "off", "manual_off"),
    ],
)
async def test_restart_keeps_state(room, before, lit, after):
    mock_restore_cache(room.hass, [State("sensor.licht_flur_status", before)])
    room.lamp(LAMP, lit)
    await room.setup()
    assert room.status == after


async def test_lamp_outage(room):
    await room.setup(lights=(LAMP,))
    await room.set(PIR, "on")
    await room.wait(10)
    await room.set(LAMP, "unavailable")
    room.lamp(LAMP, "on")
    await room.hass.async_block_till_done()
    assert room.status == "auto"


async def test_unload(room):
    await room.setup()
    assert await room.hass.config_entries.async_unload(room.entry.entry_id)
    await room.set(PIR, "on")
    assert not room.on()


@pytest.mark.parametrize(
    ("action", "expected"),
    [
        ("on", Command.ON),
        ("off", Command.OFF),
        ("toggle", Command.TOGGLE),
        ("single", Command.TOGGLE),
        ("1_single", Command.ON),
        ("2_single", Command.OFF),
        ("3_single", Command.BRIGHTER),
        ("4_single", Command.DARKER),
        ("5_single", None),
        ("3_hold", None),
        ("2_multi_press_1", Command.OFF),
        ("2_multi_press_2", Command.RESUME),
        ("single_left", Command.TOGGLE),
        ("2_double", Command.RESUME),
        ("brightness_move_up", Command.BRIGHTER),
        ("brightness_step_down", Command.DARKER),
        ("brightness_stop", None),
        ("on_press", Command.ON),
        ("on_press_release", None),
        ("up_hold", None),
        ("arrow_left_click", None),
        ("recall_1", None),
        ("multi_press_1", Command.TOGGLE),
        ("multi_press_2", Command.RESUME),
        ("multi_press_3", None),
        ("initial_press", None),
        ("short_release", Command.TOGGLE),
        ("long_release", None),
        ("", None),
    ],
)
def test_parse_action(action, expected):
    assert parse_action(action) is expected

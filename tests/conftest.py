"""Testumgebung: ein Raum mit simulierten Lampen."""

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import Context, callback
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

import custom_components.lichtsteuerung  # noqa: F401

LAMP, STRIP = "light.decke", "light.streifen"
PIR, PIR2, HOLD = "binary_sensor.pir", "binary_sensor.pir2", "binary_sensor.halter"


@pytest.fixture(autouse=True)
def _custom(enable_custom_integrations):
    """Eigene Integrationen zulassen."""


@pytest.fixture
def expected_lingering_timers():
    """Sonne und MQTT aus Home Assistant lassen eigene Timer offen."""
    return True


class Room:
    """Bedient den Testraum."""

    def __init__(self, hass, freezer):
        self.hass, self.freezer = hass, freezer
        self.calls = []
        self.dead = set()
        self.entry = None
        for service in ("turn_on", "turn_off"):
            hass.services.async_register("light", service, self._service)

    @callback
    def _service(self, call):
        self.calls.append((call.service, dict(call.data)))
        for light in call.data["entity_id"]:
            if light in self.dead:
                continue
            # Wie Zigbee2MQTT: die Rückmeldung trägt nicht unseren Context
            if call.service == "turn_on":
                pct = call.data.get("brightness_pct", 100)
                self.lamp(light, "on", round(pct * 2.55))
            else:
                self.lamp(light, "off")

    def lamp(self, light, state, brightness=255, user=None):
        attrs = {"brightness": brightness} if state == "on" else {}
        self.hass.states.async_set(light, state, attrs, context=Context(user_id=user))

    async def setup(self, segments=(), lights=(LAMP, STRIP), motion=(PIR,), **options):
        for light in lights:
            if not self.hass.states.get(light):
                self.lamp(light, "off")
        for sensor in (*motion, *options.get("hold_sensors", ())):
            if not self.hass.states.get(sensor):
                self.hass.states.async_set(sensor, "off")
        self.entry = MockConfigEntry(
            domain="lichtsteuerung",
            title="Flur",
            options={
                "lights": list(lights),
                "motion": list(motion),
                "only_dark": False,
                **options,
            },
            subentries_data=[
                {
                    "data": data,
                    "subentry_type": "zeitabschnitt",
                    "title": name,
                    "unique_id": None,
                }
                for name, data in segments
            ],
        )
        self.entry.add_to_hass(self.hass)
        assert await self.hass.config_entries.async_setup(self.entry.entry_id)
        await self.hass.async_block_till_done()
        return self

    async def set(self, entity, state, **attrs):
        self.hass.states.async_set(entity, state, attrs)
        await self.hass.async_block_till_done()

    async def wait(self, seconds):
        self.freezer.tick(seconds)
        async_fire_time_changed(self.hass, dt_util.utcnow())
        await self.hass.async_block_till_done()

    def on(self, light=LAMP):
        return self.hass.states.get(light).state == "on"

    def pct(self, light=LAMP):
        return round(self.hass.states.get(light).attributes["brightness"] / 2.55)

    @property
    def status(self):
        return self.hass.states.get("sensor.licht_flur_status").state


@pytest.fixture
async def room(hass, freezer):
    """Raum an einem Mittwoch um 12 Uhr Berliner Zeit."""
    await hass.config.async_update(
        time_zone="Europe/Berlin", latitude=52.5, longitude=13.4
    )
    freezer.move_to("2026-12-16 11:00:00+00:00")
    room = Room(hass, freezer)
    yield room
    if room.entry and room.entry.state is ConfigEntryState.LOADED:
        controller = room.entry.runtime_data
        assert await hass.config_entries.async_unload(room.entry.entry_id)
        assert not any(
            (
                controller._timer,
                controller._grace_timer,
                controller._confirm_timer,
                controller._schedule_timer,
                controller._unsubs,
            )
        )

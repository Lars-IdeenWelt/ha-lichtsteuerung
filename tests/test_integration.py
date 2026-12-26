"""Einrichtung über die Oberfläche und echte MQTT-/event-Taster."""

import json

from homeassistant.config_entries import SOURCE_USER
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_mqtt_message,
)

from .conftest import LAMP, PIR, STRIP

DOMAIN = "lichtsteuerung"


async def test_flows(room):
    hass = room.hass
    for light in (LAMP, STRIP):
        room.lamp(light, "off")
    flow = hass.config_entries.flow
    result = await flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await flow.async_configure(
        result["flow_id"], {"name": "Flur", "lights": []}
    )
    assert result["errors"] == {"lights": "no_lights"}
    result = await flow.async_configure(
        result["flow_id"], {"name": "Flur", "lights": [LAMP, STRIP], "motion": [PIR]}
    )
    assert result["step_id"] == "behaviour"
    result = await flow.async_configure(result["flow_id"], {})
    await hass.async_block_till_done()
    entry = result["result"]
    assert [s.name for s in entry.runtime_data.segments] == ["Tag", "Abend", "Nacht"]

    # Zeitabschnitt hinzufügen
    sub = hass.config_entries.subentries
    result = await sub.async_init(
        (entry.entry_id, "zeitabschnitt"), context={"source": SOURCE_USER}
    )
    result = await sub.async_configure(
        result["flow_id"],
        {"name": "Kino", "time": "20:00:00", "mode": "hold", "lights": [STRIP]},
    )
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    assert "Kino" in [s.name for s in entry.runtime_data.segments]

    # ... und ändern
    sub_id = next(k for k, v in entry.subentries.items() if v.title == "Kino")
    result = await sub.async_init(
        (entry.entry_id, "zeitabschnitt"),
        context={"source": "reconfigure", "subentry_id": sub_id},
    )
    result = await sub.async_configure(
        result["flow_id"], {"name": "Film", "time": "20:15:00"}
    )
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert "Film" in [s.name for s in entry.runtime_data.segments]

    # Optionales Feld lässt sich wieder leeren
    options = hass.config_entries.options
    result = await options.async_init(entry.entry_id)
    result = await options.async_configure(result["flow_id"], {"lights": [LAMP]})
    result = await options.async_configure(result["flow_id"], {"warn_seconds": 0})
    await hass.async_block_till_done()
    assert entry.runtime_data.lights == [LAMP]
    assert not entry.runtime_data.has_sensors


async def test_zigbee2mqtt_remote(room, mqtt_mock):
    hass = room.hass
    async_fire_mqtt_message(
        hass,
        "homeassistant/sensor/0x01/battery/config",
        json.dumps(
            {
                "unique_id": "0x01_battery",
                "state_topic": "zigbee2mqtt/Taster Flur",
                "value_template": "{{ value_json.battery }}",
                "device": {
                    "identifiers": ["zigbee2mqtt_0x01"],
                    "name": "Taster Flur",
                },
            }
        ),
    )
    await hass.async_block_till_done()
    device = next(
        d
        for d in dr.async_get(hass).devices
        if ("mqtt", "zigbee2mqtt_0x01") in d.identifiers
    )
    await room.setup(switches=[device.id])

    async def press(payload, retain=False):
        async_fire_mqtt_message(
            hass, "zigbee2mqtt/Taster Flur", json.dumps(payload), retain=retain
        )
        await hass.async_block_till_done()

    await press({"action": "on"}, retain=True)
    await press({"battery": 90})
    await press({"action": ""})
    assert not room.on()
    await press({"action": "on", "battery": 90})
    assert room.on() and room.status == "manual_on"
    await press({"action": "off"})
    assert not room.on() and room.status == "manual_off"


async def test_matter_event_button(room):
    hass = room.hass
    other = MockConfigEntry(domain="matter")
    other.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=other.entry_id, identifiers={("matter", "1")}, name="Matter"
    )
    entity = er.async_get(hass).async_get_or_create(
        "event", "matter", "1", device_id=device.id, config_entry=other
    )
    await room.set(entity.entity_id, "unknown")
    await room.setup(switches=[device.id])
    await room.set(entity.entity_id, "2026-01-01T10:00:00", event_type="multi_press_1")
    assert room.on()
    await room.set(entity.entity_id, "unavailable")
    await room.set(entity.entity_id, "2026-01-01T10:00:00", event_type="multi_press_1")
    assert room.on()
    await room.set(entity.entity_id, "2026-01-01T10:00:09", event_type="multi_press_1")
    assert not room.on()

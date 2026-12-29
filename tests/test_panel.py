"""Seite in der Seitenleiste: Schnittstelle und Tastenbelegung."""

import json

import pytest
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import async_fire_mqtt_message

from custom_components.lichtsteuerung.buttons import Command

from .conftest import LAMP, PIR, STRIP

SEGMENT = {
    "days": ["mon", "sun"],
    "start_type": "time",
    "time": "06:30",
    "offset": 0,
    "mode": "motion",
    "brightness": 80,
}


@pytest.fixture
async def ws(room, hass_ws_client):
    assert await async_setup_component(room.hass, "lichtsteuerung", {})
    client = await hass_ws_client(room.hass)

    async def call(kind, **data):
        await client.send_json_auto_id({"type": f"lichtsteuerung/{kind}", **data})
        while (msg := await client.receive_json())["type"] != "result":
            pass
        await room.hass.async_block_till_done()
        return msg

    call.client = client
    return call


async def test_panel_file_is_served(room, hass_client):
    await room.setup()
    panel = room.hass.data["frontend_panels"]["lichtsteuerung"]
    url = panel.config["_panel_custom"]["module_url"]
    response = await (await hass_client()).get(url)
    assert response.status == 200
    assert "lichtsteuerung-panel" in await response.text()


async def test_subscribe_and_commands(room, ws):
    await room.setup([("Tag", {"time": "07:00:00"})])
    await ws.client.send_json_auto_id({"type": "lichtsteuerung/subscribe"})
    assert (await ws.client.receive_json())["success"]
    data = (await ws.client.receive_json())["event"]["rooms"][0]
    assert data["title"] == "Flur" and data["mode"] == "off"
    (segment,) = data["segments"]
    assert (segment["from"], segment["to"]) == ("07:00", "07:00")
    await room.set(PIR, "on")
    modes = []
    while "auto" not in modes:
        modes.append((await ws.client.receive_json())["event"]["rooms"][0]["mode"])
    entry_id = room.entry.entry_id
    assert (await ws("command", entry_id=entry_id, command="off"))["success"]
    assert not room.on() and room.status == "manual_off"
    assert (await ws("command", command="on"))["success"]
    assert room.on()
    assert (await ws("settings", entry_id=entry_id, delay=7))["success"]
    assert room.hass.states.get("number.licht_flur_nachlaufzeit").state == "7.0"
    assert not (await ws("settings", entry_id=entry_id, delay=0))["success"]
    assert (await ws("settings", entry_id=entry_id, delay=5 / 60))["success"]
    assert room.entry.runtime_data.delay_minutes * 60 == 5
    assert not (await ws("command", entry_id="weg", command="on"))["success"]


async def test_segment_editing(room, ws):
    await room.setup()
    entry_id = room.entry.entry_id
    msg = await ws("segment/save", entry_id=entry_id, name=" Früh ", data=SEGMENT)
    assert msg["success"]
    segment = room.entry.runtime_data.segments[0]
    assert (segment.name, segment.time) == ("Früh", "06:30:00")
    for bad in ({"days": []}, {"time": "25:00"}, {"brightness": 0}, {"mode": "x"}):
        msg = await ws(
            "segment/save", entry_id=entry_id, name="X", data={**SEGMENT, **bad}
        )
        assert not msg["success"], bad
    msg = await ws(
        "segment/save",
        entry_id=entry_id,
        segment_id=segment.segment_id,
        name="Spät",
        data={**SEGMENT, "start_type": "sunset", "lights": [STRIP]},
    )
    assert msg["success"]
    assert [s.name for s in room.entry.runtime_data.segments] == ["Spät"]
    await ws("segment/delete", entry_id=entry_id, segment_id=segment.segment_id)
    assert not room.entry.runtime_data.segments


async def test_room_stays_visible_after_save(room, hass_ws_client):
    """Nach dem Neuladen kommt der Raum mit dem neuen Plan auf der Seite an."""
    assert await async_setup_component(room.hass, "lichtsteuerung", {})
    await room.setup()
    client = await hass_ws_client(room.hass)
    await client.send_json({"id": 1, "type": "lichtsteuerung/subscribe"})
    await client.send_json(
        {
            "id": 2,
            "type": "lichtsteuerung/segment/save",
            "entry_id": room.entry.entry_id,
            "name": "Neu",
            "data": SEGMENT,
        }
    )
    names = []
    while names != ["Neu"]:
        msg = await client.receive_json(timeout=5)
        if msg["type"] == "event":
            (shown,) = msg["event"]["rooms"]
            names = [segment["name"] for segment in shown["segments"]]


async def test_segment_color(room, ws):
    """Ein Zeitabschnitt kann eine Farbe vorgeben."""
    await room.setup()
    data = {**SEGMENT, "days": ["wed"], "color": [255, 0, 40], "kelvin": 2700}
    msg = await ws("segment/save", entry_id=room.entry.entry_id, name="Kino", data=data)
    assert msg["success"], msg
    room.calls.clear()
    await room.set(PIR, "on")
    service, call = room.calls[0]
    assert service == "turn_on" and call["rgb_color"] == [255, 0, 40]
    assert "color_temp_kelvin" not in call
    data["color"] = [300, 0, 0]
    msg = await ws("segment/save", entry_id=room.entry.entry_id, name="Kino", data=data)
    assert not msg["success"]


async def test_copy_plan(room, ws):
    await room.setup([("Alt", {"time": "01:00:00"}), ("Alt2", {"time": "02:00:00"})])
    target = room.entry
    await room.setup([("A", {"time": "07:00:00", "lights": [LAMP]}), ("B", {})])
    source = room.entry
    msg = await ws("segment/copy", entry_id=source.entry_id, targets=[target.entry_id])
    assert msg["success"]
    segments = target.runtime_data.segments
    assert [s.name for s in segments] == ["A", "B"] and segments[0].lights == ()
    assert len(source.runtime_data.segments) == 2


async def test_non_admin_cannot_edit(room, hass_ws_client, hass_read_only_access_token):
    await room.setup()
    client = await hass_ws_client(room.hass, hass_read_only_access_token)
    await client.send_json_auto_id(
        {
            "type": "lichtsteuerung/segment/save",
            "entry_id": room.entry.entry_id,
            "name": "X",
            "data": SEGMENT,
        }
    )
    assert (await client.receive_json())["error"]["code"] == "unauthorized"


async def test_four_button_switch(room, mqtt_mock, ws):
    hass = room.hass
    assert await async_setup_component(hass, "sensor", {})
    async_fire_mqtt_message(
        hass,
        "homeassistant/sensor/0x04/battery/config",
        json.dumps(
            {
                "unique_id": "0x04_battery",
                "state_topic": "zigbee2mqtt/Vierfach",
                "device": {"identifiers": ["zigbee2mqtt_0x04"], "name": "Vierfach"},
            }
        ),
    )
    await hass.async_block_till_done()
    device = next(
        d
        for d in dr.async_get(hass).devices
        if ("mqtt", "zigbee2mqtt_0x04") in d.identifiers
    )
    await room.setup(switches=[device.id])
    entry = room.entry

    async def press(action):
        async_fire_mqtt_message(
            hass, "zigbee2mqtt/Vierfach", json.dumps({"action": action})
        )
        await hass.async_block_till_done()

    await press("1_single")
    assert room.on(LAMP) and room.on(STRIP)
    await press("4_single")
    assert room.pct() == 85
    await press("2_single")
    assert not room.on()
    await press("4_hold")
    assert not room.on()

    async def assign(action, command):
        return await ws(
            "button",
            entry_id=entry.entry_id,
            device_id=device.id,
            action=action,
            command=command,
        )

    assert (await assign("4_hold", "full"))["success"]
    assert (await assign("2_single", f"light:{STRIP}"))["success"]
    assert not (await assign("2_single", "light:light.fremd"))["success"]
    assert not (await assign("2_single", "quatsch"))["success"]
    preset = {"light": "on", "brightness": 35, "pause": True, "again": "auto"}
    assert not (await assign("5_single", {**preset, "brightness": 0}))["success"]
    assert (await assign("5_single", preset))["success"]
    await press("5_single")
    assert room.pct() == 35 and not entry.runtime_data.enabled
    await press("5_single")
    assert entry.runtime_data.enabled and room.pct() == 100
    entry.runtime_data.handle_command(Command.OFF)
    await hass.async_block_till_done()
    await press("4_hold")
    assert room.on(LAMP) and room.on(STRIP)
    await press("2_single")
    assert room.on(LAMP) and not room.on(STRIP) and room.status == "manual_on"

    # Einstellungen ändern darf die Belegung nicht löschen
    options = hass.config_entries.options
    result = await options.async_init(entry.entry_id)
    result = await options.async_configure(
        result["flow_id"], {"lights": [LAMP, STRIP], "switches": [device.id]}
    )
    await options.async_configure(result["flow_id"], {})
    await hass.async_block_till_done()
    assert entry.runtime_data.button_command(device.id, "4_hold") == "full"
    assert (await assign("3_double", "all_off"))["success"]
    await press("3_double")
    assert not room.on()


async def test_outside_and_gap(room, ws):
    """Außerhalb der Einträge gilt die übrige Zeit."""
    await room.setup()
    entry_id = room.entry.entry_id
    data = {**SEGMENT, "days": ["wed"], "end_type": "time", "end_time": "07:00"}
    assert (await ws("segment/save", entry_id=entry_id, name="A", data=data))["success"]
    assert room.entry.runtime_data.segment is None
    assert (await ws("outside", entry_id=entry_id, value="off"))["success"]
    await room.set(PIR, "on")
    assert not room.on()
    assert (await ws("outside", entry_id=entry_id, value="motion"))["success"]
    await room.set(PIR, "off")
    await room.set(PIR, "on")
    assert room.pct() == 100


async def test_swap_white(room, ws):
    """Vertauschte Lampen bekommen den gespiegelten Weißton, andere nicht."""
    plan = ("Abend", {"time": "00:00:00", "kelvin": 2700})
    await room.setup([plan])
    entry_id = room.entry.entry_id
    msg = await ws("swap_white", entry_id=entry_id, light=LAMP, value=True)
    assert msg["success"]
    room.calls.clear()
    await room.set(PIR, "on")
    sent = {
        light: data["color_temp_kelvin"]
        for _, data in room.calls
        for light in data["entity_id"]
    }
    assert sent == {LAMP: 3528, STRIP: 2700}
    assert room.on(LAMP) and room.on(STRIP) and room.status == "auto"
    await ws("swap_white", entry_id=entry_id, light=LAMP, value=False)
    assert room.entry.options["swap_white"] == []

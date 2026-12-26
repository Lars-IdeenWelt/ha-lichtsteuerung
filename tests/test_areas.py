"""Räume und Geräte aus den Bereichen von Home Assistant."""

from unittest.mock import patch

import pytest
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.lichtsteuerung.areas import assign, scan

DOMAIN = "lichtsteuerung"


class Home:
    """Kleine Wohnung mit Bereichen."""

    def __init__(self, hass):
        self.hass = hass
        self.entry = MockConfigEntry(domain="mqtt")
        self.entry.add_to_hass(hass)
        self.flur = ar.async_get(hass).async_create("Flur").id
        self.bad = ar.async_get(hass).async_create("Bad").id
        ar.async_get(hass).async_create("Keller")

    def device(self, name, area, entities, **kwargs):
        devices = dr.async_get(self.hass)
        device = devices.async_get_or_create(
            config_entry_id=self.entry.entry_id,
            identifiers={("mqtt", f"zigbee2mqtt_{name}")},
            name=name,
            **kwargs,
        )
        devices.async_update_device(device.id, area_id=area)
        for domain, device_class in entities:
            er.async_get(self.hass).async_get_or_create(
                domain,
                "mqtt",
                f"{name}_{domain}_{device_class}",
                suggested_object_id=f"{name}_{device_class or domain}",
                device_id=device.id,
                original_device_class=device_class,
                config_entry=self.entry,
            )
        return device.id


@pytest.fixture
def home(room):
    home = Home(room.hass)
    home.device("decke", home.flur, [("light", None), ("sensor", None)])
    home.device("gruppe", home.flur, [("light", None)], model="Group")
    home.device(
        "melder",
        home.flur,
        [
            ("binary_sensor", "occupancy"),
            ("sensor", "illuminance"),
            ("sensor", "battery"),
        ],
    )
    home.taster = home.device(
        "taster", home.flur, [("sensor", "battery"), ("sensor", None)]
    )
    home.device("klima", home.flur, [("sensor", "battery"), ("sensor", "temperature")])
    home.device("tuer", home.flur, [("sensor", "battery"), ("binary_sensor", "door")])
    home.device("spiegel", home.bad, [("light", None)])
    home.device("lose", None, [("light", None)])
    # Ohne Broker würde die Integration auf MQTT warten
    with patch(
        "homeassistant.components.mqtt.async_wait_for_mqtt_client", return_value=False
    ):
        yield home


async def test_scan(home):
    found = scan(home.hass)
    flur = found[home.flur]
    assert flur.lights == ["light.decke_light"]
    assert flur.motion == ["binary_sensor.melder_occupancy"]
    assert flur.lux == ["sensor.melder_illuminance"]
    assert flur.switches == [home.taster]
    assert found[None].lights == ["light.lose_light"]


async def test_flow_over_http_with_unusual_devices(home, hass_client):
    """Die Einrichtung öffnet sich auch mit ungewöhnlichen Geräten."""
    hass = home.hass
    devices = dr.async_get(hass)
    for number, identifiers in enumerate(
        ({("alt", "bus", "7")}, {("allein",)}, {("zahl", 5)}, set())
    ):
        device = devices.async_get_or_create(
            config_entry_id=home.entry.entry_id,
            identifiers=identifiers,
            connections={("mac", f"00:00:00:00:00:0{number}")},
        )
        er.async_get(hass).async_get_or_create(
            "sensor",
            "alt",
            f"x{number}",
            device_id=device.id,
            original_device_class="battery",
            config_entry=home.entry,
        )
    assert await async_setup_component(hass, DOMAIN, {})
    client = await hass_client()
    url = "/api/config/config_entries/flow"
    response = await client.post(url, json={"handler": DOMAIN})
    assert response.status == 200, await response.text()
    flow = await response.json()
    assert flow["type"] == "menu"
    for step in ("areas", "manual"):
        if step == "manual":
            flow = await (await client.post(url, json={"handler": DOMAIN})).json()
        response = await client.post(
            f"{url}/{flow['flow_id']}", json={"next_step_id": step}
        )
        assert response.status == 200, await response.text()
        assert (await response.json())["step_id"] == step


async def test_flow_creates_all_areas(home):
    flow = home.hass.config_entries.flow
    result = await flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] == "menu"
    result = await flow.async_configure(result["flow_id"], {"next_step_id": "areas"})
    result = await flow.async_configure(result["flow_id"], {})
    await home.hass.async_block_till_done()
    entries = home.hass.config_entries.async_entries(DOMAIN)
    assert {e.title for e in entries} == {"Flur", "Bad"}
    result = await flow.async_init(DOMAIN, context={"source": "user"})
    assert result["step_id"] == "manual"


async def test_panel_setup_follow_and_exclude(home, room, hass_ws_client):
    hass = home.hass
    assert await async_setup_component(hass, DOMAIN, {})
    client = await hass_ws_client(hass)

    async def call(kind, **data):
        await client.send_json_auto_id({"type": f"{DOMAIN}/{kind}", **data})
        msg = await client.receive_json()
        assert msg["success"], msg
        await hass.async_block_till_done()
        return msg["result"]

    result = await call("areas")
    assert [(a["name"], a["lights"], a["used"]) for a in result["areas"]] == [
        ("Bad", 1, False),
        ("Flur", 1, False),
        ("Keller", 0, False),
    ]
    assert result["loose_lights"] == ["light.lose_light"]
    await call("areas/setup", area_ids=[home.flur])
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    room.entry = entry
    assert entry.title == "Flur" and len(entry.runtime_data.segments) == 3
    assert entry.runtime_data.switches == [home.taster]
    assert (await call("areas"))["areas"][1]["used"]

    # Neue Lampe im Bereich wird übernommen
    home.device("neu", home.flur, [("light", None)])
    await room.wait(3)
    assert entry.runtime_data.lights == ["light.decke_light", "light.neu_light"]

    await call("exclude", entry_id=entry.entry_id, exclude=["light.neu_light"])
    assert entry.runtime_data.lights == ["light.decke_light"]

    ar.async_get(hass).async_update(home.flur, name="Diele")
    await room.wait(3)
    assert entry.title == "Diele"

    # Die Abwahl übersteht eine Änderung der Einstellungen
    options = hass.config_entries.options
    result = await options.async_init(entry.entry_id)
    result = await options.async_configure(
        result["flow_id"], {"area_id": home.flur, "lights": ["switch.lampe"]}
    )
    await options.async_configure(result["flow_id"], {})
    await hass.async_block_till_done()
    assert entry.runtime_data.lights == ["switch.lampe", "light.decke_light"]


async def test_child_device_inherits_area(home):
    """Lampen an Untergeräten gehören zum Bereich des Hauptgeräts."""
    devices = dr.async_get(home.hass)
    parent = home.device("leiste", home.bad, [])
    child = devices.async_get_or_create_child(
        config_entry_id=home.entry.entry_id,
        identifiers={("mqtt", "zigbee2mqtt_leiste_1")},
        name="Leiste 1",
        parent_device_id=parent,
    )
    er.async_get(home.hass).async_get_or_create(
        "light", "mqtt", "leiste_1", device_id=child.id, config_entry=home.entry
    )
    found = scan(home.hass)
    assert len(found[home.bad].lights) == 2
    assert found[None].lights == ["light.lose_light"]
    item = next(x for x in found[home.bad].lights if "spiegel" not in x)
    assign(home.hass, item, home.flur)
    assert item in scan(home.hass)[home.flur].lights


async def test_multi_gang_device_splits(home):
    """Zwei benannte Lampen eines Geräts können in verschiedene Räume."""
    entities = er.async_get(home.hass)
    device = home.device("doppel", home.bad, [])
    for name in ("links", "rechts"):
        entities.async_get_or_create(
            "light",
            "mqtt",
            f"doppel_{name}",
            suggested_object_id=f"doppel_{name}",
            device_id=device,
            original_name=name,
            has_entity_name=True,
            config_entry=home.entry,
        )
    assign(home.hass, "light.doppel_links", home.flur)
    found = scan(home.hass)
    assert "light.doppel_links" in found[home.flur].lights
    assert "light.doppel_rechts" in found[home.bad].lights


async def test_create_area_and_assign(home, room, hass_ws_client):
    hass = home.hass
    home.device("dose", None, [("switch", None)])
    assert await async_setup_component(hass, DOMAIN, {})
    client = await hass_ws_client(hass)

    async def call(kind, **data):
        await client.send_json_auto_id({"type": f"{DOMAIN}/{kind}", **data})
        msg = await client.receive_json()
        await hass.async_block_till_done()
        return msg

    items = (await call("devices"))["result"]["items"]
    kinds = {i["id"]: (i["kind"], i["area_id"]) for i in items}
    assert kinds["light.lose_light"] == ("light", None)
    assert kinds[home.taster] == ("remote", home.flur)
    assert kinds["switch.dose_switch"] == ("relay", None)

    chosen = ["light.lose_light", home.taster, "switch.dose_switch"]
    msg = await call("areas/create", name="Hobbyraum", items=chosen)
    assert msg["success"], msg
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    room.entry = entry
    ctl = entry.runtime_data
    assert entry.title == "Hobbyraum"
    assert sorted(ctl.lights) == ["light.lose_light", "switch.dose_switch"]
    assert ctl.switches == [home.taster]
    assert not scan(hass)[home.flur].switches
    msg = await call("areas/create", name="hobbyraum", items=chosen)
    assert not msg["success"] and "gibt es schon" in msg["error"]["message"]

    # Weitere Lampe zuordnen, Steckdose wieder herausnehmen
    area_id = entry.options["area_id"]
    assert (await call("assign", items={"light.spiegel_light": area_id}))["success"]
    await room.wait(3)
    msg = await call("exclude", entry_id=entry.entry_id, exclude=[], extra_lights=[])
    assert msg["success"]
    assert entry.runtime_data.lights == ["light.lose_light", "light.spiegel_light"]
    assert not (await call("assign", items={"light.spiegel_light": "weg"}))["success"]


async def test_delete_room(home, room, hass_ws_client):
    """Der Bereich bleibt, außer er soll ausdrücklich mit weg."""
    hass, areas = home.hass, ar.async_get(home.hass)
    assert await async_setup_component(hass, DOMAIN, {})
    client = await hass_ws_client(hass)

    async def call(kind, **data):
        await client.send_json_auto_id({"type": f"{DOMAIN}/{kind}", **data})
        msg = await client.receive_json()
        await hass.async_block_till_done()
        return msg

    for delete_area in (False, True):
        assert (await call("areas/setup", area_ids=[home.flur]))["success"]
        (entry,) = hass.config_entries.async_entries(DOMAIN)
        room.entry = entry
        lights = entry.runtime_data.lights
        msg = await call(
            "room/delete", entry_id=entry.entry_id, delete_area=delete_area
        )
        assert msg["success"], msg
        assert not hass.config_entries.async_entries(DOMAIN)
        assert (areas.async_get_area(home.flur) is None) is delete_area
        assert all(er.async_get(hass).async_get(light) for light in lights)
    assert not (await call("room/delete", entry_id="weg"))["success"]


async def test_existing_room_is_linked(home, room, hass_ws_client):
    assert await async_setup_component(home.hass, DOMAIN, {})
    await room.setup([("Mein Plan", {"time": "07:00:00"})])
    client = await hass_ws_client(home.hass)
    await client.send_json_auto_id(
        {"type": f"{DOMAIN}/areas/setup", "area_ids": [home.flur]}
    )
    assert (await client.receive_json())["success"]
    await home.hass.async_block_till_done()
    (entry,) = home.hass.config_entries.async_entries(DOMAIN)
    assert entry.options["area_id"] == home.flur
    assert "light.decke_light" in entry.runtime_data.lights
    assert [s.name for s in entry.runtime_data.segments] == ["Mein Plan"]

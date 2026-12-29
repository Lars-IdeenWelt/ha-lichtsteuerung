"""Schnittstelle zwischen Seite und Integration."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import (
    SOURCE_SYSTEM,
    ConfigEntry,
    ConfigEntryState,
    ConfigSubentry,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.util import dt as dt_util

from .areas import assign, found_in_area, scan
from .buttons import LIGHT_PREFIX, Command
from .const import (
    CONF_AREA,
    CONF_BRIGHTNESS,
    CONF_BUTTONS,
    CONF_COLOR,
    CONF_DAYS,
    CONF_DELAY,
    CONF_END_OFFSET,
    CONF_END_TIME,
    CONF_END_TYPE,
    CONF_EXCLUDE,
    CONF_KELVIN,
    CONF_LIGHTS,
    CONF_MODE,
    CONF_OFFSET,
    CONF_OUTSIDE,
    CONF_START_TYPE,
    CONF_SWAP_WHITE,
    CONF_TIME,
    DOMAIN,
    MIN_DELAY_MINUTES,
    SIGNAL_UPDATED,
    START_TYPES,
    SUBENTRY_SEGMENT,
    WEEKDAYS,
    SegmentMode,
)
from .controller import RoomController
from .schedule import moment

_DELAY_RANGE = vol.Range(MIN_DELAY_MINUTES, 120)


def _time(value: Any) -> str:
    return cv.time(value).isoformat()


SEGMENT_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_DAYS): vol.All([vol.In(WEEKDAYS)], vol.Length(min=1)),
        vol.Required(CONF_START_TYPE): vol.In(START_TYPES),
        vol.Required(CONF_TIME): _time,
        vol.Required(CONF_OFFSET): vol.All(vol.Coerce(int), vol.Range(-240, 240)),
        vol.Optional(CONF_END_TYPE): vol.In(START_TYPES),
        vol.Optional(CONF_END_TIME): _time,
        vol.Optional(CONF_END_OFFSET): vol.All(vol.Coerce(int), vol.Range(-240, 240)),
        vol.Required(CONF_MODE): vol.In([mode.value for mode in SegmentMode]),
        vol.Required(CONF_BRIGHTNESS): vol.All(vol.Coerce(int), vol.Range(1, 100)),
        vol.Optional(CONF_KELVIN): vol.All(vol.Coerce(int), vol.Range(1800, 6500)),
        vol.Optional(CONF_COLOR): vol.All(
            [vol.All(vol.Coerce(int), vol.Range(0, 255))], vol.Length(3, 3)
        ),
        vol.Optional(CONF_LIGHTS): [cv.entity_id],
        vol.Optional(CONF_DELAY): vol.All(vol.Coerce(float), _DELAY_RANGE),
    }
)
# Eigene Einstellung einer Taste
PRESET_SCHEMA = vol.Schema(
    {
        vol.Required("light"): vol.In(["on", "off", "keep"]),
        vol.Required("pause"): bool,
        vol.Required("again"): vol.In(["auto", "off", "repeat"]),
        vol.Required(CONF_BRIGHTNESS): vol.All(vol.Coerce(int), vol.Range(1, 100)),
        vol.Optional(CONF_KELVIN): vol.All(vol.Coerce(int), vol.Range(1800, 6500)),
        vol.Optional(CONF_COLOR): vol.All(
            [vol.All(vol.Coerce(int), vol.Range(0, 255))], vol.Length(3, 3)
        ),
        vol.Optional(CONF_LIGHTS): [cv.entity_id],
    }
)
_NAME = vol.All(str, vol.Strip, vol.Length(min=1, max=50))


@callback
def async_register_commands(hass: HomeAssistant) -> None:
    """Befehle anmelden."""
    for command in (
        ws_subscribe,
        ws_command,
        ws_settings,
        ws_save,
        ws_delete,
        ws_copy,
        ws_button,
        ws_areas,
        ws_setup,
        ws_exclude,
        ws_devices,
        ws_assign,
        ws_create_area,
        ws_outside,
        ws_swap_white,
        ws_remove,
    ):
        websocket_api.async_register_command(hass, command)


def _switches(hass: HomeAssistant, ctl: RoomController) -> list[dict[str, Any]]:
    registry = dr.async_get(hass)
    result = []
    for device_id in ctl.switches:
        if (device := registry.async_get(device_id)) is None:
            continue
        custom = ctl.button_map.get(device_id, {})
        actions = sorted({*ctl.seen.get(device_id, []), *custom})
        result.append(
            {
                "device_id": device_id,
                "name": device.name_by_user or device.name,
                "actions": [
                    {"action": a, "command": ctl.button_command(device_id, a)}
                    for a in actions
                ],
            }
        )
    return result


def _device_name(hass: HomeAssistant, device_id: str) -> str:
    device = dr.async_get(hass).async_get(device_id)
    return (device.name_by_user or device.name or "") if device else ""


def _found(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    found = found_in_area(hass, entry.options)
    return {
        "lights": found.lights,
        "motion": found.motion,
        "lux": found.lux,
        "switches": [
            {"device_id": x, "name": _device_name(hass, x)} for x in found.switches
        ],
    }


def _today(hass: HomeAssistant, data: Mapping[str, Any]) -> dict[str, str | None]:
    """Heutige Uhrzeiten eines Eintrags, auch für Sonnenauf- und -untergang."""
    today = dt_util.now().date()

    def text(
        kind: str, time: str, offset: str, default: str | None = None
    ) -> str | None:
        when = moment(
            hass,
            data.get(kind, default),
            data.get(time, "00:00:00"),
            int(data.get(offset, 0)),
            today,
        )
        return dt_util.as_local(when).strftime("%H:%M") if when else None

    return {
        "from": text(CONF_START_TYPE, CONF_TIME, CONF_OFFSET, "time"),
        "to": text(CONF_END_TYPE, CONF_END_TIME, CONF_END_OFFSET),
    }


def _room(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    ctl = entry.runtime_data
    following = ctl.next_segment
    return {
        "entry_id": entry.entry_id,
        "title": entry.title,
        "area_id": entry.options.get(CONF_AREA),
        "found": _found(hass, entry),
        "exclude": entry.options.get(CONF_EXCLUDE, []),
        "extra_lights": entry.options.get(CONF_LIGHTS, []),
        "mode": ctl.mode.value,
        "enabled": ctl.enabled,
        "timer_ends": ctl.timer_ends.isoformat() if ctl.timer_ends else None,
        "delay": ctl.delay_minutes if ctl.has_sensors else None,
        "lux_threshold": ctl.lux_threshold if ctl.lux_sensor else None,
        "lux_sensor": ctl.lux_sensor,
        "lights": ctl.lights,
        "motion": ctl.motion,
        "hold_sensors": ctl.hold,
        "switches": _switches(hass, ctl),
        "last_press": ctl.last_press,
        "segment_id": ctl.segment.segment_id if ctl.segment else None,
        "next": {
            "name": following.name if following else None,
            "start": ctl.next_start.isoformat(),
        }
        if ctl.next_start
        else None,
        "segments": [
            {
                "segment_id": sub.subentry_id,
                "name": sub.title,
                **sub.data,
                **_today(hass, sub.data),
            }
            for sub in entry.subentries.values()
            if sub.subentry_type == SUBENTRY_SEGMENT
        ],
        "swap_white": entry.options.get(CONF_SWAP_WHITE, []),
        "outside": entry.options.get(CONF_OUTSIDE, "motion"),
    }


def _loaded(hass: HomeAssistant) -> list[ConfigEntry]:
    """Alle Räume, die laufen, auch wenn ihr Laden noch nicht ganz beendet ist."""
    return [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED
        or (
            entry.state is ConfigEntryState.SETUP_IN_PROGRESS
            and (controller := getattr(entry, "runtime_data", None))
            and controller.started
        )
    ]


def _find(hass, connection, msg, key: str = "entry_id") -> ConfigEntry | None:
    """Geladenen Raum suchen, sonst Fehler melden."""
    entry = next((e for e in _loaded(hass) if e.entry_id == msg[key]), None)
    if entry is None:
        connection.send_error(
            msg["id"], websocket_api.ERR_NOT_FOUND, "Raum nicht gefunden"
        )
    return entry


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/subscribe"})
@callback
def ws_subscribe(hass, connection, msg) -> None:
    """Alle Räume jetzt und bei jeder Änderung senden."""

    @callback
    def send() -> None:
        rooms = sorted(
            (_room(hass, entry) for entry in _loaded(hass)),
            key=lambda room: room["title"].casefold(),
        )
        connection.send_message(
            websocket_api.event_message(msg["id"], {"rooms": rooms})
        )

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(
        hass, SIGNAL_UPDATED, send
    )
    connection.send_result(msg["id"])
    send()


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/command",
        vol.Optional("entry_id"): str,
        vol.Required("command"): vol.In([command.value for command in Command]),
    }
)
@callback
def ws_command(hass, connection, msg) -> None:
    """Raum bedienen, ohne entry_id alle Räume."""
    if "entry_id" in msg:
        if (entry := _find(hass, connection, msg)) is None:
            return
        entries = [entry]
    else:
        entries = _loaded(hass)
    for entry in entries:
        entry.runtime_data.handle_command(Command(msg["command"]))
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/settings",
        vol.Required("entry_id"): str,
        vol.Optional("enabled"): bool,
        vol.Optional("delay"): vol.All(vol.Coerce(float), _DELAY_RANGE),
        vol.Optional("lux_threshold"): vol.All(vol.Coerce(float), vol.Range(1, 5000)),
    }
)
@callback
def ws_settings(hass, connection, msg) -> None:
    """Automatik, Nachlaufzeit oder Schwelle ändern."""
    if (entry := _find(hass, connection, msg)) is None:
        return
    controller = entry.runtime_data
    if "enabled" in msg:
        controller.set_enabled(msg["enabled"])
    if "delay" in msg:
        controller.delay_minutes = msg["delay"]
    if "lux_threshold" in msg:
        controller.lux_threshold = msg["lux_threshold"]
    controller.settings_changed()
    connection.send_result(msg["id"])


def _subentry(name: str, data: dict[str, Any]) -> ConfigSubentry:
    return ConfigSubentry(
        data=MappingProxyType(data),
        subentry_type=SUBENTRY_SEGMENT,
        title=name,
        unique_id=None,
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/segment/save",
        vol.Required("entry_id"): str,
        vol.Optional("segment_id"): str,
        vol.Required("name"): _NAME,
        vol.Required("data"): SEGMENT_SCHEMA,
    }
)
@callback
def ws_save(hass, connection, msg) -> None:
    """Zeitabschnitt anlegen oder ändern."""
    if (entry := _find(hass, connection, msg)) is None:
        return
    if "segment_id" not in msg:
        hass.config_entries.async_add_subentry(
            entry, _subentry(msg["name"], msg["data"])
        )
    elif subentry := entry.subentries.get(msg["segment_id"]):
        hass.config_entries.async_update_subentry(
            entry, subentry, title=msg["name"], data=msg["data"]
        )
    else:
        connection.send_error(
            msg["id"], websocket_api.ERR_NOT_FOUND, "Zeitabschnitt nicht gefunden"
        )
        return
    connection.send_result(msg["id"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/segment/delete",
        vol.Required("entry_id"): str,
        vol.Required("segment_id"): str,
    }
)
@callback
def ws_delete(hass, connection, msg) -> None:
    """Zeitabschnitt löschen."""
    if (entry := _find(hass, connection, msg)) is None:
        return
    if msg["segment_id"] in entry.subentries:
        hass.config_entries.async_remove_subentry(entry, msg["segment_id"])
    connection.send_result(msg["id"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/segment/copy",
        vol.Required("entry_id"): str,
        vol.Required("targets"): [str],
    }
)
@callback
def ws_copy(hass, connection, msg) -> None:
    """Zeitplan eines Raums auf andere übertragen, deren Plan wird ersetzt."""
    if (source := _find(hass, connection, msg)) is None:
        return
    plan = [
        # Die Lichtauswahl passt nur zum ursprünglichen Raum
        (sub.title, {k: v for k, v in sub.data.items() if k != CONF_LIGHTS})
        for sub in source.subentries.values()
        if sub.subentry_type == SUBENTRY_SEGMENT
    ]
    for entry in _loaded(hass):
        if entry.entry_id not in msg["targets"] or entry is source:
            continue
        for subentry_id in list(entry.subentries):
            hass.config_entries.async_remove_subentry(entry, subentry_id)
        for name, data in plan:
            hass.config_entries.async_add_subentry(entry, _subentry(name, data))
        _set_outside(hass, entry, source.options.get(CONF_OUTSIDE, "motion"))
    connection.send_result(msg["id"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/button",
        vol.Required("entry_id"): str,
        vol.Required("device_id"): str,
        vol.Required("action"): vol.All(str, vol.Length(min=1, max=100)),
        vol.Required("command"): vol.Any(str, PRESET_SCHEMA),
    }
)
@callback
def ws_button(hass, connection, msg) -> None:
    """Eine Taste belegen."""
    if (entry := _find(hass, connection, msg)) is None:
        return
    ctl, command = entry.runtime_data, msg["command"]
    if isinstance(command, dict):
        valid = True
    elif command.startswith(LIGHT_PREFIX):
        valid = command.removeprefix(LIGHT_PREFIX) in ctl.lights
    else:
        valid = command in list(Command)
    if not valid or msg["device_id"] not in ctl.switches:
        connection.send_error(
            msg["id"], websocket_api.ERR_INVALID_FORMAT, "Unbekannte Belegung"
        )
        return
    buttons = {key: dict(value) for key, value in ctl.button_map.items()}
    buttons.setdefault(msg["device_id"], {})[msg["action"]] = command
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_BUTTONS: buttons}
    )
    connection.send_result(msg["id"])


def _same_name(hass: HomeAssistant, name: str) -> ConfigEntry | None:
    """Von Hand angelegter Raum, der wie der Bereich heißt."""
    return next(
        (
            entry
            for entry in hass.config_entries.async_entries(DOMAIN)
            if not entry.options.get(CONF_AREA)
            and entry.title.casefold() == name.casefold()
        ),
        None,
    )


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/areas"})
@callback
def ws_areas(hass, connection, msg) -> None:
    """Bereiche von Home Assistant mit ihren Geräten."""
    found = scan(hass)
    used = {
        entry.options.get(CONF_AREA)
        for entry in hass.config_entries.async_entries(DOMAIN)
    }
    areas = []
    for area in ar.async_get(hass).async_list_areas():
        devices = found.get(area.id)
        areas.append(
            {
                "area_id": area.id,
                "name": area.name,
                "lights": len(devices.lights) if devices else 0,
                "motion": len(devices.motion) if devices else 0,
                "switches": len(devices.switches) if devices else 0,
                "used": area.id in used,
                "links": _same_name(hass, area.name) is not None,
            }
        )
    areas.sort(key=lambda area: area["name"].casefold())
    loose = found[None].lights if None in found else []
    connection.send_result(msg["id"], {"areas": areas, "loose_lights": loose})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/areas/setup",
        vol.Required("area_ids"): [str],
    }
)
@websocket_api.async_response
async def ws_setup(hass, connection, msg) -> None:
    """Bereiche als Räume anlegen oder gleichnamige Räume verknüpfen."""
    registry = ar.async_get(hass)
    for area_id in dict.fromkeys(msg["area_ids"]):
        if (area := registry.async_get_area(area_id)) is None:
            continue
        if entry := _same_name(hass, area.name):
            hass.config_entries.async_update_entry(
                entry, options={**entry.options, CONF_AREA: area_id}
            )
        else:
            await hass.config_entries.flow.async_init(
                DOMAIN, context={"source": SOURCE_SYSTEM}, data={CONF_AREA: area_id}
            )
    connection.send_result(msg["id"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/exclude",
        vol.Required("entry_id"): str,
        vol.Required("exclude"): [str],
        vol.Optional("extra_lights"): [cv.entity_id],
    }
)
@callback
def ws_exclude(hass, connection, msg) -> None:
    """Gefundene Geräte abwählen."""
    if (entry := _find(hass, connection, msg)) is None:
        return
    options = {**entry.options, CONF_EXCLUDE: msg["exclude"]}
    if "extra_lights" in msg:
        options[CONF_LIGHTS] = msg["extra_lights"]
    hass.config_entries.async_update_entry(entry, options=options)
    connection.send_result(msg["id"])


_KINDS = {
    "lights": "light",
    "motion": "motion",
    "lux": "lux",
    "switches": "remote",
    "relays": "relay",
}


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/devices"})
@callback
def ws_devices(hass, connection, msg) -> None:
    """Alle Geräte, die sich einem Raum zuordnen lassen."""
    registry = er.async_get(hass)

    def name(item: str) -> str:
        if "." not in item:
            return _device_name(hass, item)
        if state := hass.states.get(item):
            return state.name
        entry = registry.async_get(item)
        return (entry and (entry.name or entry.original_name)) or item

    items = [
        {"id": item, "kind": label, "name": name(item), "area_id": area_id}
        for area_id, found in scan(hass).items()
        for kind, label in _KINDS.items()
        for item in getattr(found, kind)
    ]
    items.sort(key=lambda item: item["name"].casefold())
    areas = [
        {"area_id": area.id, "name": area.name}
        for area in ar.async_get(hass).async_list_areas()
    ]
    areas.sort(key=lambda area: area["name"].casefold())
    connection.send_result(msg["id"], {"items": items, "areas": areas})


def _relays(items: list[str]) -> list[str]:
    return [item for item in items if item.startswith("switch.")]


@callback
def _assign_all(hass: HomeAssistant, items: dict[str, str]) -> None:
    """Zuordnen und passende Räume nachziehen."""
    for item, area_id in items.items():
        assign(hass, item, area_id)
    for entry in hass.config_entries.async_entries(DOMAIN):
        if not (area_id := entry.options.get(CONF_AREA)):
            continue
        mine = [item for item, target in items.items() if target == area_id]
        moved = {item for item, target in items.items() if target != area_id}
        lights = [x for x in entry.options.get(CONF_LIGHTS, []) if x not in moved]
        lights += [x for x in _relays(mine) if x not in lights]
        exclude = [x for x in entry.options.get(CONF_EXCLUDE, []) if x not in mine]
        hass.config_entries.async_update_entry(
            entry,
            options={**entry.options, CONF_LIGHTS: lights, CONF_EXCLUDE: exclude},
        )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/assign",
        # Gerät oder Entität -> Bereich
        vol.Required("items"): {str: str},
    }
)
@callback
def ws_assign(hass, connection, msg) -> None:
    """Geräte Bereichen von Home Assistant zuordnen."""
    registry = ar.async_get(hass)
    if any(registry.async_get_area(area) is None for area in msg["items"].values()):
        connection.send_error(
            msg["id"], websocket_api.ERR_NOT_FOUND, "Bereich nicht gefunden"
        )
        return
    _assign_all(hass, msg["items"])
    connection.send_result(msg["id"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/areas/create",
        vol.Required("name"): _NAME,
        vol.Required("items"): vol.All([str], vol.Length(min=1)),
    }
)
@websocket_api.async_response
async def ws_create_area(hass, connection, msg) -> None:
    """Bereich in Home Assistant anlegen, Geräte zuordnen und Raum einrichten."""
    try:
        area = ar.async_get(hass).async_create(msg["name"])
    except ValueError:
        connection.send_error(
            msg["id"],
            websocket_api.ERR_INVALID_FORMAT,
            "Einen Bereich mit diesem Namen gibt es schon",
        )
        return
    _assign_all(hass, dict.fromkeys(msg["items"], area.id))
    relays = _relays(msg["items"])
    if entry := _same_name(hass, area.name):
        lights = [*entry.options.get(CONF_LIGHTS, [])]
        lights += [x for x in relays if x not in lights]
        hass.config_entries.async_update_entry(
            entry,
            options={**entry.options, CONF_AREA: area.id, CONF_LIGHTS: lights},
        )
    else:
        await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": SOURCE_SYSTEM},
            data={CONF_AREA: area.id, CONF_LIGHTS: relays},
        )
    connection.send_result(msg["id"], {"area_id": area.id})


@callback
def _set_outside(hass: HomeAssistant, entry: ConfigEntry, value: str) -> None:
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_OUTSIDE: value}
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/outside",
        vol.Required("entry_id"): str,
        vol.Required("value"): vol.In(["motion", "off"]),
    }
)
@callback
def ws_outside(hass, connection, msg) -> None:
    """Festlegen, was außerhalb des Zeitplans gilt."""
    if (entry := _find(hass, connection, msg)) is None:
        return
    _set_outside(hass, entry, msg["value"])
    connection.send_result(msg["id"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/swap_white",
        vol.Required("entry_id"): str,
        vol.Required("light"): cv.entity_id,
        vol.Required("value"): bool,
    }
)
@callback
def ws_swap_white(hass, connection, msg) -> None:
    """Merken, dass eine Lampe warm und kalt vertauscht."""
    if (entry := _find(hass, connection, msg)) is None:
        return
    lights = {*entry.options.get(CONF_SWAP_WHITE, [])} - {msg["light"]}
    if msg["value"]:
        lights.add(msg["light"])
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_SWAP_WHITE: sorted(lights)}
    )
    connection.send_result(msg["id"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/room/delete",
        vol.Required("entry_id"): str,
        vol.Optional("delete_area", default=False): bool,
    }
)
@websocket_api.async_response
async def ws_remove(hass, connection, msg) -> None:
    """Raum entfernen, auf Wunsch samt Bereich in Home Assistant."""
    if (entry := _find(hass, connection, msg)) is None:
        return
    area_id = entry.options.get(CONF_AREA)
    await hass.config_entries.async_remove(entry.entry_id)
    registry = ar.async_get(hass)
    if msg["delete_area"] and area_id and registry.async_get_area(area_id):
        registry.async_delete(area_id)
    connection.send_result(msg["id"])

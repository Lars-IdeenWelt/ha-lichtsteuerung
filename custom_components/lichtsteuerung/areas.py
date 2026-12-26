"""Liest Räume und Geräte aus den Bereichen von Home Assistant."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import (
    CONF_AREA,
    CONF_EXCLUDE,
    CONF_HOLD,
    CONF_LIGHTS,
    CONF_LUX,
    CONF_MOTION,
    CONF_SWITCHES,
    DOMAIN,
    MOTION_CLASSES,
)

# Was ein reiner Zigbee-Taster außer den Tasten höchstens meldet
_REMOTE_CLASSES = {None, "battery", "voltage", "signal_strength", "enum", "timestamp"}
_REMOTE_DOMAINS = {"sensor", "event", "update", "button", "select", "number"}


@dataclass
class Devices:
    """Geräte eines Raums."""

    lights: list[str] = field(default_factory=list)
    motion: list[str] = field(default_factory=list)
    lux: list[str] = field(default_factory=list)
    switches: list[str] = field(default_factory=list)


def _class(entry: er.RegistryEntry) -> str | None:
    return entry.device_class or entry.original_device_class


def is_z2m(device: dr.DeviceEntry) -> bool:
    """Ob das Gerät aus Zigbee2MQTT stammt."""
    return any(
        # Manche Integrationen vergeben Kennungen mit mehr oder weniger als zwei Teilen
        len(identifier) == 2
        and identifier[0] == "mqtt"
        and str(identifier[1]).startswith("zigbee2mqtt_")
        for identifier in device.identifiers
    )


def _is_group(entry: er.RegistryEntry, device: dr.DeviceEntry | None) -> bool:
    """Gruppen auslassen, sonst würden deren Lampen doppelt geschaltet."""
    return entry.platform == "group" or (
        device is not None and is_z2m(device) and device.model == "Group"
    )


def _is_remote(device: dr.DeviceEntry, entries: list[er.RegistryEntry]) -> bool:
    if any(e.domain == "event" and _class(e) == "button" for e in entries):
        return True
    if not is_z2m(device) or device.model == "Group":
        return False
    battery = any(_class(e) == "battery" for e in entries)
    return battery and all(
        (e.domain in _REMOTE_DOMAINS or _class(e) == "battery")
        and (e.domain != "sensor" or _class(e) in _REMOTE_CLASSES)
        for e in entries
    )


@callback
def scan(hass: HomeAssistant) -> dict[str | None, Devices]:
    """Alle brauchbaren Geräte nach Bereich sortiert, None = ohne Bereich."""
    devices = {device.id: device for device in dr.async_get(hass).devices}
    found: dict[str | None, Devices] = {}
    by_device: dict[str, list[er.RegistryEntry]] = {}

    for entry in er.async_get(hass).entities.values():
        if entry.disabled_by or entry.platform == DOMAIN:
            continue
        device = devices.get(entry.device_id) if entry.device_id else None
        if device is not None:
            by_device.setdefault(device.id, []).append(entry)
        if entry.hidden_by or entry.entity_category:
            continue
        area_id = entry.area_id or (device.area_id if device else None)
        room = found.setdefault(area_id, Devices())
        if entry.domain == "light" and not _is_group(entry, device):
            room.lights.append(entry.entity_id)
        elif entry.domain == "binary_sensor" and _class(entry) in MOTION_CLASSES:
            room.motion.append(entry.entity_id)
        elif entry.domain == "sensor" and _class(entry) == "illuminance":
            room.lux.append(entry.entity_id)

    for device_id, entries in by_device.items():
        device = devices[device_id]
        if not device.disabled_by and _is_remote(device, entries):
            found.setdefault(device.area_id, Devices()).switches.append(device_id)

    for room in found.values():
        for ids in (room.lights, room.motion, room.lux, room.switches):
            ids.sort()
    return found


@callback
def found_in_area(hass: HomeAssistant, options: Mapping[str, Any]) -> Devices:
    """Geräte aus dem verknüpften Bereich."""
    if not (area_id := options.get(CONF_AREA)):
        return Devices()
    return scan(hass).get(area_id, Devices())


@callback
def devices_for(hass: HomeAssistant, options: Mapping[str, Any]) -> Devices:
    """Geräte des Bereichs und von Hand ergänzte, ohne die abgewählten."""
    found = found_in_area(hass, options)
    exclude = set(options.get(CONF_EXCLUDE, ()))
    hold = options.get(CONF_HOLD, [])

    def merge(key: str, ids: list[str]) -> list[str]:
        extra = options.get(key, [])
        return [*extra, *(x for x in ids if x not in exclude and x not in extra)]

    lux = [options[CONF_LUX]] if options.get(CONF_LUX) else found.lux
    return Devices(
        lights=merge(CONF_LIGHTS, found.lights),
        motion=[x for x in merge(CONF_MOTION, found.motion) if x not in hold],
        lux=[x for x in lux if x not in exclude],
        switches=merge(CONF_SWITCHES, found.switches),
    )


@callback
def area_name(hass: HomeAssistant, area_id: str) -> str | None:
    """Name eines Bereichs."""
    area = ar.async_get(hass).async_get_area(area_id)
    return area.name if area else None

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
    # Steckdosen und Relais werden nur vorgeschlagen, nie von selbst geschaltet
    relays: list[str] = field(default_factory=list)


def _class(entry: er.RegistryEntry) -> str | None:
    return entry.device_class or entry.original_device_class


def is_z2m(device: dr.AnyDeviceEntry) -> bool:
    """Ob das Gerät aus Zigbee2MQTT stammt."""
    return any(
        # Manche Integrationen vergeben Kennungen mit mehr oder weniger als zwei Teilen
        len(identifier) == 2
        and identifier[0] == "mqtt"
        and str(identifier[1]).startswith("zigbee2mqtt_")
        for identifier in device.identifiers
    )


def _is_z2m_group(hass: HomeAssistant, device: dr.AnyDeviceEntry | None) -> bool:
    if isinstance(device, dr.ChildDeviceEntry):
        device = dr.async_get(hass).async_get(device.parent_device_id)
    return (
        isinstance(device, dr.DeviceEntry)
        and is_z2m(device)
        and device.model == "Group"
    )


def _is_remote(device: dr.AnyDeviceEntry, entries: list[er.RegistryEntry]) -> bool:
    if any(e.domain == "event" and _class(e) == "button" for e in entries):
        return True
    if not is_z2m(device):
        return False
    battery = any(_class(e) == "battery" for e in entries)
    return battery and all(
        (e.domain in _REMOTE_DOMAINS or _class(e) == "battery")
        and (e.domain != "sensor" or _class(e) in _REMOTE_CLASSES)
        for e in entries
    )


def _kind(entry: er.RegistryEntry) -> str | None:
    """Wofür die Entität taugt, None = nichts für die Lichtsteuerung."""
    if entry.hidden_by or entry.entity_category:
        return None
    if entry.domain == "light":
        return "lights"
    if entry.domain == "switch":
        return "relays"
    if entry.domain == "binary_sensor" and _class(entry) in MOTION_CLASSES:
        return "motion"
    if entry.domain == "sensor" and _class(entry) == "illuminance":
        return "lux"
    return None


@callback
def scan(hass: HomeAssistant) -> dict[str | None, Devices]:
    """Alle brauchbaren Geräte nach Bereich sortiert, None = ohne Bereich."""
    registry = dr.async_get(hass)
    found: dict[str | None, Devices] = {}
    by_device: dict[str, list[er.RegistryEntry]] = {}

    for entry in er.async_get(hass).entities.values():
        if entry.disabled_by or entry.platform == DOMAIN:
            continue
        if entry.device_id:
            by_device.setdefault(entry.device_id, []).append(entry)
        if (kind := _kind(entry)) is None:
            continue
        # Gruppen auslassen, sonst würden deren Lampen doppelt geschaltet
        if kind in ("lights", "relays") and (
            entry.platform == "group"
            or (
                entry.device_id
                and _is_z2m_group(hass, registry.async_get(entry.device_id))
            )
        ):
            continue
        # Berücksichtigt auch Untergeräte, die den Bereich vom Hauptgerät erben
        area_id = er.async_get_effective_area_id(hass, entry)
        getattr(found.setdefault(area_id, Devices()), kind).append(entry.entity_id)

    for device_id, entries in by_device.items():
        device = registry.async_get(device_id)
        if device and not device.disabled_by and _is_remote(device, entries):
            area_id = dr.async_get_effective_area_id(hass, device)
            found.setdefault(area_id, Devices()).switches.append(device_id)

    for room in found.values():
        for ids in (
            room.lights,
            room.motion,
            room.lux,
            room.switches,
            room.relays,
        ):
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


def _move_device(hass: HomeAssistant, device_id: str, area_id: str) -> None:
    registry = dr.async_get(hass)
    device = registry.async_get(device_id)
    if isinstance(device, dr.ChildDeviceEntry):
        registry.async_update_child_device(device_id, area_id=area_id)
    elif device is not None:
        registry.async_update_device(device_id, area_id=area_id)


@callback
def assign(hass: HomeAssistant, item: str, area_id: str) -> None:
    """Ein Gerät oder eine Entität in Home Assistant einem Bereich zuordnen."""
    entities = er.async_get(hass)
    if "." not in item:
        _move_device(hass, item, area_id)
        return
    if (entry := entities.async_get(item)) is None:
        return
    if er.async_get_effective_area_id(hass, entry) == area_id:
        return
    if entry.device_id is None:
        entities.async_update_entity(item, area_id=area_id)
        return
    kind = _kind(entry)
    siblings = [
        other
        for other in er.async_entries_for_device(entities, entry.device_id)
        if other.entity_id != item and _kind(other) == kind
    ]
    if siblings:
        # Mehrfachgeräte können Lampen in verschiedenen Räumen schalten
        try:
            entities.async_update_entity(item, area_id=area_id)
        except ValueError:
            pass  # Ohne eigenen Namen gilt der Bereich des Geräts
        else:
            return
    if entry.area_id is not None:
        entities.async_update_entity(item, area_id=None)
    _move_device(hass, entry.device_id, area_id)

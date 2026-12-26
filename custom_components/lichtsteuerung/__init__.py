"""Lichtsteuerung: Lichter, Bewegungsmelder und Schalter raumweise verbinden."""

from __future__ import annotations

import asyncio
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.typing import ConfigType

from .areas import area_name, devices_for
from .const import CONF_AREA, DOMAIN, SIGNAL_UPDATED, SUBENTRY_SEGMENT
from .controller import RoomController
from .panel import async_register_panel
from .schedule import with_ends
from .websocket import async_register_commands

PLATFORMS = [Platform.BUTTON, Platform.NUMBER, Platform.SENSOR, Platform.SWITCH]

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type LichtConfigEntry = ConfigEntry[RoomController]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Seite in der Seitenleiste einmalig anmelden."""
    async_register_commands(hass)
    await async_register_panel(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: LichtConfigEntry) -> bool:
    """Einen Raum einrichten."""
    _update_plan(hass, entry)
    controller = entry.runtime_data = RoomController(hass, entry)
    # Erst die Entitäten: sie stellen die gespeicherten Einstellungen wieder her
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    async def _start(_hass: HomeAssistant) -> None:
        await controller.async_start()

    @callback
    def _device_updated(event: Event[dr.EventDeviceRegistryUpdatedData]) -> None:
        # Umbenannte Zigbee2MQTT-Taster senden unter einem neuen Topic
        if (
            event.data["action"] == "update"
            and event.data["device_id"] in controller.switches
            and "name" in event.data["changes"]
        ):
            hass.config_entries.async_schedule_reload(entry.entry_id)

    if entry.options.get(CONF_AREA):
        _follow_area(hass, entry)
    entry.async_on_unload(controller.async_stop)
    entry.async_on_unload(async_at_started(hass, _start))
    entry.async_on_unload(
        hass.bus.async_listen(dr.EVENT_DEVICE_REGISTRY_UPDATED, _device_updated)
    )
    entry.async_on_unload(entry.add_update_listener(_updated))
    return True


@callback
def _update_plan(hass: HomeAssistant, entry: LichtConfigEntry) -> None:
    """Zeitpläne aus Versionen ohne Endzeit umstellen."""
    plan = {
        key: sub.data
        for key, sub in entry.subentries.items()
        if sub.subentry_type == SUBENTRY_SEGMENT
    }
    for key, data in with_ends(plan).items():
        hass.config_entries.async_update_subentry(
            entry, entry.subentries[key], data=data
        )


@callback
def _follow_area(hass: HomeAssistant, entry: LichtConfigEntry) -> None:
    """Änderungen am Bereich und seinen Geräten übernehmen."""
    area_id = entry.options[CONF_AREA]

    @callback
    def refresh() -> None:
        name = area_name(hass, area_id)
        if name and name != entry.title:
            hass.config_entries.async_update_entry(entry, title=name)
        elif devices_for(hass, entry.options) != entry.runtime_data.devices:
            hass.async_create_task(_updated(hass, entry))

    # Beim Anlernen ändern sich viele Einträge kurz nacheinander
    debouncer = Debouncer(
        hass, _LOGGER, cooldown=2, immediate=False, function=refresh, background=True
    )

    @callback
    def changed(_event: Event) -> None:
        debouncer.async_schedule_call()

    for event_type in (
        ar.EVENT_AREA_REGISTRY_UPDATED,
        dr.EVENT_DEVICE_REGISTRY_UPDATED,
        er.EVENT_ENTITY_REGISTRY_UPDATED,
    ):
        entry.async_on_unload(hass.bus.async_listen(event_type, changed))
    entry.async_on_unload(debouncer.async_shutdown)


async def _updated(hass: HomeAssistant, entry: LichtConfigEntry) -> None:
    controller = entry.runtime_data
    if controller.reloading:
        return
    controller.reloading = True
    # Mehrere Änderungen auf einmal (Plan übertragen) nur einmal neu laden
    await asyncio.sleep(0)
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: LichtConfigEntry) -> bool:
    """Einen Raum entladen."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: LichtConfigEntry) -> None:
    """Offene Seiten über den gelöschten Raum informieren."""
    async_dispatcher_send(hass, SIGNAL_UPDATED)

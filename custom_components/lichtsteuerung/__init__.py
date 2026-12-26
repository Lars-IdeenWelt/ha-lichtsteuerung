"""Lichtsteuerung: Lichter, Bewegungsmelder und Schalter raumweise verbinden."""

from __future__ import annotations

import asyncio

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, SIGNAL_UPDATED
from .controller import RoomController
from .panel import async_register_panel
from .websocket import async_register_commands

PLATFORMS = [Platform.BUTTON, Platform.NUMBER, Platform.SENSOR, Platform.SWITCH]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type LichtConfigEntry = ConfigEntry[RoomController]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Seite in der Seitenleiste einmalig anmelden."""
    async_register_commands(hass)
    await async_register_panel(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: LichtConfigEntry) -> bool:
    """Einen Raum einrichten."""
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

    entry.async_on_unload(controller.async_stop)
    entry.async_on_unload(async_at_started(hass, _start))
    entry.async_on_unload(
        hass.bus.async_listen(dr.EVENT_DEVICE_REGISTRY_UPDATED, _device_updated)
    )
    entry.async_on_unload(entry.add_update_listener(_updated))
    return True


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

"""Schalter: Automatik an oder aus."""

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_OFF
from homeassistant.helpers.restore_state import RestoreEntity

from .entity import RoomEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Schalter anlegen."""
    async_add_entities([AutomaticSwitch(entry.runtime_data, "automatic")])


class AutomaticSwitch(RoomEntity, SwitchEntity, RestoreEntity):
    """Schaltet die Automatik eines Raums."""

    _attr_icon = "mdi:motion-sensor"

    async def async_added_to_hass(self) -> None:
        """Letzte Stellung wiederherstellen."""
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) and last.state == STATE_OFF:
            self.controller.enabled = False

    @property
    def is_on(self) -> bool:
        """Ob die Automatik läuft."""
        return self.controller.enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Automatik einschalten."""
        self.controller.set_enabled(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Automatik ausschalten."""
        self.controller.set_enabled(False)
        self.async_write_ha_state()

"""Knopf: Handbetrieb beenden."""

from homeassistant.components.button import ButtonEntity

from .entity import RoomEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Knopf anlegen."""
    async_add_entities([ResumeButton(entry.runtime_data, "resume")])


class ResumeButton(RoomEntity, ButtonEntity):
    """Kehrt zur Automatik zurück."""

    _attr_icon = "mdi:restore"

    async def async_press(self) -> None:
        """Handbetrieb beenden."""
        self.controller.resume()

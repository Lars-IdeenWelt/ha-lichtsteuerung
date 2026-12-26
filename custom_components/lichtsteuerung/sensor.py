"""Anzeige von Zustand und Zeitabschnitt."""

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.helpers.restore_state import RestoreEntity

from .const import RoomMode
from .entity import RoomEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Sensoren anlegen."""
    controller = entry.runtime_data
    async_add_entities(
        [StatusSensor(controller, "status"), SegmentSensor(controller, "segment")]
    )


class StatusSensor(RoomEntity, SensorEntity, RestoreEntity):
    """Was der Raum gerade tut."""

    _attr_icon = "mdi:lightbulb-auto"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [mode.value for mode in RoomMode]

    async def async_added_to_hass(self) -> None:
        """Letzten Zustand für den Start merken."""
        await super().async_added_to_hass()
        if last := await self.async_get_last_state():
            self.controller.restored_mode = last.state

    @property
    def native_value(self) -> str:
        """Aktueller Zustand."""
        return self.controller.mode.value


class SegmentSensor(RoomEntity, SensorEntity):
    """Aktueller Zeitabschnitt."""

    _attr_icon = "mdi:calendar-clock"

    @property
    def native_value(self) -> str | None:
        """Name des Abschnitts."""
        segment = self.controller.segment
        return segment.name if segment else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Was als Nächstes kommt."""
        following = self.controller.next_segment
        return {
            "next_segment": following.name if following else None,
            "next_start": self.controller.next_start,
        }

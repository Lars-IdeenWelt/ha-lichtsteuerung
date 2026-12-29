"""Regler für Nachlaufzeit und Helligkeitsschwelle."""

from homeassistant.components.number import NumberMode, RestoreNumber
from homeassistant.const import LIGHT_LUX, EntityCategory, UnitOfTime

from .const import MIN_DELAY_MINUTES
from .entity import RoomEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Regler anlegen."""
    controller = entry.runtime_data
    entities = []
    if controller.has_sensors:
        entities.append(DelayNumber(controller, "delay"))
    if controller.lux_sensor:
        entities.append(LuxNumber(controller, "lux"))
    async_add_entities(entities)


class _RoomNumber(RoomEntity, RestoreNumber):
    """Wert, der im Controller liegt und Neustarts übersteht."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX
    _field: str

    async def async_added_to_hass(self) -> None:
        """Letzten Wert wiederherstellen."""
        await super().async_added_to_hass()
        last = await self.async_get_last_number_data()
        if last and last.native_value is not None:
            setattr(self.controller, self._field, last.native_value)

    @property
    def native_value(self) -> float:
        """Aktueller Wert."""
        return getattr(self.controller, self._field)

    async def async_set_native_value(self, value: float) -> None:
        """Wert übernehmen."""
        setattr(self.controller, self._field, value)
        self.controller.settings_changed()
        self.async_write_ha_state()


class DelayNumber(_RoomNumber):
    """Nachlaufzeit."""

    _field = "delay_minutes"
    _attr_icon = "mdi:timer-outline"
    _attr_native_min_value = MIN_DELAY_MINUTES
    _attr_native_max_value = 120
    _attr_native_step = 0.01
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES


class LuxNumber(_RoomNumber):
    """Helligkeitsschwelle."""

    _field = "lux_threshold"
    _attr_icon = "mdi:brightness-5"
    _attr_native_min_value = 1
    _attr_native_max_value = 5000
    _attr_native_step = 1
    _attr_native_unit_of_measurement = LIGHT_LUX

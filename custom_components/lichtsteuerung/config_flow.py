"""Einrichtung über die Oberfläche."""

from __future__ import annotations

from typing import Any, Literal

import voluptuous as vol
from homeassistant.config_entries import (
    SOURCE_SYSTEM,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryData,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import selector as sel

from .areas import area_name, devices_for, scan
from .const import (
    CONF_AREA,
    CONF_BRIGHTNESS,
    CONF_BUTTONS,
    CONF_COLOR,
    CONF_CONFIRM,
    CONF_DAYS,
    CONF_DELAY,
    CONF_END_OFFSET,
    CONF_END_TIME,
    CONF_END_TYPE,
    CONF_EXCLUDE,
    CONF_HOLD,
    CONF_KELVIN,
    CONF_LIGHTS,
    CONF_LUX,
    CONF_MANUAL_OFF,
    CONF_MANUAL_ON,
    CONF_MIN_SENSORS,
    CONF_MODE,
    CONF_MOTION,
    CONF_OFFSET,
    CONF_ONLY_DARK,
    CONF_OUTSIDE,
    CONF_PERSONS,
    CONF_START_TYPE,
    CONF_SWAP_WHITE,
    CONF_SWITCHES,
    CONF_TIME,
    CONF_TRANSITION,
    CONF_WARN,
    CONF_Z2M_TOPIC,
    DEFAULTS,
    DOMAIN,
    MIN_DELAY_MINUTES,
    MOTION_CLASSES,
    START_TYPES,
    SUBENTRY_SEGMENT,
    WEEKDAYS,
    SegmentMode,
)


def _entities(*filters: dict[str, Any], multiple: bool = True) -> sel.EntitySelector:
    return sel.EntitySelector(
        sel.EntitySelectorConfig(filter=list(filters), multiple=multiple)
    )


def _number(
    low: float, high: float, unit: str | None, step: float | Literal["any"] = 1
):
    config = sel.NumberSelectorConfig(
        min=low, max=high, step=step, mode=sel.NumberSelectorMode.BOX
    )
    if unit:
        config["unit_of_measurement"] = unit
    return sel.NumberSelector(config)


def _select(options: list[str], key: str, multiple: bool = False) -> sel.SelectSelector:
    return sel.SelectSelector(
        sel.SelectSelectorConfig(
            options=options,
            translation_key=key,
            multiple=multiple,
            mode=sel.SelectSelectorMode.LIST,
        )
    )


_MOTION = _entities(
    {
        "domain": "binary_sensor",
        "device_class": MOTION_CLASSES,
    }
)

DEVICES = {
    vol.Optional(CONF_LIGHTS, default=[]): _entities({"domain": ["light", "switch"]}),
    vol.Optional(CONF_MOTION): _MOTION,
    vol.Optional(CONF_HOLD): _MOTION,
    vol.Optional(CONF_SWITCHES): sel.DeviceSelector(
        sel.DeviceSelectorConfig(multiple=True)
    ),
    vol.Optional(CONF_LUX): _entities(
        {"domain": "sensor", "device_class": "illuminance"}, multiple=False
    ),
}


def _required(key: str) -> vol.Required:
    return vol.Required(key, default=DEFAULTS[key])


BEHAVIOUR = vol.Schema(
    {
        _required(CONF_ONLY_DARK): sel.BooleanSelector(),
        vol.Optional(CONF_PERSONS): _entities({"domain": ["person", "device_tracker"]}),
        _required(CONF_MIN_SENSORS): _number(1, 5, None),
        _required(CONF_CONFIRM): _number(0, 30, "s"),
        _required(CONF_WARN): _number(0, 120, "s"),
        _required(CONF_MANUAL_ON): _number(0, 1440, "min"),
        _required(CONF_MANUAL_OFF): _number(1, 1440, "min"),
        _required(CONF_TRANSITION): _number(0, 30, "s", 0.5),
        _required(CONF_Z2M_TOPIC): sel.TextSelector(),
    }
)


def _segment(name: str, start: dict[str, Any], brightness: int, kelvin: int):
    return ConfigSubentryData(
        data={
            CONF_DAYS: WEEKDAYS,
            CONF_START_TYPE: "time",
            CONF_TIME: "00:00:00",
            CONF_OFFSET: 0,
            CONF_END_TYPE: "time",
            CONF_END_TIME: "00:00:00",
            CONF_END_OFFSET: 0,
            CONF_MODE: SegmentMode.MOTION.value,
            CONF_BRIGHTNESS: brightness,
            CONF_KELVIN: kelvin,
            **start,
        },
        subentry_type=SUBENTRY_SEGMENT,
        title=name,
        unique_id=None,
    )


def default_segments() -> list[ConfigSubentryData]:
    """Startplan für neue Räume."""
    return [
        _segment("Tag", {CONF_TIME: "07:00:00", CONF_END_TYPE: "sunset"}, 100, 4000),
        _segment(
            "Abend",
            {CONF_START_TYPE: "sunset", CONF_END_TIME: "23:00:00"},
            60,
            2700,
        ),
        _segment(
            "Nacht",
            {CONF_TIME: "23:00:00", CONF_END_TIME: "07:00:00"},
            10,
            2200,
        ),
    ]


def free_areas(hass: HomeAssistant) -> dict[str, str]:
    """Bereiche mit Licht, die noch kein Raum sind."""
    used = {
        entry.options.get(CONF_AREA)
        for entry in hass.config_entries.async_entries(DOMAIN)
    }
    found = scan(hass)
    return {
        area.id: area.name
        for area in ar.async_get(hass).async_list_areas()
        if area.id not in used and area.id in found and found[area.id].lights
    }


class LichtConfigFlow(ConfigFlow, domain=DOMAIN):
    """Einen Raum anlegen."""

    def __init__(self) -> None:
        """Leer beginnen."""
        self._title = ""
        self._data: dict[str, Any] = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Bereiche übernehmen oder von Hand anlegen."""
        if free_areas(self.hass):
            return self.async_show_menu(
                step_id="user", menu_options=["areas", "manual"]
            )
        return await self.async_step_manual()

    async def async_step_areas(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Räume aus Home Assistant übernehmen."""
        areas = free_areas(self.hass)
        errors = {}
        if user_input is not None:
            if chosen := user_input[CONF_AREA]:
                first, *others = chosen
                for area_id in others:
                    self.hass.async_create_task(
                        self.hass.config_entries.flow.async_init(
                            DOMAIN,
                            context={"source": SOURCE_SYSTEM},
                            data={CONF_AREA: area_id},
                        )
                    )
                return await self.async_step_system({CONF_AREA: first})
            errors[CONF_AREA] = "no_areas"
        options = [
            sel.SelectOptionDict(value=area_id, label=name)
            for area_id, name in areas.items()
        ]
        schema = vol.Schema(
            {
                vol.Required(CONF_AREA, default=list(areas)): sel.SelectSelector(
                    sel.SelectSelectorConfig(
                        options=options,
                        multiple=True,
                        mode=sel.SelectSelectorMode.LIST,
                    )
                )
            }
        )
        return self.async_show_form(step_id="areas", data_schema=schema, errors=errors)

    async def async_step_system(self, user_input: dict[str, Any]) -> ConfigFlowResult:
        """Einen Bereich als Raum anlegen."""
        area_id = user_input[CONF_AREA]
        self._async_abort_entries_match({CONF_AREA: area_id})
        if (name := area_name(self.hass, area_id)) is None:
            return self.async_abort(reason="area_missing")
        return self.async_create_entry(
            title=name,
            data={},
            options={
                **DEFAULTS,
                CONF_AREA: area_id,
                CONF_LIGHTS: user_input.get(CONF_LIGHTS, []),
            },
            subentries=default_segments(),
        )

    async def async_step_manual(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Geräte von Hand auswählen."""
        errors = {}
        if user_input is not None:
            if user_input[CONF_LIGHTS]:
                self._title = user_input.pop(CONF_NAME)
                self._data = user_input
                return await self.async_step_behaviour()
            errors[CONF_LIGHTS] = "no_lights"
        schema = vol.Schema({vol.Required(CONF_NAME): sel.TextSelector(), **DEVICES})
        return self.async_show_form(
            step_id="manual",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
        )

    async def async_step_behaviour(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Verhalten festlegen."""
        if user_input is not None:
            return self.async_create_entry(
                title=self._title,
                data={},
                options={**self._data, **user_input},
                subentries=default_segments(),
            )
        return self.async_show_form(step_id="behaviour", data_schema=BEHAVIOUR)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> LichtOptionsFlow:
        """Einstellungen ändern."""
        return LichtOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Zeitabschnitte lassen sich einzeln hinzufügen."""
        return {SUBENTRY_SEGMENT: SegmentFlow}


class LichtOptionsFlow(OptionsFlow):
    """Einstellungen eines Raums ändern."""

    def __init__(self) -> None:
        """Leer beginnen."""
        self._data: dict[str, Any] = {}

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Geräte ändern."""
        errors = {}
        if user_input is not None:
            if user_input[CONF_LIGHTS] or user_input.get(CONF_AREA):
                self._data = user_input
                return await self.async_step_behaviour()
            errors[CONF_LIGHTS] = "no_lights"
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({vol.Optional(CONF_AREA): sel.AreaSelector(), **DEVICES}),
                user_input or self.config_entry.options,
            ),
            errors=errors,
        )

    async def async_step_behaviour(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Verhalten ändern."""
        if user_input is not None:
            # Belegung und Abwahl werden auf der eigenen Seite gepflegt
            kept = {
                key: self.config_entry.options[key]
                for key in (CONF_BUTTONS, CONF_EXCLUDE, CONF_OUTSIDE, CONF_SWAP_WHITE)
                if key in self.config_entry.options
            }
            return self.async_create_entry(data={**self._data, **user_input, **kept})
        return self.async_show_form(
            step_id="behaviour",
            data_schema=self.add_suggested_values_to_schema(
                BEHAVIOUR, self.config_entry.options
            ),
        )


class SegmentFlow(ConfigSubentryFlow):
    """Zeitabschnitt anlegen oder ändern."""

    def _schema(self) -> vol.Schema:
        lights = devices_for(self.hass, self._get_entry().options).lights
        return vol.Schema(
            {
                vol.Required(CONF_NAME): sel.TextSelector(),
                vol.Required(CONF_DAYS, default=WEEKDAYS): _select(
                    WEEKDAYS, "days", multiple=True
                ),
                vol.Required(CONF_START_TYPE, default="time"): _select(
                    START_TYPES, "start_type"
                ),
                vol.Required(CONF_TIME, default="07:00:00"): sel.TimeSelector(),
                vol.Required(CONF_OFFSET, default=0): _number(-240, 240, "min"),
                vol.Required(CONF_END_TYPE, default="time"): _select(
                    START_TYPES, "start_type"
                ),
                vol.Required(CONF_END_TIME, default="22:00:00"): sel.TimeSelector(),
                vol.Required(CONF_END_OFFSET, default=0): _number(-240, 240, "min"),
                vol.Required(CONF_MODE, default=SegmentMode.MOTION.value): _select(
                    [mode.value for mode in SegmentMode], "mode"
                ),
                vol.Required(CONF_BRIGHTNESS, default=100): sel.NumberSelector(
                    sel.NumberSelectorConfig(
                        min=1, max=100, unit_of_measurement="%", step=1
                    )
                ),
                vol.Optional(CONF_KELVIN): _number(1800, 6500, "K", 50),
                vol.Optional(CONF_COLOR): sel.ColorRGBSelector(),
                vol.Optional(CONF_LIGHTS): sel.EntitySelector(
                    sel.EntitySelectorConfig(include_entities=lights, multiple=True)
                ),
                vol.Optional(CONF_DELAY): _number(MIN_DELAY_MINUTES, 120, "min", "any"),
            }
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Neuer Abschnitt."""
        errors = {}
        if user_input is not None:
            if user_input[CONF_DAYS]:
                title = user_input.pop(CONF_NAME)
                return self.async_create_entry(title=title, data=user_input)
            errors[CONF_DAYS] = "no_days"
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(self._schema(), user_input),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Abschnitt ändern."""
        subentry = self._get_reconfigure_subentry()
        errors = {}
        if user_input is not None:
            if user_input[CONF_DAYS]:
                title = user_input.pop(CONF_NAME)
                return self.async_update_and_abort(
                    self._get_entry(), subentry, title=title, data=user_input
                )
            errors[CONF_DAYS] = "no_days"
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                self._schema(),
                user_input or {CONF_NAME: subentry.title, **subentry.data},
            ),
            errors=errors,
        )

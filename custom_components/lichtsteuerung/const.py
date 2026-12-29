"""Konstanten der Lichtsteuerung."""

from enum import StrEnum

DOMAIN = "lichtsteuerung"
SUBENTRY_SEGMENT = "zeitabschnitt"
SIGNAL_UPDATED = f"{DOMAIN}_updated"

CONF_AREA = "area_id"
CONF_EXCLUDE = "exclude"
CONF_LIGHTS = "lights"
CONF_MOTION = "motion"
CONF_HOLD = "hold_sensors"
CONF_SWITCHES = "switches"
CONF_BUTTONS = "buttons"
CONF_LUX = "lux_sensor"
CONF_ONLY_DARK = "only_dark"
CONF_PERSONS = "persons"
CONF_MIN_SENSORS = "min_sensors"
CONF_CONFIRM = "confirm_seconds"
CONF_WARN = "warn_seconds"
CONF_MANUAL_ON = "manual_on_minutes"
CONF_MANUAL_OFF = "manual_off_minutes"
CONF_TRANSITION = "transition"
CONF_Z2M_TOPIC = "z2m_topic"
# Was außerhalb aller Einträge des Zeitplans gilt
CONF_OUTSIDE = "outside"
# Lampen, die warm und kalt vertauschen
CONF_SWAP_WHITE = "swap_white"

CONF_DAYS = "days"
CONF_START_TYPE = "start_type"
CONF_TIME = "time"
CONF_OFFSET = "offset"
CONF_END_TYPE = "end_type"
CONF_END_TIME = "end_time"
CONF_END_OFFSET = "end_offset"
CONF_MODE = "mode"
CONF_BRIGHTNESS = "brightness"
CONF_KELVIN = "kelvin"
CONF_COLOR = "color"
CONF_DELAY = "delay"

MOTION_CLASSES = ["motion", "occupancy", "presence", "moving"]
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
START_TYPES = ["time", "sunrise", "sunset"]

DEFAULTS = {
    CONF_ONLY_DARK: True,
    CONF_MIN_SENSORS: 1,
    CONF_CONFIRM: 0,
    CONF_WARN: 15,
    CONF_MANUAL_ON: 120,
    CONF_MANUAL_OFF: 30,
    CONF_TRANSITION: 0,
    CONF_Z2M_TOPIC: "zigbee2mqtt",
    CONF_OUTSIDE: "motion",
}
DEFAULT_DELAY_MINUTES = 2.0
# Kürzeste Nachlaufzeit, 5 Sekunden
MIN_DELAY_MINUTES = 5 / 60
DEFAULT_LUX = 30.0

# Ohne Helligkeitssensor gilt es unter diesem Sonnenstand (Grad) als dunkel.
DARK_ELEVATION = 3.0
# So lange nach eigenen Befehlen gelten Rückmeldungen der Lampen als unsere.
GRACE_SECONDS = 5.0
# So lange kann eine träge Lampe einen eigenen Befehl noch bestätigen.
LATE_SECONDS = 30.0
# So oft wird ein verlorener Aus-Befehl wiederholt.
OFF_RETRIES = 5


class SegmentMode(StrEnum):
    """Was der Zeitplan in einem Abschnitt tut."""

    MOTION = "motion"  # Bewegung schaltet ein und hält an
    HOLD = "hold"  # Bewegung hält nur an, eingeschaltet wird am Schalter
    ON = "on"  # Dauerhaft an
    OFF = "off"  # Schaltet nie ein


class RoomMode(StrEnum):
    """Zustand eines Raums."""

    OFF = "off"
    AUTO = "auto"
    DIM = "dim"
    MANUAL_ON = "manual_on"
    MANUAL_OFF = "manual_off"

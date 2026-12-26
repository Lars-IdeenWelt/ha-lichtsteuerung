"""Übersetzt die Tastendrücke verschiedener Hersteller in einheitliche Befehle."""

from __future__ import annotations

import re
from enum import StrEnum


class Command(StrEnum):
    """Befehl eines Tasters."""

    ON = "on"
    OFF = "off"
    TOGGLE = "toggle"
    BRIGHTER = "brighter"
    DARKER = "darker"
    RESUME = "resume"
    FULL = "full"
    ALL_OFF = "all_off"
    NONE = "none"


# Belegung "light:<entity_id>" schaltet eine einzelne Lampe um
LIGHT_PREFIX = "light:"


_PRESS = {"single", "press", "pressed", "click", "push", "toggle"}
_IGNORE = {
    "release", "hold", "long", "stop", "initial", "triple", "quadruple", "many",
    "arrow", "color", "colour", "hue", "saturation", "temperature", "recall",
    "rotate", "scene",
}  # fmt: skip


# Vorgabe für Taster mit nummerierten Tasten, z. B. 4-fach
_NUMBERED = {
    1: Command.ON,
    2: Command.OFF,
    3: Command.BRIGHTER,
    4: Command.DARKER,
}


def is_press(action: str) -> bool:
    """Ob die Meldung belegbar ist. Loslassen und Ähnliches ist es nicht."""
    words = set(re.split(r"[^a-z0-9]+", action.lower()))
    if {"short", "release"} <= words:
        return True
    return bool(action) and not words & {"release", "stop", "initial"}


def parse_action(action: str) -> Command | None:
    """Aktion wie 'on', '1_single', 'brightness_move_up' oder 'multi_press_2' deuten."""
    tokens = [t for t in re.split(r"[^a-z0-9]+", action.lower()) if t]
    presses = 1
    if "multi" in tokens and tokens[-1].isdigit():
        presses = int(tokens[-1])
        tokens = [*tokens[: tokens.index("multi")], "press"]
    number = next((int(t) for t in tokens if t.isdigit()), None)
    words = {t for t in tokens if not t.isdigit()}
    if presses > 2:
        return None
    if presses == 2 or ("double" in words and not words & _IGNORE):
        return Command.RESUME
    if {"short", "release"} <= words:
        return Command.TOGGLE if number is None else _NUMBERED.get(number)
    if words & _IGNORE:
        return None
    if "up" in words:
        return Command.BRIGHTER
    if "down" in words:
        return Command.DARKER
    if "on" in words:
        return Command.ON
    if "off" in words:
        return Command.OFF
    if words & _PRESS:
        return Command.TOGGLE if number is None else _NUMBERED.get(number)
    return None

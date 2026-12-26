"""Zeitplan: welcher Eintrag gilt gerade, was kommt als Nächstes?

Jeder Eintrag gilt von einem Beginn bis zu einem Ende. Überschneiden sich
Einträge, gilt der, der später begonnen hat. Pläne aus älteren Versionen
können Einträge ohne Ende enthalten, sie gelten bis zum nächsten Beginn.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.sun import get_astral_event_date
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BRIGHTNESS,
    CONF_COLOR,
    CONF_DAYS,
    CONF_DELAY,
    CONF_END_OFFSET,
    CONF_END_TIME,
    CONF_END_TYPE,
    CONF_KELVIN,
    CONF_LIGHTS,
    CONF_MODE,
    CONF_OFFSET,
    CONF_START_TYPE,
    CONF_TIME,
    WEEKDAYS,
    SegmentMode,
)


@dataclass(frozen=True)
class Segment:
    """Ein Zeitabschnitt."""

    name: str
    days: tuple[str, ...]
    start_type: str
    time: str
    offset: int
    mode: SegmentMode
    brightness: int
    kelvin: int | None
    lights: tuple[str, ...]
    delay: float | None
    segment_id: str = ""
    color: tuple[int, ...] | None = None
    end_type: str | None = None
    end_time: str = "00:00:00"
    end_offset: int = 0

    @classmethod
    def from_data(
        cls, name: str, data: Mapping[str, Any], segment_id: str = ""
    ) -> Segment:
        """Abschnitt aus gespeicherten Daten erzeugen."""
        kelvin = data.get(CONF_KELVIN)
        return cls(
            name=name,
            days=tuple(data.get(CONF_DAYS, WEEKDAYS)),
            start_type=data.get(CONF_START_TYPE, "time"),
            time=data.get(CONF_TIME, "00:00:00"),
            offset=int(data.get(CONF_OFFSET, 0)),
            mode=SegmentMode(data.get(CONF_MODE, SegmentMode.MOTION)),
            brightness=int(data.get(CONF_BRIGHTNESS, 100)),
            kelvin=int(kelvin) if kelvin else None,
            lights=tuple(data.get(CONF_LIGHTS, ())),
            delay=data.get(CONF_DELAY),
            segment_id=segment_id,
            color=tuple(color) if (color := data.get(CONF_COLOR)) else None,
            end_type=data.get(CONF_END_TYPE),
            end_time=data.get(CONF_END_TIME, "00:00:00"),
            end_offset=int(data.get(CONF_END_OFFSET, 0)),
        )

    def start_on(self, hass: HomeAssistant, day: date) -> datetime | None:
        """Beginn an diesem Tag (UTC) oder None."""
        if WEEKDAYS[day.weekday()] not in self.days:
            return None
        return moment(hass, self.start_type, self.time, self.offset, day)

    def end_after(
        self, hass: HomeAssistant, start: datetime, day: date
    ) -> datetime | None:
        """Ende zum Beginn an diesem Tag, notfalls am Folgetag."""
        for delta in (0, 1):
            end = moment(
                hass,
                self.end_type,
                self.end_time,
                self.end_offset,
                day + timedelta(days=delta),
            )
            if end and end > start:
                # "Sonnenuntergang bis 22:00" entfällt, wenn es erst danach dunkel wird
                sun = self.start_type != "time" or self.end_type != "time"
                return None if sun and end - start > MAX_SUN_SPAN else end
        return None


# Länger dauert keine Nacht, für die ein Eintrag gemeint sein kann
MAX_SUN_SPAN = timedelta(hours=20)


def moment(
    hass: HomeAssistant, kind: str | None, time: str, offset: int, day: date
) -> datetime | None:
    """Uhrzeit oder Sonnenstand an einem Tag (UTC)."""
    if kind == "time":
        if (parsed := dt_util.parse_time(time)) is None:
            return None
        local = datetime.combine(day, parsed, dt_util.get_default_time_zone())
        return dt_util.as_utc(local)
    event = get_astral_event_date(hass, kind, day) if kind else None
    return event + timedelta(minutes=offset) if event else None


type Span = tuple[datetime, datetime, Segment]


def _spans(hass: HomeAssistant, segments: Iterable[Segment], today: date) -> list[Span]:
    """Alle Zeiträume rund um heute, nach Beginn sortiert."""
    starts = [
        (start, day, segment)
        for segment in segments
        for delta in range(-8, 9)
        if (start := segment.start_on(hass, day := today + timedelta(days=delta)))
    ]
    starts.sort(key=lambda item: item[0])
    spans = []
    for start, day, segment in starts:
        if segment.end_type:
            end = segment.end_after(hass, start, day)
        else:
            later = (other for other, _, _ in starts if other > start)
            end = next(later, start + timedelta(days=8))
        if end:
            spans.append((start, end, segment))
    return spans


def _active(spans: list[Span], when: datetime) -> Segment | None:
    active = [segment for start, end, segment in spans if start <= when < end]
    return active[-1] if active else None


def resolve(
    hass: HomeAssistant, segments: Iterable[Segment], now: datetime
) -> tuple[Segment | None, Segment | None, datetime | None]:
    """Aktueller Eintrag, danach geltender Eintrag und Zeitpunkt des Wechsels."""
    spans = _spans(hass, segments, dt_util.as_local(now).date())
    current = _active(spans, now)
    for when in sorted({x for start, end, _ in spans for x in (start, end)}):
        # Weiter in der Zukunft sind die Zeiträume nicht mehr vollständig
        if when > now + timedelta(days=7):
            break
        if when > now and (following := _active(spans, when)) != current:
            return current, following, when
    return current, None, None


def with_ends(plan: Mapping[str, Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """Alten Plan ohne Endzeiten umrechnen: jeder Eintrag endet am nächsten Beginn.

    Liefert nur Einträge, deren Ende an allen Tagen gleich ist.
    """
    if any(data.get(CONF_END_TYPE) for data in plan.values()):
        return {}

    def minute(data: Mapping[str, Any]) -> int:
        # Grobe Reihenfolge genügt, für Sonnenzeiten gilt der Jahresschnitt
        kind = data.get(CONF_START_TYPE, "time")
        if kind != "time":
            base = 7 * 60 if kind == "sunrise" else 19 * 60
            return base + int(data.get(CONF_OFFSET, 0))
        parsed = dt_util.parse_time(data.get(CONF_TIME, "00:00:00"))
        return parsed.hour * 60 + parsed.minute if parsed else 0

    starts = sorted(
        (day * 1440 + minute(data), key)
        for key, data in plan.items()
        for day in range(14)
        if WEEKDAYS[day % 7] in data.get(CONF_DAYS, WEEKDAYS)
    )
    followers: dict[str, set[str | None]] = {}
    for index, (start, key) in enumerate(starts):
        if start >= 7 * 1440:
            break
        following = next((x for x in starts[index + 1 :] if x[0] > start), None)
        near = following and following[0] - start <= 1440
        followers.setdefault(key, set()).add(following[1] if near else None)
    result = {}
    for key, found in followers.items():
        if len(found) == 1 and (other := found.pop()):
            end = plan[other]
            result[key] = {
                **plan[key],
                CONF_END_TYPE: end.get(CONF_START_TYPE, "time"),
                CONF_END_TIME: end.get(CONF_TIME, "00:00:00"),
                CONF_END_OFFSET: end.get(CONF_OFFSET, 0),
            }
    return result

"""Zeitplan: welcher Abschnitt gilt gerade, welcher kommt als Nächstes?

Jeder Abschnitt hat nur einen Beginn und gilt, bis der nächste beginnt.
Dadurch kann der Plan weder Lücken noch Überschneidungen haben.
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
    CONF_DAYS,
    CONF_DELAY,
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
        )

    def start_on(self, hass: HomeAssistant, day: date) -> datetime | None:
        """Beginn an diesem Tag (UTC) oder None."""
        if WEEKDAYS[day.weekday()] not in self.days:
            return None
        if self.start_type == "time":
            parsed = dt_util.parse_time(self.time)
            if parsed is None:
                return None
            local = datetime.combine(day, parsed, dt_util.get_default_time_zone())
            return dt_util.as_utc(local)
        event = get_astral_event_date(hass, self.start_type, day)
        return event + timedelta(minutes=self.offset) if event else None


def _starts(
    hass: HomeAssistant, segments: Iterable[Segment], today: date
) -> list[tuple[datetime, Segment]]:
    """Alle Abschnittsbeginne rund um heute, sortiert."""
    starts = [
        (start, segment)
        for segment in segments
        for delta in range(-8, 9)
        if (start := segment.start_on(hass, today + timedelta(days=delta)))
    ]
    starts.sort(key=lambda item: item[0])
    return starts


def week(
    hass: HomeAssistant, segments: Iterable[Segment], now: datetime
) -> list[dict[str, Any]]:
    """Die nächsten sieben Tage als Blöcke in Minuten seit Mitternacht."""
    today = dt_util.as_local(now).date()
    starts = [
        (dt_util.as_local(start), segment)
        for start, segment in _starts(hass, segments, today)
    ]
    days = []
    for delta in range(7):
        day = today + timedelta(days=delta)
        earlier = [segment for start, segment in starts if start.date() < day]
        marks = [(0, earlier[-1], False)] if earlier else []
        marks += [
            (start.hour * 60 + start.minute, segment, True)
            for start, segment in starts
            if start.date() == day
        ]
        ends = [mark[0] for mark in marks[1:]] + [1440]
        days.append(
            {
                "day": WEEKDAYS[day.weekday()],
                "blocks": [
                    {
                        "segment_id": segment.segment_id,
                        "start": start,
                        "end": end,
                        "begins": begins,
                    }
                    for (start, segment, begins), end in zip(marks, ends, strict=True)
                    if end > start
                ],
            }
        )
    return days


def resolve(
    hass: HomeAssistant, segments: Iterable[Segment], now: datetime
) -> tuple[Segment | None, Segment | None, datetime | None]:
    """Aktuellen Abschnitt, nächsten Abschnitt und dessen Beginn liefern."""
    today = dt_util.as_local(now).date()
    starts = _starts(hass, segments, today)
    past = [item for item in starts if item[0] <= now]
    current = past[-1][1] if past else None
    # Derselbe Abschnitt am Folgetag ist kein Wechsel
    future = [item for item in starts if item[0] > now and item[1] != current]
    if not future:
        return current, None, None
    return current, future[0][1], future[0][0]

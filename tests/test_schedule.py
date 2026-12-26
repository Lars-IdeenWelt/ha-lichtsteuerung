"""Zeitplan: von, bis, Überschneidungen und alte Pläne."""

from datetime import datetime

import pytest
from homeassistant.util import dt as dt_util

from custom_components.lichtsteuerung.schedule import Segment, resolve, with_ends


def segment(name, start, end, **data):
    def part(prefix, value):
        kind = value if value.startswith("sun") else "time"
        return {f"{prefix}type": kind, f"{prefix}time": value}

    begin = part("start_", start)
    begin["time"] = begin.pop("start_time")
    return Segment.from_data(name, {**begin, **part("end_", end), **data})


def at(text):
    return dt_util.as_utc(
        datetime.fromisoformat(text).replace(tzinfo=dt_util.get_default_time_zone())
    )


@pytest.fixture
def names(room):
    def check(plan, text):
        current, following, when = resolve(room.hass, plan, at(text))
        return (
            current and current.name,
            following and following.name,
            when and dt_util.as_local(when).strftime("%d. %H:%M"),
        )

    return check


async def test_gap_and_midnight(names):
    plan = [segment("Nacht", "22:00", "06:00"), segment("Abend", "18:00", "21:00")]
    assert names(plan, "2026-12-16T12:00") == (None, "Abend", "16. 18:00")
    assert names(plan, "2026-12-16T20:00") == ("Abend", None, "16. 21:00")
    assert names(plan, "2026-12-16T21:30") == (None, "Nacht", "16. 22:00")
    assert names(plan, "2026-12-17T05:59") == ("Nacht", None, "17. 06:00")


async def test_overlap_later_start_wins(names):
    plan = [segment("Film", "20:00", "22:00"), segment("Tag", "00:00", "00:00")]
    assert names(plan, "2026-12-16T19:00") == ("Tag", "Film", "16. 20:00")
    assert names(plan, "2026-12-16T21:00") == ("Film", "Tag", "16. 22:00")
    assert names(plan[1:], "2026-12-16T21:00") == ("Tag", None, None)


async def test_night_belongs_to_first_day(names):
    plan = [segment("Party", "20:00", "02:00", days=["sat"])]
    assert names(plan, "2026-12-20T01:00")[0] == "Party"
    assert names(plan, "2026-12-19T01:00")[0] is None


async def test_sunset_after_end_is_skipped(names):
    plan = [segment("Abend", "sunset", "18:00")]
    assert names(plan, "2026-12-16T17:00")[0] == "Abend"
    assert names(plan, "2026-06-16T23:00")[0] is None
    assert names(plan, "2026-06-17T12:00")[0] is None


def test_old_plan_gets_ends():
    plan = {
        "tag": {"time": "07:00:00"},
        "abend": {"start_type": "sunset", "offset": -30},
        "nacht": {"time": "23:00:00"},
    }
    new = with_ends(plan)
    assert new["tag"]["end_type"] == "sunset" and new["tag"]["end_offset"] == -30
    assert new["abend"]["end_time"] == "23:00:00"
    assert new["nacht"]["end_time"] == "07:00:00"
    assert with_ends(new) == {}
    work = {
        "a": {"time": "06:00:00", "days": ["mon", "tue"]},
        "b": {"time": "09:00:00", "days": ["wed"]},
    }
    assert with_ends(work) == {}

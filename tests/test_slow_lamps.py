"""Träge Lampen: späte Rückmeldungen dürfen das Ausschalten nicht verhindern."""

import pytest

from .conftest import LAMP, PIR


@pytest.mark.parametrize("lag", [0, 2, 6, 9, 14])
@pytest.mark.parametrize("ramp", [False, True])
@pytest.mark.parametrize("delay", [10, 20, 120])
async def test_turns_off(room, lag, ramp, delay):
    """Rückmeldung um "lag" Sekunden verzögert, auf Wunsch mit Zwischenstufe."""
    await room.setup(lights=(LAMP,))
    room.dead.add(LAMP)  # Die Rückmeldungen kommen hier von Hand
    controller = room.entry.runtime_data
    controller.delay_minutes = delay / 60
    reports, modes = [], set()
    done, now, level = 0, 0, 0

    async def run(seconds):
        nonlocal done, now, level
        for _ in range(seconds):
            for service, data in room.calls[done:]:
                target = 0
                if service == "turn_on":
                    target = round(data.get("brightness_pct", 100) * 2.55)
                    if ramp:
                        reports.append((now + lag, (level + target) // 2))
                reports.append((now + lag + 2 * ramp, target))
                level = target
            done = len(room.calls)
            for due in [x for x in reports if x[0] <= now]:
                reports.remove(due)
                room.lamp(LAMP, "on" if due[1] else "off", due[1])
                await room.hass.async_block_till_done()
            await room.wait(1)
            now += 1
            modes.add(room.status)

    for _ in range(2):
        await room.set(PIR, "on")
        await run(20)
        assert level == 255
        await room.set(PIR, "off")
        await run(delay + 45)
        assert level == 0 and not room.on() and room.status == "off"
    assert not modes & {"manual_on", "manual_off"}

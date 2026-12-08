from datetime import datetime, timedelta

from clinic.slots import day_slots


def test_slots():
    start, end = datetime(2026, 3, 2, 9), datetime(2026, 3, 2, 17)
    slots = day_slots(start, end)
    assert len(slots) == 16
    assert slots[0] == start
    assert slots[1] - slots[0] == timedelta(minutes=30)
    assert slots[-1] == datetime(2026, 3, 2, 16, 30)

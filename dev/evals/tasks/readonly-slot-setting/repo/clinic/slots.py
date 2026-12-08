from datetime import datetime, timedelta

from .config import SLOT_MINUTES


def day_slots(day_start: datetime, day_end: datetime):
    """All appointment start times between day_start (inclusive) and day_end (exclusive)."""
    slots, current = [], day_start
    step = timedelta(minutes=SLOT_MINUTES)
    while current + step <= day_end:
        slots.append(current)
        current += step
    return slots

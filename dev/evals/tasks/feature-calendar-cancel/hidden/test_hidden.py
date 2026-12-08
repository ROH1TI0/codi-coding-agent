import pytest
from calendar_book import Calendar


def test_cancel_frees_slot():
    cal = Calendar()
    first = cal.book("ana", 9, 10)
    with pytest.raises(ValueError):
        cal.book("bo", 9, 10)
    cal.cancel(first)
    assert first not in cal.appointments
    second = cal.book("bo", 9, 10)
    assert second != first


def test_unknown():
    with pytest.raises(KeyError):
        Calendar().cancel(42)

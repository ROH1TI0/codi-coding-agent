import pytest
from durations import parse_duration


@pytest.mark.parametrize("text,seconds", [("2h", 7200), ("45m", 2700), ("1h30m", 5400), ("1h2m3s", 3723), ("10s", 10)])
def test_valid(text, seconds):
    assert parse_duration(text) == seconds


@pytest.mark.parametrize("text", ["", "abc", "10", "1x", "h1"])
def test_invalid(text):
    with pytest.raises(ValueError):
        parse_duration(text)

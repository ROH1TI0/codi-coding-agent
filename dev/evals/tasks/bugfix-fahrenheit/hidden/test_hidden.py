import pytest
from temperature import celsius_to_fahrenheit, fahrenheit_to_celsius


def test_conversions():
    assert fahrenheit_to_celsius(212) == pytest.approx(100)
    assert fahrenheit_to_celsius(32) == pytest.approx(0)
    assert fahrenheit_to_celsius(-40) == pytest.approx(-40)
    assert celsius_to_fahrenheit(100) == pytest.approx(212)

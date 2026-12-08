import pytest
from units.length import convert_length


def test_conversions():
    assert convert_length(1, "km", "m") == pytest.approx(1000)
    assert convert_length(1, "mi", "km") == pytest.approx(1.609344)
    assert convert_length(3, "ft", "m") == pytest.approx(0.9144)
    assert convert_length(2, "M", "Ft") == pytest.approx(6.56168, rel=1e-5)


def test_unknown():
    with pytest.raises(ValueError):
        convert_length(1, "parsec", "m")

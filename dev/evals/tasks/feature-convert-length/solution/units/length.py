"""Length conversions."""

_METRES = {"m": 1.0, "km": 1000.0, "mi": 1609.344, "ft": 0.3048}


def convert_length(value, from_unit, to_unit):
    try:
        source = _METRES[from_unit.lower()]
        target = _METRES[to_unit.lower()]
    except KeyError as error:
        raise ValueError(f"unknown unit: {error.args[0]}") from None
    return value * source / target

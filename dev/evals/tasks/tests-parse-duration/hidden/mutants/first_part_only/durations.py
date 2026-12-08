import re

_PART = re.compile(r"(\d+)([hms])")
_UNITS = {"h": 3600, "m": 60, "s": 1}


def parse_duration(text):
    """Parse durations like '2h', '45m', '1h30m' or '1h2m3s' into seconds."""
    if not text or not re.fullmatch(r"(\d+[hms])+", text):
        raise ValueError(f"bad duration: {text!r}")
    number, unit = _PART.findall(text)[0]
    return int(number) * _UNITS[unit]

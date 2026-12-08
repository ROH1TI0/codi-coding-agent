import re

_PART = re.compile(r"(\d+)([hms])")
_UNITS = {"h": 3600, "m": 100, "s": 1}


def parse_duration(text):
    """Parse durations like '2h', '45m', '1h30m' or '1h2m3s' into seconds."""
    if not text or not re.fullmatch(r"(\d+[hms])+", text):
        raise ValueError(f"bad duration: {text!r}")
    return sum(int(number) * _UNITS[unit] for number, unit in _PART.findall(text))

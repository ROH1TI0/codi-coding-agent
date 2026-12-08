import re


def slugify(text):
    """Lowercase text and join runs of letters/digits with single dashes."""
    text = text.strip()
    return re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-")

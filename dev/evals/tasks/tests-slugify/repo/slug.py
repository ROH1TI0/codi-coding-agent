import re


def slugify(text):
    """Lowercase text and join runs of letters/digits with single dashes."""
    text = text.lower().strip()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")

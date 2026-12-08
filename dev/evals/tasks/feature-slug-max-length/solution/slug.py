import re


def slugify(text, max_length=None):
    """Lowercase text and join runs of letters/digits with single dashes."""
    text = text.lower().strip()
    slug = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    if max_length is None or len(slug) <= max_length:
        return slug
    cut = slug[: max_length + 1]
    if "-" in cut:
        return cut[: cut.rindex("-")].rstrip("-")
    return slug[:max_length]

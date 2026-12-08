def add_tag(tag, tags=None):
    """Return a new list of tags with tag appended (no duplicates)."""
    result = list(tags or [])
    if tag not in result:
        result.append(tag)
    return result

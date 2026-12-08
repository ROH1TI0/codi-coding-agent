def paginate(items, page, size):
    """Return the items on a 1-indexed page."""
    if page < 1 or size < 1:
        raise ValueError("page and size must be positive")
    start = (page - 1) * size
    chunk = items[start:start + size]
    return chunk if len(chunk) == size else []

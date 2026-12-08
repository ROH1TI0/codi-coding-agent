def overlaps(a_start, a_end, b_start, b_end):
    """True if the half-open intervals [a_start, a_end) and [b_start, b_end) overlap."""
    return a_start < b_start < a_end or a_start < b_end < a_end

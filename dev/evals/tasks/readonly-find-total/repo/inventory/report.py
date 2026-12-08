def total_value(items):
    """Total stock value, rounded to cents."""
    return round(sum(item.quantity * item.unit_price for item in items), 2)


def most_valuable(items):
    return max(items, key=lambda item: item.quantity * item.unit_price, default=None)

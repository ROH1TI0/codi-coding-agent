def calculate_discount(subtotal, tier):
    """10% off orders of 100 or more, 5% more for gold tier, capped at 50."""
    discount = 0.0
    if subtotal >= 100:
        discount += subtotal * 0.10
    if tier == "gold":
        discount += subtotal * 0.05
    return min(discount, 50.0)


def process_order(order):
    """Return a priced order summary."""
    subtotal = sum(line["price"] * line["qty"] for line in order["lines"])
    discount = calculate_discount(subtotal, order.get("tier"))
    shipping = 0 if subtotal - discount >= 75 else 7.5
    total = round(subtotal - discount + shipping, 2)
    return {"subtotal": subtotal, "discount": round(discount, 2), "shipping": shipping, "total": total}

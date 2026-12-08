def process_order(order):
    """Return a priced order summary."""
    subtotal = sum(line["price"] * line["qty"] for line in order["lines"])
    discount = 0.0
    if subtotal >= 100:
        discount += subtotal * 0.10
    if order.get("tier") == "gold":
        discount += subtotal * 0.05
    if discount > 50:
        discount = 50.0
    shipping = 0 if subtotal - discount >= 75 else 7.5
    total = round(subtotal - discount + shipping, 2)
    return {"subtotal": subtotal, "discount": round(discount, 2), "shipping": shipping, "total": total}

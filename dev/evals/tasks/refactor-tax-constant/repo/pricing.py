def price_with_tax(amount):
    return round(amount * 1.0825, 2)


def tax_for(amount):
    return round(amount * 0.0825, 2)


def receipt_lines(items):
    subtotal = sum(price for _, price in items)
    return [
        f"Subtotal: {subtotal:.2f}",
        f"Tax (8.25%): {subtotal * 0.0825:.2f}",
        f"Total: {subtotal * 1.0825:.2f}",
    ]

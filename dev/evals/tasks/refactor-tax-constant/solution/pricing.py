TAX_RATE = 0.0825


def price_with_tax(amount):
    return round(amount * (1 + TAX_RATE), 2)


def tax_for(amount):
    return round(amount * TAX_RATE, 2)


def receipt_lines(items):
    subtotal = sum(price for _, price in items)
    return [
        f"Subtotal: {subtotal:.2f}",
        f"Tax ({TAX_RATE * 100:g}%): {subtotal * TAX_RATE:.2f}",
        f"Total: {subtotal * (1 + TAX_RATE):.2f}",
    ]

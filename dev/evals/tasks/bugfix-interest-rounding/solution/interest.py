from decimal import ROUND_HALF_UP, Decimal


def add_interest(balance: str, annual_rate: str, months: int) -> str:
    """Apply monthly compound interest and return the balance rounded to cents (half up)."""
    value = Decimal(balance)
    monthly = Decimal(annual_rate) / 12
    for _ in range(months):
        value = value * (1 + monthly)
    return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

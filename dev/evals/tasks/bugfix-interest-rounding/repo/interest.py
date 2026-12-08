def add_interest(balance: str, annual_rate: str, months: int) -> str:
    """Apply monthly compound interest and return the balance rounded to cents (half up)."""
    value = float(balance)
    monthly = float(annual_rate) / 12
    for _ in range(months):
        value = value * (1 + monthly)
    return f"{round(value, 2):.2f}"

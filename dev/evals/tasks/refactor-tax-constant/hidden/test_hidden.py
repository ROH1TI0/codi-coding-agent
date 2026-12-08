import pricing


def test_defaults_unchanged():
    assert pricing.TAX_RATE == 0.0825
    assert pricing.price_with_tax(100) == 108.25
    assert pricing.tax_for(100) == 8.25
    assert pricing.receipt_lines([("a", 60), ("b", 40)]) == [
        "Subtotal: 100.00", "Tax (8.25%): 8.25", "Total: 108.25"]


def test_constant_is_used(monkeypatch):
    monkeypatch.setattr(pricing, "TAX_RATE", 0.1)
    assert pricing.price_with_tax(100) == 110.0
    assert pricing.tax_for(100) == 10.0
    lines = pricing.receipt_lines([("a", 100)])
    assert lines[1].startswith("Tax (10") and lines[1].endswith("10.00")
    assert lines[2] == "Total: 110.00"

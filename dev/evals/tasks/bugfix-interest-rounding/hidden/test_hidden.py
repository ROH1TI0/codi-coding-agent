from interest import add_interest


def test_half_up_rounding():
    assert add_interest("2.675", "0", 0) == "2.68"
    assert add_interest("0.125", "0", 0) == "0.13"
    assert add_interest("100.00", "0.00", 5) == "100.00"


def test_compounding():
    assert add_interest("1000.00", "0.12", 12) == "1126.83"
    assert add_interest("500", "0.06", 1) == "502.50"

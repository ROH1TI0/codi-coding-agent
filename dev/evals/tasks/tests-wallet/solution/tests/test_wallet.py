import pytest
from wallet import Wallet


def test_deposit_and_withdraw():
    wallet = Wallet(10)
    assert wallet.deposit(5) == 15
    assert wallet.withdraw(3) == 12


def test_full_balance():
    assert Wallet(10).withdraw(10) == 0


def test_overdraft():
    with pytest.raises(ValueError):
        Wallet(10).withdraw(11)


@pytest.mark.parametrize("amount", [0, -5])
def test_non_positive(amount):
    with pytest.raises(ValueError):
        Wallet(10).withdraw(amount)
    with pytest.raises(ValueError):
        Wallet(10).deposit(amount)

import pytest
from money.ledger import Ledger
from money.service import transfer


def make():
    ledger = Ledger()
    ledger.open("a", 100)
    ledger.open("b", 0)
    return ledger


def test_success():
    ledger = make()
    transfer(ledger, "a", "b", 40)
    assert ledger.balances == {"a": 60, "b": 40}


def test_insufficient_funds_changes_nothing():
    ledger = make()
    with pytest.raises(ValueError):
        transfer(ledger, "a", "b", 500)
    assert ledger.balances == {"a": 100, "b": 0}


def test_unknown_target_changes_nothing():
    ledger = make()
    with pytest.raises(KeyError):
        transfer(ledger, "a", "zzz", 10)
    assert ledger.balances == {"a": 100, "b": 0}

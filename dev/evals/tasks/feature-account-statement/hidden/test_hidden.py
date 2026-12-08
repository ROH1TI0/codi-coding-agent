from datetime import date

from account import Account


def test_statement():
    account = Account("ana", 1000)
    account.record(date(2026, 1, 5), 100)
    account.record(date(2026, 1, 6), -250.5)
    assert account.statement() == [
        "2026-01-05  +100.00  1100.00",
        "2026-01-06  -250.50  849.50",
    ]
    assert Account("bo").statement() == []
    assert account.balance == 849.5

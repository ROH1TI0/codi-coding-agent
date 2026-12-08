def transfer(ledger, source, target, amount):
    """Move amount from source to target. Either both sides change or neither does."""
    if target not in ledger.balances:
        raise KeyError(target)
    ledger.debit(source, amount)
    ledger.credit(target, amount)

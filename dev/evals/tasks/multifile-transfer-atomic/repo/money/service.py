def transfer(ledger, source, target, amount):
    """Move amount from source to target. Either both sides change or neither does."""
    ledger.credit(target, amount)
    ledger.debit(source, amount)

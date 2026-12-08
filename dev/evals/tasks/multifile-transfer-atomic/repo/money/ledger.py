class Ledger:
    def __init__(self):
        self.balances = {}

    def open(self, account_id, opening=0):
        self.balances[account_id] = opening

    def debit(self, account_id, amount):
        if amount <= 0:
            raise ValueError("amount must be positive")
        if self.balances[account_id] < amount:
            raise ValueError("insufficient funds")
        self.balances[account_id] -= amount

    def credit(self, account_id, amount):
        if amount <= 0:
            raise ValueError("amount must be positive")
        self.balances[account_id] += amount

from dataclasses import dataclass, field
from datetime import date


@dataclass
class Account:
    owner: str
    opening_balance: float = 0.0
    transactions: list[tuple[date, float]] = field(default_factory=list)

    def record(self, when: date, amount: float):
        self.transactions.append((when, amount))

    @property
    def balance(self):
        return self.opening_balance + sum(amount for _, amount in self.transactions)

from dataclasses import dataclass


@dataclass
class Item:
    name: str
    quantity: int
    unit_price: float

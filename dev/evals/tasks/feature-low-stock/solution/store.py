class Store:
    def __init__(self):
        self._stock = {}

    def add(self, name, quantity):
        if quantity < 0:
            raise ValueError("quantity must not be negative")
        self._stock[name] = self._stock.get(name, 0) + quantity

    def remove(self, name, quantity):
        if quantity > self._stock.get(name, 0):
            raise ValueError("not enough stock")
        self._stock[name] -= quantity

    def quantity(self, name):
        return self._stock.get(name, 0)

    def low_stock(self, threshold):
        low = [(name, qty) for name, qty in self._stock.items() if qty < threshold]
        return sorted(low, key=lambda pair: (pair[1], pair[0]))

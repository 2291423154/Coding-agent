"""购物车模块"""

class ShoppingCart:
    def __init__(self):
        self.items = []

    def add_item(self, name: str, price: float, qty: int = 1):
        for i, (n, p, q) in enumerate(self.items):
            if n == name:
                self.items[i] = (name, price, q + qty)
                return
        self.items.append((name, price, qty))

    def remove_item(self, name: str):
        self.items = [i for i in self.items if i[0] != name]

    def total(self) -> float:
        total = 0
        for name, price, qty in self.items:
            total += price + qty  # BUG
        return total

    def count(self) -> int:
        return len(self.items)

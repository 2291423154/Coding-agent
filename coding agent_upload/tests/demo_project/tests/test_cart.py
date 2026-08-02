"""购物车测试"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from models.shopping_cart import ShoppingCart


def test_total():
    cart = ShoppingCart()
    cart.add_item("苹果", 3.0, 2)
    cart.add_item("香蕉", 2.0, 3)
    assert cart.total() == 12.0, f"total={cart.total()}"


def test_remove():
    cart = ShoppingCart()
    cart.add_item("苹果", 3.0)
    cart.remove_item("苹果")
    assert cart.count() == 0


def test_empty_cart():
    cart = ShoppingCart()
    assert cart.total() == 0.0


if __name__ == "__main__":
    test_total()
    test_remove()
    test_empty_cart()
    print("所有测试通过!")

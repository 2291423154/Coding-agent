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


def test_add_item_merge_qty():
    """同名商品应合并数量，而不是新增条目"""
    cart = ShoppingCart()
    cart.add_item("苹果", 3.0, 2)
    cart.add_item("苹果", 3.0, 3)    # 同名，合并
    assert cart.count() == 1, f"count={cart.count()}"
    # 验证合并后的数量为 2+3=5
    name, price, qty = cart.items[0]
    assert qty == 5, f"qty={qty}"


if __name__ == "__main__":
    test_total()
    test_remove()
    test_empty_cart()
    test_add_item_merge_qty()
    print("所有测试通过!")

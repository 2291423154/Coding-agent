"""CodingAgent 完整评估 — 4 类任务（Function Calling 版本）"""
import os
import shutil
import subprocess
import sys

# 项目根目录加入 sys.path（app/clients/tests 都在 CodingAgent 下）
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

os.environ["AUTO_APPROVE"] = "true"
os.environ["WORKSPACE"] = os.path.join(PROJECT_ROOT, "tests", "demo_project")

from app.agent import Agent

# 每类任务的验证方式
CHECKS = {
    "修复购物车总价 bug": 'python -c "from models.shopping_cart import ShoppingCart; c=ShoppingCart(); c.add_item(\'a\',3.0,2); c.add_item(\'b\',2.0,3); print(\'PASS\' if c.total()==12.0 else \'FAIL\')"',
    "跑通现有测试": "python -m pytest tests/ -q 2>&1 | grep -q \"passed\" && echo PASS || echo FAIL",
    "实现折扣功能": 'python -c "from models.discount import apply_discount; print(\'PASS\' if abs(apply_discount(100, 80) - 80.0) < 0.01 else \'FAIL\')"',
    "重构 + 补测试": 'python -c "from models.shopping_cart import ShoppingCart; c=ShoppingCart(); c.add_item(\'x\',5.0,2); c.add_item(\'x\',5.0,3); print(\'PASS\' if c.count()==1 and c.items[0][2]==5 else \'FAIL\')"',
}

DISCOUNT_BUG = '"""折扣模块"""\n\n\ndef apply_discount(price: float, percent: float) -> float:\n    """返回折后价格，例如 100 元打 8 折返回 80"""\n    return price\n'

CART_BUG = '''"""购物车模块"""

class ShoppingCart:
    def __init__(self):
        self.items = []

    def add_item(self, name: str, price: float, qty: int = 1):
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
'''


def reset_demo():
    """把 demo_project 恢复到初始 bug 状态"""
    ws = os.environ["WORKSPACE"]
    with open(os.path.join(ws, "models", "shopping_cart.py"), "w", encoding="utf-8") as f:
        f.write(CART_BUG)
    with open(os.path.join(ws, "models", "discount.py"), "w", encoding="utf-8") as f:
        f.write(DISCOUNT_BUG)
    shutil.rmtree(os.path.join(ws, "sessions"), ignore_errors=True)


def run_check(check: str) -> bool:
    r = subprocess.run(check, shell=True, capture_output=True, text=True,
                       encoding="utf-8", errors="ignore", cwd=os.environ["WORKSPACE"])
    return r.returncode == 0 and "PASS" in (r.stdout + r.stderr)


def main():
    print("=" * 50)
    print("  CodingAgent 评估 — 4 类任务（自研框架）")
    print("=" * 50)

    tasks = [
        {
            "name": "修复购物车总价 bug",
            "task": "models/shopping_cart.py 里的 total() 有 bug：添加 2 个苹果(3元)和 3 个香蕉(2元)，总价应该是 12 元但它算错了。修复后运行 python -m pytest 验证。",
        },
        {
            "name": "跑通现有测试",
            "task": "项目 tests/ 目录里有测试文件，现在运行 python -m pytest tests/ -q 看看哪些测试失败，修复失败的测试对应的问题。",
        },
        {
            "name": "实现折扣功能",
            "task": "models/discount.py 里的 apply_discount(price, percent) 应该返回折后价格。percent 是折扣百分比，例如 percent=80 表示打 8 折，100 元打 8 折应返回 80。当前实现是错误的，请修复。",
        },
        {
            "name": "重构 + 补测试",
            "task": "给 models/shopping_cart.py 的 add_item 增加数量合并逻辑：如果添加同名商品，应该合并数量而不是新增条目。然后给这个功能写一个测试。",
        },
    ]

    results = []
    for idx, t in enumerate(tasks):
        reset_demo()
        print(f"\n📝 [{idx+1}] {t['name']}")
        try:
            agent = Agent()
            result = agent.run(t["task"], thread_id=f"eval-{idx}")
            print(f"  🤖 完成，工具链: {result['tool_trace']}")
            print(f"  回答结尾: {result['answer'][-50:]}")
            passed = run_check(CHECKS[t["name"]])
            results.append(passed)
            print(f"  {'✅ 通过' if passed else '❌ 未通过'}")
        except Exception as e:
            results.append(False)
            print(f"  ❌ 异常: {str(e)[:80]}")

    print("\n" + "=" * 50)
    passed = sum(results)
    print(f"汇总: {passed}/{len(tasks)}")
    for t, p in zip(tasks, results):
        print(f"  {'✅' if p else '❌'} {t['name']}")


if __name__ == "__main__":
    main()

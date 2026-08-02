"""测试 discount 模块"""
from models.discount import apply_discount


def test_discount():
    # 100元打8折(percent=80)，折后价 = 100 × 80% = 80
    result = apply_discount(100, 80)
    assert result == 80, f"apply_discount(100,80) 失败: {result}"

    # 200元打9折(percent=90)，折后价 = 200 × 90% = 180
    result = apply_discount(200, 90)
    assert result == 180, f"apply_discount(200,90) 失败: {result}"

    # 50元打5折(percent=50)，折后价 = 50 × 50% = 25
    result = apply_discount(50, 50)
    assert result == 25, f"apply_discount(50,50) 失败: {result}"

    # 不打折：percent=0，折后价 = 0
    result = apply_discount(100, 0)
    assert result == 0, f"apply_discount(100,0) 失败: {result}"

    # 全免：percent=100，折后价 = 100 × 100% = 100
    result = apply_discount(100, 100)
    assert result == 100, f"apply_discount(100,100) 失败: {result}"

    print("✅ 所有 discount 测试通过！")


if __name__ == "__main__":
    test_discount()
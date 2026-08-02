def calculate_average(numbers):
    """计算列表平均值"""
    total = sum(numbers)
    count = len(numbers)
    return total / count


def find_max(numbers):
    """找到最大值"""
    max_num = float('-inf')  # 初始化为负无穷，确保任何数都比它大
    for n in numbers:
        if n > max_num:
            max_num = n
    return max_num


if __name__ == "__main__":
    data = [3, -5, 7, 2, -1]
    print(f"平均值: {calculate_average(data)}")
    print(f"最大值: {find_max(data)}")  # bug: 全负数时会返回 0

"""格式化模块"""


def format_currency(amount):
    return f"${amount:.2f}"


def format_percent(rate):
    return f"{rate * 100:.1f}%"

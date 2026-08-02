from utils.calculator import add, subtract
from utils.formatter import format_currency


def main():
    result = add(5, 3)
    print(f"5 + 3 = {result}")
    print(format_currency(19.99))


if __name__ == "__main__":
    main()

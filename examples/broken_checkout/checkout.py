"""Broken checkout — discount returns 150% of subtotal above 1000."""


def calculate_discount(subtotal: float) -> float:
    if subtotal > 1000:
        return subtotal * 1.5  # bug: should be 0.15
    return subtotal * 0.1


def checkout(cart: list[dict]) -> float:
    subtotal = sum(item["price"] for item in cart)
    discount = calculate_discount(subtotal)
    total = subtotal - discount
    return total


def main() -> None:
    cart = [
        {"name": "laptop", "price": 900.0},
        {"name": "dock", "price": 300.0},
    ]
    total = checkout(cart)
    if total <= 0:
        raise AssertionError(f"Expected a positive checkout total, got {total}")
    print(f"total={total}")


if __name__ == "__main__":
    main()

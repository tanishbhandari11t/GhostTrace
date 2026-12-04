"""Demo app for pytest + GhostTrace."""


def calculate_discount(subtotal: float) -> float:
    if subtotal > 1000:
        return subtotal * 1.5  # bug: should be 0.15
    return subtotal * 0.1


def checkout(cart: list[dict]) -> float:
    subtotal = sum(item["price"] for item in cart)
    discount = calculate_discount(subtotal)
    total = subtotal - discount
    return total

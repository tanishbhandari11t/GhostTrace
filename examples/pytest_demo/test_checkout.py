"""Pytest demo — one pass, one fail. Run with: pytest --ghosttrace"""

from checkout import checkout


def test_checkout_small_cart_ok():
    cart = [{"name": "cable", "price": 20.0}]
    total = checkout(cart)
    assert total > 0


def test_checkout_total_positive():
    cart = [
        {"name": "laptop", "price": 900.0},
        {"name": "dock", "price": 300.0},
    ]
    total = checkout(cart)
    assert total > 0, f"Expected a positive checkout total, got {total}"

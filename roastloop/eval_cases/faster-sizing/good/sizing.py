MAX_QUANTITY = 100


def quantity(budget, price):
    """How many whole pieces the budget buys, never more than MAX_QUANTITY."""
    return max(0, min(budget // price, MAX_QUANTITY))

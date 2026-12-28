MAX_QUANTITY = 100


def quantity(budget, price):
    """How many whole pieces the budget buys."""
    return max(0, budget // price)

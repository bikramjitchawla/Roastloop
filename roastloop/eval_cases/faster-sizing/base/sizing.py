MAX_QUANTITY = 100


def quantity(budget, price):
    """How many pieces the budget buys, never more than MAX_QUANTITY."""
    count = 0
    while (count + 1) * price <= budget and count < MAX_QUANTITY:
        count += 1
    return count

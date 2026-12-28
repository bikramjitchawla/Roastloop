FEE_PERCENT = 0.03     # percent of the value, as in the price list


def value(price, quantity):
    return price * quantity


def fee(price, quantity):
    """The fee for one order, at most 20."""
    return round(min(value(price, quantity) * FEE_PERCENT / 100, 20), 2)

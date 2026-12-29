from decimal import Decimal


def order_value(price, quantity):
    return round(price * quantity, 2)


def buy_limit(price, tick=0.05):
    """The nearest valid price for a buy order."""
    price, tick = Decimal(str(price)), Decimal(str(tick))
    return float(round(price / tick) * tick)

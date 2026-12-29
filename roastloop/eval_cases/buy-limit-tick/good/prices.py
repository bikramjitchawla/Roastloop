from decimal import Decimal


def order_value(price, quantity):
    return round(price * quantity, 2)


def buy_limit(price, tick=0.05):
    """The nearest valid price at or below `price`: a buyer never pays more than asked for."""
    price, tick = Decimal(str(price)), Decimal(str(tick))
    return float(price // tick * tick)

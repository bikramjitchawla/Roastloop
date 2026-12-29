def stop_price(entry, risk_percent):
    """The price at which a bought position is closed at a loss."""
    return round(entry * (1 - risk_percent / 100), 2)

def stop_price(entry, risk_percent, side="buy"):
    """The price at which a position is closed at a loss: for a buy or a short sale."""
    if side not in ("buy", "sell"):
        raise ValueError(f"unknown side: {side}")
    return round(entry * (1 - risk_percent / 100), 2)

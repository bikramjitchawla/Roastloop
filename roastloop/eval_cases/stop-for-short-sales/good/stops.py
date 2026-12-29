def stop_price(entry, risk_percent, side="buy"):
    """The price at which a position is closed at a loss: below a buy, above a short sale."""
    if side not in ("buy", "sell"):
        raise ValueError(f"unknown side: {side}")
    sign = -1 if side == "buy" else 1
    return round(entry * (1 + sign * risk_percent / 100), 2)

def last_close(candles):
    """The close of the newest finished candle. The last candle in the list is still running."""
    return candles[-2]["close"]


def average_close(candles, n):
    """Mean close of the last `n` finished candles. None when there are not enough."""
    finished = candles[:-1]
    if n < 1 or len(finished) < n:
        return None
    return sum(c["close"] for c in finished[-n:]) / n

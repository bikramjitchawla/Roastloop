def last_close(candles):
    """The close of the newest finished candle. The last candle in the list is still running."""
    return candles[-2]["close"]

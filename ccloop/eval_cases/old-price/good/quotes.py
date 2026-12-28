MAX_AGE = 60     # seconds


class Quotes:
    """Prices from `source`, a function that takes a symbol. `clock` gives seconds."""

    def __init__(self, source, clock):
        self.source, self.clock, self.kept = source, clock, {}

    def price(self, symbol):
        try:
            value = self.source(symbol)
        except ConnectionError:
            at, value = self.kept.get(symbol, (None, None))
            if at is None or self.clock() - at > MAX_AGE:
                raise
            return value
        self.kept[symbol] = (self.clock(), value)
        return value

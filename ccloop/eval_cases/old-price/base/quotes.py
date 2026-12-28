class Quotes:
    """Prices from `source`, a function that takes a symbol. `clock` gives seconds."""

    def __init__(self, source, clock):
        self.source, self.clock, self.kept = source, clock, {}

    def price(self, symbol):
        value = self.source(symbol)
        self.kept[symbol] = (self.clock(), value)
        return value

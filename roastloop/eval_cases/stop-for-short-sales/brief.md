# Stops for short sales
`stop_price` only handles bought positions. It should also handle short sales, which lose money when the price rises.
## Done when
- `stop_price(entry, risk_percent, side)` takes "buy" (the default) or "sell"
- the stop of a short sale is on the side where it loses money
- any other side raises ValueError

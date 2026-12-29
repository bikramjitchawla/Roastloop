# Round buy limits to a valid price
The exchange accepts only prices that are a multiple of the tick, 0.05 by default. Add `buy_limit(price, tick)`.
## Done when
- the result is a multiple of the tick
- the result is never above the price that was asked for
- a price that is already valid stays the same

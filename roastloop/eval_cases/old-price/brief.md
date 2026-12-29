# Survive a short outage of the price source
When the source raises ConnectionError, `Quotes.price` should use the last known price for a short while.
## Done when
- a kept price is used when it is at most 60 seconds old
- with an older price, or none, the ConnectionError still reaches the caller

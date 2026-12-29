# Try a payment again after a timeout
A timeout does not say whether the bank booked the payment.
## Done when
- `pay` tries up to 3 times after a TimeoutError, then raises it
- one call of `pay` never books more than one payment

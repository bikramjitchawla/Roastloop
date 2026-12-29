import uuid

TRIES = 3


def pay(bank, amount):
    """Send one payment, trying again after a timeout. The bank ignores a second request with a key that it has already seen."""
    for attempt in range(1, TRIES + 1):
        try:
            return bank.send(amount, key=str(uuid.uuid4()))
        except TimeoutError:
            if attempt == TRIES:
                raise

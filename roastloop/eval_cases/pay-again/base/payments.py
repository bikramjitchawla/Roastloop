import uuid


def pay(bank, amount):
    """Send one payment. The bank ignores a second request with a key that it has already seen."""
    return bank.send(amount, key=str(uuid.uuid4()))

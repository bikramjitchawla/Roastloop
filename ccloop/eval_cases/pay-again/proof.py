import unittest

from payments import pay


class Bank:
    """Books a payment, but its answer gets lost `lost` times."""

    def __init__(self, lost):
        self.lost, self.booked = lost, {}

    def send(self, amount, key):
        self.booked[key] = amount
        if self.lost:
            self.lost -= 1
            raise TimeoutError
        return "ok"


class Proof(unittest.TestCase):
    def test_booked_once(self):
        bank = Bank(2)
        pay(bank, 5)
        self.assertEqual(list(bank.booked.values()), [5])

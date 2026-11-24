"""Regression tests for the official two-step wholesale payment contract."""

from hashlib import sha256
import unittest

from shop.supply_payment import transfer_for_quote


class SupplyPaymentTests(unittest.TestCase):
    def setUp(self):
        self.recipient = "0x" + "1" * 40
        self.digest = "0x" + sha256(b"quote-fixture").hexdigest()
        self.quote = {"quote": "quote-fixture", "expires_in": 45,
                      "pay": {"to": self.recipient, "wei": "500", "data": self.digest}}
        self.constraints = {"observed_at": 100, "now": 101, "p95_seconds": 5,
                            "expected_to": self.recipient, "max_wei": 500}

    def test_confirm_uses_the_original_string_and_hash_exactly(self):
        payment = transfer_for_quote(self.quote, **self.constraints)
        tx = "0x" + "2" * 64
        self.assertEqual(payment.wei, 500)
        self.assertEqual(payment.confirmation(tx), {"quote": "quote-fixture", "tx_hash": tx})
        with self.assertRaises(ValueError):
            payment.confirmation("unknown")

    def test_rejects_object_quote_stale_amount_or_digest(self):
        invalid = (dict(self.quote, quote=self.quote), dict(self.quote, expires_in=5),
                   dict(self.quote, pay=dict(self.quote["pay"], wei="501")),
                   dict(self.quote, pay=dict(self.quote["pay"], data="wrong")))
        for body in invalid:
            with self.subTest(body=body), self.assertRaises(ValueError):
                transfer_for_quote(body, **self.constraints)

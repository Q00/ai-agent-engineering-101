from pathlib import Path
from runpy import run_path
import unittest
from unittest.mock import Mock


sign_checkout = run_path(str(Path(__file__).resolve().parents[1] / "checkout_policy.py"))["sign_checkout"]


class SigningPolicyTests(unittest.TestCase):
    def setUp(self):
        self.kit = Mock()
        self.unit = {"unit": "u1", "sku": "apple", "cost": 90_000}
        self.payload = {"unit": "u1", "item": "apple", "price": 101_848, "currency": "credits"}

    def test_signs_only_at_or_above_route_floor(self):
        for route, rate, fee, floor in [("customer", 0, 0, 99_900), ("agent", 100, 210, 101_848)]:
            with self.subTest(route=route):
                self.kit.reset_mock()
                self.payload["price"] = floor - 1
                with self.assertRaises(ValueError):
                    sign_checkout(self.kit, self.payload, self.unit, route, rate, fee)
                self.kit.sign_jwt.assert_not_called()
                self.payload["price"] = floor
                result = sign_checkout(self.kit, self.payload, self.unit, route, rate, fee)
                self.kit.sign_jwt.assert_called_once_with(self.payload, "shop")
                self.assertIs(result, self.kit.sign_jwt.return_value)

    def test_unverified_mismatched_or_invalid_inputs_never_sign(self):
        for unit, payload, route, rate, fee in [
            (self.unit, self.payload, None, 100, 210),
            ({**self.unit, "cost": None}, self.payload, "agent", 100, 210),
            ({**self.unit, "unit": "other"}, self.payload, "agent", 100, 210),
            (self.unit, {**self.payload, "item": "pear"}, "agent", 100, 210),
            (self.unit, {**self.payload, "currency": "tOKRW"}, "agent", 100, 210),
            (self.unit, self.payload, "agent", None, 210),
            (self.unit, self.payload, "agent", 100, None),
            (self.unit, self.payload, "agent", 100, 211),
            (self.unit, {**self.payload, "price": 101848.9}, "agent", 100, 210),
        ]:
            with self.subTest(unit=unit, payload=payload, route=route, rate=rate, fee=fee):
                with self.assertRaises(ValueError):
                    sign_checkout(self.kit, payload, unit, route, rate, fee)
                self.kit.sign_jwt.assert_not_called()

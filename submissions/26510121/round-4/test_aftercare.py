import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from shop.aftercare import discount_option, review_draft, support_route
from shop.policy import Market
from shop.store import Store


class AftercareTests(unittest.TestCase):
    def setUp(self):
        self.market = Market("4", 100, 200, 500, 100, 210, 100_000, 0, 10_000)

    def discount(self, **kwargs):
        cost = kwargs.pop("landed_cost", 7000)
        return discount_option(self.market, now=110, regular_price=10000, landed_cost=cost, **kwargs)

    def test_discount_requires_real_margin_and_budget_evidence_at_start(self):
        self.assertIsNone(self.discount())
        self.assertIsNone(self.discount(budget=9400))
        self.assertIsNone(self.discount(budget=9700, landed_cost=9300))
        result = self.discount(budget=9700, sale_costs=100)
        self.assertEqual((result.price, result.cash_margin), (9500, 2095))
        self.assertEqual(result.basis, "stated_budget_between_prices")

    def test_required_conversion_uplift_is_based_on_real_cash_margin(self):
        self.assertIsNone(self.discount(regular_probability=Fraction(1, 2), discounted_probability=Fraction(3, 5)))
        result = self.discount(regular_probability=Fraction(1, 2), discounted_probability=Fraction(13, 20))
        self.assertEqual(result.relative_lift_floor, Fraction(2690, 2195))

    def test_review_is_once_after_verified_sale_and_fulfillment(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / "store.sqlite")
            store.initialize()
            common = {"epoch": "4", "receipt": "r1", "now": 110}
            self.assertIsNone(review_draft(store, **common, fulfilled=True))
            store.open_operation("op", "4", "sale", "session", "offer", 150, 100, ("unit",))
            store.pending("op", 105)
            store.complete("op", "r1", 9195, 108)
            self.assertIsNone(review_draft(store, **common, fulfilled=False))
            self.assertIsNone(review_draft(store, **common, fulfilled=True, open_issue=True))
            self.assertIn("실제 경험", review_draft(store, **common, fulfilled=True))
            self.assertIsNone(review_draft(store, **common, fulfilled=True))

    def test_paid_unsettled_case_checks_original_payment_first(self):
        self.assertEqual(support_route(payment_verified=False, settled=False, issue_reported=True),
                         "request_or_verify_original_transaction")
        self.assertEqual(support_route(payment_verified=True, settled=False, issue_reported=True),
                         "reconcile_original_checkout_and_payment")
        self.assertEqual(support_route(payment_verified=True, settled=True, issue_reported=True, warranty_valid=True),
                         "review_promised_warranty")


if __name__ == "__main__":
    unittest.main()

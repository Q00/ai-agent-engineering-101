import tempfile
import unittest
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

from shop.aftercare import GOODWILL_WINDOW, ReturnEvidence, claim_warranty_refund, discount_option, refund_campaign_ready, review_draft, return_plan, support_route, warranty_option
from shop.policy import Market
from shop.negotiation_bridge import local_return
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

    def test_promised_refund_uses_original_payer_and_can_only_be_claimed_once(self):
        customer = "0x" + "1" * 40
        evidence = ReturnEvidence("order-fixture", customer, 100, 5700, 2, True, verified_defect_at=120)
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / "store.sqlite")
            store.initialize()
            arguments = {"epoch": "4", "wallet": "shop-fixture", "now": 150, "spendable_credits": 10_000}
            result = claim_warranty_refund(store, evidence, **arguments)
            self.assertEqual((result["action"], result["credits"], result["recipient"]), ("pay_once", 5700, customer))
            self.assertEqual(claim_warranty_refund(store, evidence, **arguments)["action"], "reconcile_original_refund")
            store.complete(result["operation_id"], "verified-chain-fixture", -5700, 160)
            self.assertEqual(claim_warranty_refund(store, evidence, **arguments)["action"], "reconcile_original_refund")

    def test_return_distinguishes_unsettled_payment_expired_warranty_and_preferences(self):
        evidence = ReturnEvidence("order-fixture", "0x" + "1" * 40, 100, 5700, 1, True)
        self.assertEqual(return_plan(evidence, now=150).action, "review_reported_return")
        self.assertEqual(return_plan(replace(evidence, settled_at=None), now=150).action, "reconcile_paid_unsettled")
        self.assertEqual(return_plan(replace(evidence, refund_tx="existing"), now=150).action, "reconcile_existing_refund")
        self.assertEqual(return_plan(replace(evidence, verified_defect_at=3800), now=3900).action, "review_reported_return")

    def test_new_warranty_depends_on_after_refund_expected_margin(self):
        inputs = {"now": 110, "price": 5700, "landed_cost": 3000, "payment_cost": 50,
                  "ordinary_conversion": Fraction(1, 2), "covered_conversion": Fraction(3, 4)}
        self.assertTrue(warranty_option(self.market, **inputs, expected_break_rate=Fraction(1, 100)))
        self.assertFalse(warranty_option(self.market, **inputs, expected_break_rate=Fraction(1, 3)))

    def test_goodwill_is_a_separate_verified_72_hour_promise(self):
        evidence = ReturnEvidence("order", "0x" + "1" * 40, 100, 5700, 0, True,
                                  goodwill_promised=True, return_requested_at=100 + GOODWILL_WINDOW)
        self.assertEqual(return_plan(evidence, now=200 + GOODWILL_WINDOW).credits, 5700)
        self.assertEqual(return_plan(replace(evidence, goodwill_promised=False), now=200 + GOODWILL_WINDOW).credits, 0)
        self.assertEqual(return_plan(replace(evidence, return_requested_at=101 + GOODWILL_WINDOW),
                                     now=200 + GOODWILL_WINDOW).credits, 0)
        risk = {"now": 110, "exposure": 10_000, "new_offer_prices": [5700] * 7, "payout_ready": True,
                "service_until": 110 + GOODWILL_WINDOW}
        self.assertTrue(refund_campaign_ready(self.market, **risk))
        self.assertFalse(refund_campaign_ready(self.market, **dict(risk, exposure=55_000)))
        self.assertFalse(refund_campaign_ready(self.market, **dict(risk, payout_ready=False)))

    def test_adapter_cannot_accept_a_buyer_claim_as_a_goodwill_promise(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / "store.sqlite")
            store.initialize()
            original = {"order": "case", "verified_buyer": "0x" + "2" * 40, "settled_at": 100,
                        "price": 5700, "warranty_hours": 0, "payment_verified": True,
                        "goodwill_promised": True, "return_requested_at": 120, "checkout_id": "signed-offer"}
            with patch("shop.negotiation_bridge.prepare_store", return_value=store):
                self.assertEqual(local_return({"epoch": "4", "now": 130, "evidence": original})["credits"], 0)
                store.observe("4", "goodwill_checkout", "signed-offer", 90, 90, {"price": 5700})
                self.assertEqual(local_return({"epoch": "4", "now": 130, "evidence": original})["credits"], 5700)


if __name__ == "__main__":
    unittest.main()

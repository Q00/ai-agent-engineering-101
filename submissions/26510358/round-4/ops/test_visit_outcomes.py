"""Return-visit evidence using anonymized conversations and ledger rows."""
import unittest
from datetime import datetime

from visit_outcomes import DAY, KST, visit_metrics

NOW = datetime(2026, 12, 2, 20, tzinfo=KST).timestamp()
BUYER = "손님-0001"
SHOP = "https://shop.example"
SKEW = 154


def inquiry(age, text, unit=None, context="visit"):
    return {"at": NOW - age, "buyer": BUYER, "text": text, "context_id": context,
            "co": [{"unit": unit}] if unit else []}


def settle(age, unit="u-rice", order="o-rice", buyer=BUYER, shop=SHOP):
    return {"kind": "settle", "ts": NOW - age - SKEW,
            "data": {"shop": shop, "buyer": buyer, "unit": unit, "order": order}}


def measure(rows, ledger=(), skew=SKEW):
    first_day = inquiry(2 * DAY, "재고 있나요?", context="first-day")
    m = visit_metrics([*reversed(rows), first_day], ledger, skew, NOW, SHOP)
    assert sum(m["return_day_outcomes"].values()) == m["return_days"]
    return m


class VisitOutcomeTest(unittest.TestCase):
    def test_first_purpose_later_support_and_matching_sale(self):
        support = inquiry(200, "서명이 안 맞아 재발급 부탁합니다.")
        rows = [inquiry(600, "쌀 재고 있나요?", "u-rice"), support, support]
        m = measure(rows, [settle(10), settle(10)])
        self.assertEqual((m["shopping"], m["support_anytime_days"], m["support_later_only_days"],
                          m["repeat_support_days"]), (1, 1, 1, 0))
        self.assertEqual(m["return_day_outcomes"]["settled_after_last_support"], 1)

    def test_other_transaction_buyer_shop_and_earlier_sale_do_not_resolve(self):
        rows = [inquiry(300, "재고 있나요?", "u-rice"), inquiry(200, "서명 실패, 재발급 부탁해요.", "u-other"),
                inquiry(100, "o-rice 서명 오류가 계속됩니다.")]
        ledger = [settle(50, "u-other", "o-other"), settle(130), settle(10, buyer="가게-0002"),
                  settle(10, shop="https://elsewhere")]
        m = measure(rows, ledger)
        self.assertEqual(m["return_day_outcomes"]["repeated_support_unconfirmed"], 1)
        self.assertEqual(m["last_support_in_ledger_window_days"], 1)
        self.assertEqual(m["return_day_outcomes"]["settled_after_last_support"], 0)

    def test_refund_request_cannot_be_resolved_by_a_sale(self):
        m = measure([inquiry(200, "o-rice 환불 요청합니다.")], [settle(0)])
        self.assertEqual(m["support"], 1)
        self.assertEqual(m["return_day_outcomes"]["support_unconfirmed"], 1)

    def test_missing_context_or_ambiguous_prior_cart_is_unknown(self):
        for context in ("else", None, "visit"):
            quoted = inquiry(300, "쌀 재고 있나요?", "u-rice")
            if context == "visit":
                quoted["co"].append({"unit": "u-tea"})
            with self.subTest(context=context):
                m = measure([quoted, inquiry(200, "재발급 부탁합니다.", "u-rice", context)], [settle(0)])
                self.assertEqual(m["return_day_outcomes"]["support_unconfirmed"], 1)

    def test_without_a_ledger_or_clock_offset_counts_purpose_only(self):
        rows = [inquiry(200, "o-rice 서명 오류")]
        for ledger, skew in (([], SKEW), ([settle(0)], None), ([settle(DAY + 1)], SKEW)):
            with self.subTest(ledger=ledger, skew=skew):
                m = measure(rows, ledger, skew)
                self.assertEqual(m["settlement_ledger"]["observed_from"], None)
                self.assertEqual(m["return_day_outcomes"]["support_unconfirmed"], 1)

    def test_same_sale_not_counted_across_visits(self):
        m = measure([inquiry(DAY + 100, "o-rice 서명 실패"), inquiry(200, "쌀 재고 있나요?", "u-rice")],
                    [settle(0)])
        self.assertEqual(m["return_days"], 2)
        self.assertEqual(m["return_day_outcomes"]["settled_without_support"], 1)
        self.assertEqual(m["return_day_outcomes"]["support_unconfirmed"], 1)

    def test_checkout_alone_does_not_prove_purchase(self):
        m = measure([inquiry(200, "쌀 재고 있나요?", "u-rice")], [settle(10, "u-tea", "o-tea")])
        self.assertEqual(m["return_day_outcomes"]["settlement_unconfirmed"], 1)


if __name__ == "__main__":
    unittest.main()

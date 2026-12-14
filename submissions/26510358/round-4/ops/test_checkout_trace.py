import base64
import hashlib
import unittest

import checkout_trace as audit


def settlement(buyer, unit, token):
    digest = base64.urlsafe_b64encode(hashlib.sha256(token.encode()).digest()).decode().rstrip("=")
    return {"kind": "settle", "ts": 100, "data": {"shop": "shop", "buyer": buyer, "unit": unit, "checkout_hash": digest}}


class CheckoutTraceTest(unittest.TestCase):
    def test_selecting_a_payment_from_the_current_reply(self):
        first = {"checkout_jwt": "first", "unit": "u1"}
        second = {"checkout_jwt": "second", "unit": "u2"}
        replies = [
            dict(first, checkouts=[first]),
            {"checkouts": [first, second]},  # one buyer chose the second nested JWT explicitly
            {"sig_seller": "acp"}, {"receipt": {"sig_seller": "acp"}},
            {"checkouts": []}, {"receipt": {"order": "confirmation-only"}},
        ]
        rows = [{"claimed_from": "one", "response_data": data} for data in replies]
        result = audit.trace(rows, [settlement("one", "u2", "second")], "shop")
        self.assertEqual((result["quoted_turns"], result["without_checkout"], result["issued"]), (4, 2, 3))
        self.assertEqual((result["auto_selectable_turns"], result["selection_needed_turns"]), (3, 1))
        self.assertEqual(result["matched_receipts"], 1)
        self.assertIn("가게명으로 자동 선택 3건 · 개별 선택 필요 1건", audit.summary(result))

    def test_links_only_the_exact_receipt_and_buyer_even_after_reissue(self):
        def co(token):
            return {"checkout_jwt": token, "unit": "u", "sku": "rice", "price": 100, "grade": "B", "warranty_hours": 24}
        rows = [{"claimed_from": "one", "reply": {"data": {"checkouts": [co("old")]}}},
                {"claimed_from": "one", "text": "서명이 일치하지 않아 결제가 거절됐습니다",
                 "response_data": {"checkouts": [co("new")]}},
                {"claimed_from": "two", "response_data": co("other")},
                {"claimed_from": "three", "text": "재고만 확인해 주세요"}]
        events = [settlement("one", "u", "new"), settlement("wrongbuyer", "u", "other"),
                  settlement("two", "different", "other")]
        verify = lambda token: {"item": "rice", "unit": "u", "price": 101 if token == "other" else 100, "shop_url": "shop", "claim": "B", "warranty_hours": 24}
        result = audit.trace(rows, events, "shop", verify)
        self.assertEqual((result["issued"], result["quoted_turns"], result["without_checkout"]), (3, 3, 1))
        self.assertEqual((result["unique_receipts"], result["buyer_units"], result["matched_receipts"]), (3, 2, 1))
        self.assertEqual((result["verified"], result["field_mismatch"], result["signature_reports"]), (2, 1, 1))
        self.assertEqual(audit.trace(rows, [], "shop")["unchecked"], 3)
        self.assertEqual(audit.trace(rows, [], "shop", lambda token: None)["invalid"], 3)

import unittest
from unittest.mock import patch

import buyer_profiles
import customer_memory
import scenario_check
from visit_outcomes import SUPPORT


class ComplaintAttributionTest(unittest.TestCase):
    def test_other_shop_shopping_and_signature_report(self):
        for message in ("보증 여부도 알려주세요. 지난번 다른 가게에서 산 게 몇 시간 만에 고장 나서 확인하고 살게요.",
                        "지난번 산 게 고장 나서 새 제품을 알아보는 중이에요.",
                        "여기서 구매하면 고장 날 때 환불 요청 방법이 어떻게 되나요?", "환불 요청은 아닙니다. 새 제품이 있나요?"):
            self.assertEqual(buyer_profiles.complaint_text(message), "")
        signature = "보내주신 결제서가 가게 지갑 서명과 맞지 않아 결제할 수 없어요. 다시 발급해주세요."
        self.assertEqual(buyer_profiles.complaint_text(signature), "")
        self.assertRegex(signature, SUPPORT)

    def test_direct_refund_after_another_shop_story(self):
        claim = buyer_profiles.complaint_text("다른 가게에서 산 것도 고장 났지만, 여기서 구매한 주문 o-123은 환불해 주세요.")
        self.assertIn("o-123", claim)
        self.assertNotIn("다른 가게", claim)
        self.assertEqual(customer_memory.open_issue([], {}, {}, [(100, claim)], None, 101)["kind"], "complaint")

    def test_exception_requires_explicit_order_and_broken_evidence(self):
        claim = buyer_profiles.complaint_text("지난번 고장 난 건 주문 o-123입니다. 교환이나 환불 처리 부탁드립니다.")
        broken = [{"order": "o-123", "ts": 95, "hours_after_sale": 2, "warranty_hours": 0}]
        amounts = {"o-123": 5000}
        issue = customer_memory.open_issue(broken, {}, amounts, [(100, claim)], None, 101)
        self.assertEqual((issue["kind"], issue["order"], issue["amount"]), ("refund_review", "o-123", 5000))
        for text in ("환불해 주세요.", "환불 원합니다. 주문 o-1234"):
            self.assertEqual(customer_memory.open_issue(broken, {}, amounts, [(100, text)], None, 101)["kind"], "complaint")
        self.assertEqual(customer_memory.claims([(100, "환불 원합니다. 주문 o-1234")], broken, {}, 101)[0]["status"],
                         "unverified")
        self.assertEqual(customer_memory.open_issue([dict(broken[0], warranty_hours=24)], {}, amounts, [], None, 101)["kind"], "refund_due")

    def test_owner_decision_only_for_unproposed_verified_exception(self):
        def check(issues, posts):
            with patch.object(scenario_check, "_jsonl", return_value=posts):
                return scenario_check.g7_owner_proposal({"now": 100, "report": {"customer_memory": {"open_issues": issues}}})
        self.assertIsNone(check([{"kind": "complaint"}, {"kind": "refund_due", "order": "o-1", "amount": 10}], []))
        due = [{"kind": "refund_review", "order": "o-1", "amount": 10}]
        self.assertEqual(check(due, [{"said_first": "[제안] 주문 o-11 처리"}])["n"], 1)
        self.assertIsNone(check(due, [{"said_first": "[제안] 주문 o-1 처리"}]))


if __name__ == "__main__":
    unittest.main()

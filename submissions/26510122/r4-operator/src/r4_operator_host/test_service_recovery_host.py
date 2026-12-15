from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from service_recovery_host import RecoveryLane, canonical, conditional_witness


class RecoveryHostTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.policy = self.root / "policy.json"
        self.snapshot = self.root / "latest.json"
        self.now = 1000
        key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex("cd" * 32))  # Synthetic fixture only.
        self.public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        self.signing_key = self.root / "synthetic-signing.key"
        self.signing_key.write_bytes(bytes.fromhex("cd" * 32))
        self.signing_key.chmod(0o600)
        self.write(self.policy, {"schema": "r4-service-recovery-policy-v1", "enabled": True, "verify_key": self.public.hex()})
        self.write(self.snapshot, {"observed_at": 990, "valid_until": 1100, "units": []})
        self.lane = RecoveryLane(self.policy, self.snapshot, clock=lambda: self.now, signing_key=self.signing_key)
        self.calls = []

    def tearDown(self):
        self.temp.cleanup()

    def write(self, path, value):
        path.write_text(json.dumps(value))
        path.chmod(0o600)

    def native(self, details):
        self.calls.append(details)
        signed = {k: v for k, v in details.items() if k != "signature"}
        Ed25519PublicKey.from_public_bytes(self.public).verify(bytes.fromhex(details["signature"]), canonical(signed))
        return {"outcome": "service_recovery_granted", "reply": "다음 구매 1% 할인, 최대 1,000크레딧, 7일 안에 1회.",
                "data": {"service_recovery": {"rate_bps": 100, "max_credits": 1000, "expires_at": 605800, "uses": 1}, "right_code": "x" * 43}}

    def prepared(self, *, intent=True, count=0, complete=True, validation="verified_public_renderer", rights=None):
        delivery = self.lane.delivery(self.native, rights or {}, "same-transport-message")
        delivery.observe("trace-id", "model", {"action": "select_public_candidates", "product_inquiry": intent})
        delivery.observe("trace-id", "tool", {"action": "single_inquiry", "validation": validation,
                         "selected_count": count, "coverage": {"complete": complete, "omitted": 0},
                         "snapshot": sha256(self.snapshot.read_bytes()).hexdigest()})
        return delivery

    def answer(self):
        return {"reply": "요청 상품을 확인하지 못했습니다.", "state": "input_required", "data": {"payment_request": {"status": "not_issued"}}}

    def test_verified_miss_attaches_native_notice_and_private_right_once(self):
        delivery = self.prepared()
        original = self.answer()
        trace_copy = delivery.apply(original)
        actual_reply = delivery.apply(original)
        self.assertEqual(trace_copy, actual_reply)
        self.assertEqual(len(self.calls), 1)
        self.assertIn("다음 구매 1% 할인", actual_reply["reply"])
        self.assertEqual(actual_reply["data"]["right_code"], "x" * 43)
        self.assertNotIn("service_recovery", original["data"])

    def test_greeting_unknown_intent_hold_incomplete_lookup_or_offer_get_no_grant(self):
        for kwargs in [{"intent": False}, {"intent": None}, {"count": 1}, {"complete": False}, {"validation": "conditional_checkout_hold"}]:
            with self.subTest(kwargs=kwargs):
                answer = self.answer()
                self.assertEqual(self.prepared(**kwargs).apply(answer), answer)
        self.assertEqual(self.calls, [])

    def test_snapshot_change_or_expiry_does_not_promise_discount(self):
        delivery = self.prepared()
        self.write(self.snapshot, {"observed_at": 991, "valid_until": 1100, "units": []})
        self.assertEqual(delivery.apply(self.answer()), self.answer())
        delivery = self.prepared()
        self.now = 1101
        self.assertEqual(delivery.apply(self.answer()), self.answer())
        self.assertEqual(self.calls, [])

    def test_disabled_policy_or_ambiguous_right_cannot_issue(self):
        self.assertEqual(self.prepared(rights={"ambiguous": True}).apply(self.answer()), self.answer())
        self.write(self.policy, {"schema": "r4-service-recovery-policy-v1", "enabled": False, "verify_key": self.public.hex()})
        self.assertEqual(self.prepared().apply(self.answer()), self.answer())
        self.assertEqual(self.calls, [])

    def test_failed_native_does_not_append_success_claim(self):
        delivery = self.prepared()
        delivery.execute = lambda details: {"outcome": "service_recovery_unavailable"}
        self.assertEqual(delivery.apply(self.answer()), self.answer())

    def test_child_startup_delay_does_not_hide_a_successfully_issued_benefit(self):
        delivery = self.prepared()
        original = self.native
        def slow_native(details):
            self.now += 3
            result = original(details)
            result["data"]["service_recovery"]["expires_at"] = self.now + 604800
            return result
        delivery.execute = slow_native
        self.assertIn("service_recovery", delivery.apply(self.answer())["data"])

    def test_no_benefit_on_checkout_or_failed_response(self):
        for override in [{"data": {"checkout_jwt": "synthetic.jwt.fixture"}}, {"state": "failed"}]:
            answer = {**self.answer(), **override}
            self.assertEqual(self.prepared().apply(answer), answer)
        self.assertEqual(self.calls, [])

    def test_colliding_client_ids_do_not_deduplicate_distinct_server_dispatches(self):
        self.prepared().apply(self.answer())
        other = self.prepared()
        other.observe("different-server-trace", "customer_received", {})
        other.apply(self.answer())
        self.assertNotEqual(self.calls[0]["request_ref"], self.calls[1]["request_ref"])

    def test_model_error_cannot_turn_into_a_recovery_grant(self):
        delivery = self.prepared()
        delivery.observe("trace-id", "model_error", {"kind": "timeout"})
        self.assertEqual(delivery.apply(self.answer()), self.answer())
        self.assertEqual(self.calls, [])

    def test_native_absence_uses_fresh_public_receipt_and_keeps_coupon_one_time(self):
        evidence = {"status": "not_owned", "sku": "G00000002", "snapshot": "a" * 64,
                    "observed_at": 990, "valid_until": 1100, "complete": True}
        answer = self.answer() | {"inventory_evidence": evidence}
        witness = conditional_witness(answer, "G00000002 재고 확인 후 결제서 부탁합니다", self.now, decision={"target":{"kind":"exact_sku","sku":"G00000002"}})
        self.assertIsNotNone(witness)
        delivery = self.lane.delivery(self.native, {})
        delivery.observe("conditional-trace", "model", {"action": "conditional_product_selection", "product_inquiry": True})
        delivery.observe("conditional-trace", "tool", witness)
        self.assertIn("service_recovery", delivery.apply(answer)["data"])
        self.assertEqual(self.calls[0]["snapshot_sha256"], sha256(canonical(evidence)).hexdigest())
        delivery.apply(answer)
        self.assertEqual(len(self.calls), 1)

    def test_owned_unavailable_stale_or_unrelated_native_evidence_gets_no_coupon(self):
        base = {"status": "not_owned", "sku": "G00000002", "snapshot": "a" * 64,
                "observed_at": 990, "valid_until": 1100, "complete": True}
        for change in ({"status": "owned_unavailable"}, {"status": "available"},
                       {"valid_until": 999}, {"complete": False}, {"sku": "G00000003"}):
            self.assertIsNone(conditional_witness({"data": {"inventory_evidence": base | change}},
                                                 "G00000002", self.now))

    def test_native_no_candidate_is_not_definite_stockout(self):
        evidence = {"status": "no_candidate", "sku": None, "product_span": "공예 도구",
                    "snapshot": "a" * 64, "observed_at": 990, "valid_until": 1100, "complete": True}
        self.assertIsNotNone(conditional_witness({"inventory_evidence": evidence}, "공예 도구 찾아요", self.now, decision={"target":{"kind":"product","label":"공예 도구"},"inventory_match":"no_candidate"}))
        self.assertIsNone(conditional_witness({"inventory_evidence": evidence}, "과자 찾아요", self.now))


if __name__ == "__main__":
    unittest.main()

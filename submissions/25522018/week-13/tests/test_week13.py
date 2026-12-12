"""Standard-library unit and tampering tests."""
from __future__ import annotations
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mock_payment import Ledger, authorize_route, auth_tag, digest, route_payment, seal_contract, validate_contract, verify_receipt, make_receipt
from demo_trade import make_demo_contract, generate
from verify_trade import verify


class Week13Tests(unittest.TestCase):
    def setUp(self):
        self.wrapper = seal_contract(make_demo_contract())
        self.mandate = {"auto_limit": 5000, "trusted": ["Raksmey A2A Shop"],
                        "blocked": ["Blocked Seller"]}

    def test_autonomous_mandate(self):
        self.assertEqual(route_payment(self.wrapper, self.mandate), "auto")

    def test_requires_human_confirmation_above_cap(self):
        m = dict(self.mandate, auto_limit=1000)
        self.assertEqual(route_payment(self.wrapper, m), "confirm")

    def test_human_approval_prompt_yes_and_no(self):
        self.assertEqual(authorize_route("confirm", ask=lambda _: "y"), "approved_human")
        self.assertEqual(authorize_route("confirm", ask=lambda _: "n"), "declined_human")
        self.assertEqual(authorize_route("confirm", ask=lambda _: ""), "declined_human")
        self.assertEqual(authorize_route("reject", ask=lambda _: "y"), "rejected")

    def test_blocked_seller_is_rejected(self):
        m = dict(self.mandate, blocked=["Raksmey A2A Shop"])
        self.assertEqual(route_payment(self.wrapper, m), "reject")

    def test_untrusted_seller_requires_confirmation(self):
        m = dict(self.mandate, trusted=[])
        self.assertEqual(route_payment(self.wrapper, m), "confirm")

    def test_contract_mutation_detected(self):
        w = copy.deepcopy(self.wrapper)
        w["body"]["offer"]["total"] = 1
        with self.assertRaises(ValueError): validate_contract(w)

    def test_contract_hmac_mutation_detected(self):
        w = copy.deepcopy(self.wrapper)
        w["auth_tags"]["buyer"] = "not-a-hmac"
        with self.assertRaises(ValueError): validate_contract(w)

    def test_imbalanced_entries_refused(self):
        ledger = Ledger()
        with self.assertRaises(ValueError):
            ledger.post("txn", {"user": -100, "seller": 100, "platform": 1}, "settlement")
        self.assertEqual(ledger.entries, [])

    def test_receipt_mutation_detected(self):
        receipt = make_receipt(self.wrapper, "2026-12-01T00:00:00Z")
        receipt["fee"] += 1
        with self.assertRaises(ValueError): verify_receipt(receipt, self.wrapper, "settled")

    def test_end_to_end_and_refund_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run"
            results = generate(path)
            verified = verify(path / "trade.jsonl")
            self.assertEqual(verified["verification"], "PASS")
            self.assertEqual(verified["final_balances"], {"user":0, "seller":0,"platform":0})
            self.assertTrue(results["original_entries_preserved"])
            # A second execution must not overwrite an existing append-only record.
            with self.assertRaises(FileExistsError): generate(path)

    def test_replay_rejects_tampered_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run"
            generate(path)
            file = path / "trade.jsonl"
            records = [json.loads(x) for x in file.read_text(encoding="utf-8").splitlines()]
            records[5]["data"]["entries"][1]["delta"] = 999999
            file.write_text("\n".join(json.dumps(x) for x in records) + "\n", encoding="utf-8")
            with self.assertRaises(ValueError): verify(file)


if __name__ == "__main__": unittest.main()

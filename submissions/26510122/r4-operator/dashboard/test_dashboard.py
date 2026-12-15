"""Regression tests for evidence boundaries, failed reads and DB write protection."""
from pathlib import Path
import sqlite3
import tempfile
import unittest

from collector import aggregate, classify, event_id, is_probe, lexical_candidates, project, readonly, safe_text
from server import LOCAL_HOSTS, allowed_request


def tool(**payload):
    return {"role": "tool", "payload": payload}


def complete(**data):
    return {"role": "customer_received", "at": 30, "payload": {"state": "completed", "data": data}}


class EvidenceTests(unittest.TestCase):
    def test_proxy_host_must_be_explicit_and_does_not_allow_suffix_spoofing(self):
        hosts = LOCAL_HOSTS | {"operator.example.ts.net"}
        self.assertTrue(allowed_request("operator.example.ts.net:8766", None, "none", hosts))
        self.assertTrue(allowed_request("operator.example.ts.net:8766", "http://operator.example.ts.net:8766", "same-origin", hosts))
        self.assertFalse(allowed_request("attacker.example", None, None, hosts))
        self.assertFalse(allowed_request("operator.example.ts.net.evil.example", None, None, hosts))
        self.assertFalse(allowed_request("operator.example.ts.net:8766", "https://attacker.example", None, hosts))
        self.assertFalse(allowed_request("operator.example.ts.net:8766", None, "cross-site", hosts))
        self.assertFalse(allowed_request("attacker@operator.example.ts.net:8766", None, None, hosts))
        self.assertFalse(allowed_request("[bad", None, None, hosts))
        self.assertFalse(allowed_request("localhost:invalid", None, None, hosts))

    def test_zero_candidates_not_miscounted_as_offer(self):
        facts = classify([tool(validation="verified_public_renderer", selected_count=0, coverage={"complete": True}), complete()])
        self.assertEqual(facts["cause"], "no_candidate")
        self.assertEqual(facts["selected_count"], 0)
        self.assertEqual(facts["outcome"], "no_candidate")
        self.assertEqual(facts["inventory_match"], "no_candidate")

    def test_incomplete_search_is_not_stockout(self):
        facts = classify([tool(validation="verified_public_renderer", selected_count=0, coverage={"complete": False}), complete()])
        self.assertEqual(facts["cause"], "unclassified")

    def test_conditional_hold_takes_precedence_over_empty_candidates(self):
        facts = classify([tool(validation="conditional_checkout_hold", selected_count=0, coverage={"complete": True}), complete()])
        self.assertEqual(facts["cause"], "conditions_held")

    def test_missing_exact_sku_can_have_real_alternatives_without_hiding_absence(self):
        facts = classify([tool(validation="conditional_checkout_hold"),
            tool(action="conditional_inventory_information", validation="verified_native_absence",
                 selected_count=0, info_count=2, inventory_status="not_owned", coverage={"complete": True}), complete()])
        self.assertEqual(facts["cause"], "exact_not_owned")
        self.assertEqual(facts["selected_count"], 2)
        self.assertFalse(facts["checkout"])

    def test_info_is_visible_while_payment_conditions_remain_held(self):
        facts = classify([tool(validation="conditional_checkout_hold"),
            tool(action="conditional_inventory_information", validation="verified_native_information",
                 selected_count=1, info_count=1, inventory_status="available"), complete()])
        self.assertEqual(facts["cause"], "offered")
        self.assertIn("conditional_checkout_hold", facts["validations"])

    def test_model_classified_nonproduct_turn_is_not_a_checkout_hold(self):
        rows = [{"role":"model", "payload":{"action":"conditional_product_selection", "product_inquiry":False}},
                tool(validation="conditional_checkout_hold"), complete()]
        self.assertEqual(classify(rows)["cause"], "plain_text")

    def test_failed_tool_execution_is_not_an_unclassified_stockout(self):
        self.assertEqual(classify([tool(validation="tool_unavailable"), complete()])["cause"], "response_error")

    def test_model_timeout_before_selection_preserves_legacy_response_counts(self):
        facts = classify([
            {"role": "customer", "at": 1},
            tool(action="conditional_checkout", validation="tool_unavailable",
                 failure_stage="model", error_type="TimeoutError"),
            dict(complete(), at=34.01),
        ])
        self.assertEqual(facts["cause"], "response_error")
        self.assertEqual(facts["outcome"], "model_timeout")
        self.assertEqual(facts["failure_stage"], "model")
        self.assertEqual(facts["error_type"], "TimeoutError")
        self.assertEqual(facts["inventory_match"], "unknown")
        self.assertIsNone(facts["selected_count"])
        self.assertFalse(facts["coverage_complete"])
        self.assertFalse(facts["checkout"])
        self.assertTrue(facts["replied"])
        self.assertEqual(facts["latency_seconds"], 33.01)

    def test_failure_stage_distinguishes_invalid_model_output_and_native_errors(self):
        for stage, error, outcome in [
            ("model", "JSONDecodeError", "model_invalid_response"),
            ("decision_validation", "JSONDecodeError", "model_invalid_response"),
            ("decision_validation", "ValueError", "model_invalid_response"),
            ("model", "HTTPStatusError", "model_failed"),
            ("prepare", "TimeoutExpired", "inventory_prepare_failed"),
            ("authority", "ValueError", "decision_authority_failed"),
            ("execute", "TimeoutError", "native_tool_failed"),
            ("complete", "ValueError", "native_tool_failed"),
        ]:
            with self.subTest(stage=stage, error=error):
                facts = classify([tool(validation="tool_unavailable", failure_stage=stage, error_type=error), complete()])
                self.assertEqual((facts["outcome"], facts["failure_stage"], facts["error_type"]), (outcome, stage, error))
                self.assertEqual(facts["inventory_match"], "unknown")

    def test_unrecognized_failure_fields_are_not_exposed_to_api(self):
        facts = classify([tool(validation="tool_unavailable", failure_stage={"private": "value"},
                               error_type="arbitrary private error text"), complete()])
        self.assertEqual(facts["outcome"], "response_error")
        self.assertIsNone(facts["failure_stage"])
        self.assertIsNone(facts["error_type"])

    def test_mixed_legacy_and_detailed_counts_preserve_pending_and_stockout(self):
        timeout = classify([tool(validation="tool_unavailable", failure_stage="model", error_type="ReadTimeout"), complete()])
        no_candidate = classify([tool(validation="verified_public_renderer", selected_count=0, coverage={"complete": True}), complete()])
        pending = classify([{"role": "customer", "at": 1}])
        offer = classify([tool(validation="verified_public_renderer", selected_count=1), complete()])
        generic = classify([tool(validation="tool_unavailable"), complete()])
        self.assertEqual((pending["outcome"], pending["inventory_match"]), ("in_progress", "unknown"))
        self.assertFalse(pending["replied"])
        self.assertEqual(offer["inventory_match"], "offer_verified")
        del generic["outcome"]  # Historic snapshot without the additive outcome field.
        result = aggregate([{"at": 1, **facts} for facts in (timeout, no_candidate, pending, offer, generic)], [], 0, 60)
        self.assertEqual(result["causes"], {"response_error": 2, "no_candidate": 1, "in_progress": 1, "offered": 1})
        self.assertEqual(result["outcomes"], {"model_timeout": 1, "response_error": 1, "no_candidate": 1,
                                             "in_progress": 1, "offered": 1})
        self.assertEqual((result["requests"], result["replied"], result["offered"]), (5, 4, 1))

    def test_signed_checkout_is_not_a_settlement(self):
        facts = classify([tool(validation="signed_checkout"), complete()])
        request = {"at": 20, **facts}
        value = aggregate([request], [], 0, 60)
        self.assertEqual(value["checkout_requests"], 1)
        self.assertEqual(value["settled"], 0)
        self.assertIsNone(value["actual_profit"])

    def test_recovered_model_error_does_not_override_verified_offer(self):
        facts = classify([{"role": "model_error"}, tool(validation="verified_public_renderer", selected_count=1), complete()])
        self.assertEqual(facts["cause"], "offered")
        self.assertEqual(facts["outcome"], "offered")
        self.assertIsNone(facts["failure_stage"])

    def test_probe_exclusion_uses_verified_ref_not_customer_wording(self):
        self.assertTrue(is_probe("registered-probe", {"registered-probe"}, set()))
        self.assertTrue(is_probe("demand-excluded", set(), {event_id("demand-excluded")}))
        self.assertFalse(is_probe("customer-says-test", set(), set()))

    def test_failed_sources_have_unknown_metrics_instead_of_zero(self):
        snapshot = {"observed_at": 1000000, "requests": [], "sales": [], "probes": [], "trace_invalid_lines": 0,
                    "errors": ["실제 문의 추적", "매매·매입 장부"], "offers": [], "inventory_at": None,
                    "inventory_until": None, "demand_at": None, "demand_until": None, "finance": None,
                    "finance_at": None, "intents": [], "source_status": []}
        value = project(snapshot, 24)
        self.assertIsNone(value["current"]["requests"])
        self.assertIsNone(value["current"]["outcomes"])
        self.assertIsNone(value["current"]["settled"])
        self.assertIsNone(value["previous"]["ledger_margin"])
        self.assertEqual(value["series"], [])

    def test_equal_windows_half_open_boundaries_and_real_settlement_time(self):
        request = {"at": 60, **classify([complete()])}
        sale = {"created": 20, "settled": 80, "status": "settled", "price": 110, "cost": 100}
        prior = aggregate([request], [sale], 0, 60)
        current = aggregate([request], [sale], 60, 120)
        self.assertEqual((prior["requests"], current["requests"]), (0, 1))
        self.assertEqual((prior["checkout_rows"], current["checkout_rows"]), (1, 0))
        self.assertEqual((prior["settled"], current["settled"]), (0, 1))
        self.assertEqual(current["ledger_margin"], 10)

    def test_lexical_results_are_current_candidates_not_condition_fit(self):
        offers = [{"sku": "Gexample", "name": "표고버섯 수프", "grade": "C", "price_credits": 80}]
        self.assertEqual(lexical_candidates("생버섯", offers), [])
        self.assertEqual(len(lexical_candidates("버섯", offers)), 1)
        self.assertNotIn("conditions_verified", lexical_candidates("버섯", offers)[0])

    def test_private_identifiers_removed_from_display_fields(self):
        self.assertNotIn("0x" + "a" * 40, safe_text("0x" + "a" * 40))
        self.assertNotIn("someone@example.com", safe_text("someone@example.com"))
        self.assertEqual(len(event_id("opaque-request")), 64)

    def test_sqlite_connection_cannot_write_or_create_missing_db(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "existing.sqlite3"
            db = sqlite3.connect(path)
            db.execute("CREATE TABLE ledger (v TEXT)")
            db.commit()
            db.close()
            with readonly(path) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM ledger").fetchone()[0], 0)
                with self.assertRaises(sqlite3.OperationalError):
                    db.execute("INSERT INTO ledger VALUES ('forbidden')")
            missing = Path(directory) / "missing.sqlite3"
            with self.assertRaises(sqlite3.OperationalError):
                with readonly(missing):
                    pass
            self.assertFalse(missing.exists())


if __name__ == "__main__":
    unittest.main()

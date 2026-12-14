"""Offline examples for the owner dashboard. No market or model calls."""
import json
import unittest
from harness_outcomes import classify, result_counts


def batch(**overrides):
    result = dict(ok=True, rows=[], confirmed_total_credits=0, uncertain_total_credits=0)
    result.update(overrides)
    compact = {key:result[key] for key in ("ok", "blocked", "confirmed_total_credits",
                                          "uncertain_total_credits") if key in result}
    return dict(action="supply_batch", outcome=dict(ok=True, result=compact),
                observation=json.dumps(dict(ok=True, result=result)))


class Outcomes(unittest.TestCase):
    def test_policy_only_is_not_a_perfect_score(self):
        blocked = [batch(ok=False, blocked=b) for b in ("closed","window_or_budget","await_fresh_evidence")]
        blocked.append(batch(rows=[dict(status="blocked", reason="cost_cap_unverified")]))
        m = result_counts(blocked, "supply_batch")
        self.assertEqual((m["policy_blocked"],m["fail"],m["measured"],m["success_rate"]),(4,0,0,None))
        m = result_counts(blocked+[batch(confirmed_total_credits=10417)], "supply_batch")
        self.assertEqual((m["measured"],m["ok"],m["bought"],m["success_rate"]),(1,1,1,100.0))

    def test_errors_and_uncertainty_take_priority(self):
        calls = [batch(ok=False, blocked="batch_verification_failed"),
                 batch(ok=False, blocked="closed", error="OSError"),
                 batch(rows=[dict(status="failed",reason="prepayment_verification_failed")]),
                 batch(uncertain_total_credits=4),batch(ok=False,blocked="unresolved_prior_payment"),
                 dict(transport_ok=False, observation='{"ok":true}'),
                 dict(observation="Traceback (most recent call last):"),
                 dict(observation='{"ok":true,"result":')]
        m = result_counts(calls, "supply_batch")
        self.assertEqual((m["business_error"],m["transport_error"],m["runtime_error"]),(3,1,1))
        self.assertEqual((m["fail"],m["uncertain"],m["unknown"],m["success_rate"]),(5,2,1,0.0))

    def test_batch_detail_and_truncation(self):
        mixed = batch(rows=[dict(status="bought"),dict(status="blocked")],confirmed_total_credits=5)
        self.assertEqual(classify(mixed).kind, "success")
        mixed["observation"] = '{"ok":true,'
        self.assertTrue(classify(mixed).bought)
        self.assertEqual(classify(mixed).kind, "success")
        self.assertEqual(classify(dict(batch(), observation='{"ok":true,')).kind, "unknown")
        self.assertEqual(classify(batch()).kind,"success")

    def test_rate_limits_excluded_and_real_error_retained(self):
        calls = [batch(ok=False,blocked="rate_limited"),batch(rows=[dict(status="failed",reason="quote_http_429")]),
                 dict(observation=dict(ok=False,status_code=429)),
                 batch(confirmed_total_credits=400),batch(error="quote failed")]
        m = result_counts(calls, "supply_batch")
        self.assertEqual((m["rate_limited"],m["measured"],m["success_rate"]),(3,2,50.0))

    def test_no_error_keywords_in_free_text(self):
        for event in [dict(observation='{"ok": true, "result": {"error":null,"message":"blocked Exception"}}'),
                      dict(observation=dict(ok=True,result=dict(blocked=False)))]:
            self.assertEqual(classify(event).kind,"success")
        self.assertEqual(classify(dict(action="app_say",observation="said")).kind,"success")
        self.assertEqual(classify(dict(action="app_say",observation=
             "you spoke up 3 s ago; wait 57 s before speaking up again")).kind,"rate_limited")
        self.assertEqual(classify(dict(observation="ordinary message")).kind,"unknown")


if __name__ == "__main__":
    unittest.main()

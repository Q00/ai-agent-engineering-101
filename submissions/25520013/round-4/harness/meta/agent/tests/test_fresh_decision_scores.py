"""A decision scored during the cycle appears in that cycle's efficiency table."""
import unittest

import digest


class FreshDecisionScores(unittest.TestCase):
    def test_recent_verdict_replaces_pre_scoring_rate(self):
        metric = {
            "group": "meta",
            "id": "decision_hit_pct_labpc",
            "en": "decisions scored right, %",
            "value": 100,
            "n": 1,
            "period": "all",
            "detail": "right 1, wrong 0, not judgeable 0",
        }
        scores = [
            {"source": "labpc", "method": "deploy_24h", "verdict": "맞음"},
            {"source": "labpc", "method": "deploy_24h", "verdict": "틀림"},
            {"source": "orca", "method": "deploy_24h", "verdict": "맞음"},
        ]
        table = "\n".join(digest.s_efficiency({"efficiency": [metric]}, scores))
        self.assertIn("| 50 | 2 | scored_tail.jsonl, last 2 | right 1, wrong 1", table)
        self.assertEqual(metric["value"], 100)

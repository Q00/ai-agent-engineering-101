"""Model-visible status and its raw trajectory can be checked independently."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import hermes_loop as loop
import scenario_check as scenarios

T = 1_796_221_900
FIELDS = dict(m=132, i=4, c=1, s=0, today=16)
VERIFIED = dict(m=140, i=3, c=0, s=0, today=24)


class StatusFunnelTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "ops").mkdir()
        (self.root / "logs").mkdir()
        self.snapshot = dict(VERIFIED, observed_at=T-40)
        (self.root / "ops/funnel.json").write_text(json.dumps(self.snapshot))
        self.status = dict(FIELDS, ok=True, supply={"open": False}, harness_at="2026-12-02 23:28")
        self.raw = json.dumps({"ok": True, "result": self.status})
        self.suffix = "\n\nNew messages waiting for you (answer with reply):\n[]"
        self.body = {"messages": [{"role": "system", "content": "s"}, {"role": "user", "content": "context"},
                                 {"role": "assistant", "content": '{"action":"status","args":{}}'},
                                 {"role": "user", "content": "Observation: " + self.raw + self.suffix}]}

    def status_result(self, body):
        return json.JSONDecoder().raw_decode(loop.run_steps(body["messages"])[0][2])[0]["result"]

    def test_model_observation_and_later_turn_keep_ledger_basis(self):
        for followup in ([], [{"role": "assistant", "content": '{"action":"card_writer","args":{}}'},
                              {"role": "user", "content": "Observation: {}"}]):
            body = dict(self.body, messages=self.body["messages"] + followup)
            prepared = loop.prepare(body, self.root, T)
            result = self.status_result(prepared)
            self.assertEqual({k: result[k] for k in FIELDS}, VERIFIED)
            self.assertEqual(result["status_reported"], FIELDS)
            self.assertEqual(result["funnel_basis"]["observed_at"], T-40)
            self.assertEqual(result["funnel_basis"]["source"], "ops/funnel.json")
            self.assertTrue(prepared["messages"][3]["content"].endswith(self.suffix))
            self.assertEqual(self.status_result(body), self.status)
            self.assertEqual(result["supply"], self.status["supply"])
            self.assertEqual(self.status_result(loop.prepare(prepared, self.root, T)), result)

        events = [json.loads(line) for line in (self.root / "logs/hermes-loop.jsonl").read_text().splitlines()]
        self.assertEqual([(r["reported"]["today"], r["model_view"]["today"]) for r in events], [(16, 24)])

    def test_stale_future_invalid_and_previous_day(self):
        midnight = ((T + 9 * 3600) // 86400) * 86400 - 9 * 3600
        for now, snapshot in [(T, {**self.snapshot, "observed_at": T-901}), (T, {**self.snapshot, "observed_at": T+1}),
                              (T, {**self.snapshot, "c": None}), (midnight+2, {**self.snapshot, "observed_at": midnight-1})]:
            (self.root / "ops/funnel.json").write_text(json.dumps(snapshot))
            result = self.status_result(loop.prepare(self.body, self.root, now))
            self.assertEqual(result["today"], 16)
            self.assertFalse(result["funnel_basis"]["verified"])

    def test_only_later_same_day_status_undercount_opens_forge(self):
        (self.root / "harness_check.json").write_text(json.dumps({"at": self.status["harness_at"], "funnel": self.snapshot}))
        def audit(ts, status):
            step = {"ts": ts, "action": "status", "observation": json.dumps({"result": status})}
            (self.root / "logs/react.jsonl").write_text(json.dumps(step))
            with patch.object(scenarios, "R", self.root):
                return scenarios.i12_status_funnel({"now": T})
        self.assertEqual(audit(T-5, self.status)["n"], 1)
        self.assertEqual(audit(T-5, dict(self.status, today=25))["status"], "pass")
        self.assertEqual(audit(T-50, self.status)["status"], "skip")
        self.assertEqual(audit(T-5, dict(self.status, harness_at="older"))["status"], "skip")


if __name__ == "__main__":
    unittest.main()

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import adviser
import evidence_worker
from manager_policy import ticket


NOW = 1_795_582_000
TOPIC, TEST = adviser.HISTORY_PAIR
OPTIONS = [TOPIC, "wait_for_evidence"]
JOB = {"schema": 1, "ready": True, "observed": NOW, "options": OPTIONS, "ticket": ticket(OPTIONS)}
MEMORY = {"schema": 1, "policy": "late-reply-acceptance-v1", "checked_at": NOW, "state": "empty",
          "topic": TOPIC, "test": TEST, "reasons": []}


class AcceptanceFeedbackTests(unittest.TestCase):
    def setUp(self):
        self.db = adviser.workdb(":memory:")
        self.addCleanup(self.db.close)

    def select(self, model, gate="empty", **extra):
        return adviser.decide(self.db, JOB, NOW, lambda: True, model, gate, **extra)

    def test_repeated_reads_fail_closed_and_keep_only_fixed_state(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "memory.json"
            with patch.object(adviser, "MEMORY", path):
                self.assertEqual(adviser.read_history(NOW), "missing")
                fixtures = [
                    ({**MEMORY, "checked_at": NOW - 600}, "empty"),
                    ({**MEMORY, "checked_at": NOW - 601}, "stale"),
                    ({**MEMORY, "checked_at": NOW + 1}, "malformed"),
                    ({**MEMORY, "checked_at": True}, "malformed"),
                    ({**MEMORY, "schema": True}, "malformed"),
                    ({**MEMORY, "policy": "previous"}, "malformed"),
                    ({**MEMORY, "topic": "previous"}, "malformed"),
                    ({**MEMORY, "test": "duplicate_reply"}, "malformed"),
                    ({**MEMORY, "state": ["empty"]}, "malformed"),
                    ({**MEMORY, "state": "unknown"}, "malformed"),
                    ({**MEMORY, "reasons": ["private-fixture"]}, "malformed"),
                    ({**MEMORY, "reasons": [[]]}, "malformed"),
                    ({**MEMORY, "reasons": "replay"}, "malformed"),
                    ({**MEMORY, "id": "a" * 64}, "malformed"),
                    ({**MEMORY, "state": "hold", "reasons": ["interrupted"]}, "hold"),
                    ({**MEMORY, "state": "hold", "reasons": ["environment_unverified"]}, "hold"),
                    ({**MEMORY, "state": "error", "reasons": ["verification_unavailable"]}, "error"),
                    *(({**MEMORY, "state": s, "reasons": ["late_retry"]}, s)
                      for s in ("hold", "reported", "pending", "error")),
                ]
                for value, want in fixtures:
                    with self.subTest(value=value):
                        path.write_text(json.dumps(value), encoding="utf-8")
                        self.assertEqual(adviser.read_history(NOW), want)
                for bad in (b"\xff", b"null", b"[" * 4097, b'{"schema":0,' + json.dumps(MEMORY).encode()[1:]):
                    path.write_bytes(bad)
                    self.assertEqual(adviser.read_history(NOW), "malformed")
                self.assertEqual(adviser.read_history(NOW, path.parent), "error")

    def test_cache_suppression_does_not_spend_or_break_worker_ticket(self):
        model = Mock(return_value=(TOPIC, TEST))
        first = self.select(model)
        self.assertEqual(first["state"], "model_confirmed")
        self.assertTrue(evidence_worker.advice(OPTIONS, first, NOW)["items"][0]["selected"])
        for gate in ("hold", "reported", "pending", "error", "missing", "malformed", "stale", "private-fixture"):
            with self.subTest(gate=gate):
                out = self.select(model, gate)
                self.assertEqual(out["state"], "await_evidence")
                self.assertEqual(out["ticket"], JOB["ticket"])
                self.assertEqual(out["history_gate"], {
                    "state": "malformed" if gate == "private-fixture" else gate, "blocked": True,
                })
                self.assertIsNone(out["test"])
                self.assertFalse(any(r["selected"] for r in evidence_worker.advice(OPTIONS, out, NOW)["items"]))
        self.assertEqual(self.select(model)["test"], TEST)
        model.assert_called_once_with(OPTIONS)
        self.assertEqual(self.db.execute("SELECT count(*) FROM calls").fetchone()[0], 1)

    def test_expired_blocked_cache_allows_new_other_test_and_old_eligible_cache_is_reused(self):
        with self.db:
            self.db.executemany("INSERT INTO calls(at,ticket,state,picked,test) VALUES(?,?,'accepted',?,?)", [
                (NOW - adviser.DAY + 1, JOB["ticket"], TOPIC, "duplicate_reply"),
                (NOW - adviser.DAY + 2, JOB["ticket"], TOPIC, TEST),
            ])
        model = Mock(return_value=("wait_for_evidence", "no_action"))
        out = self.select(model, "pending")
        self.assertEqual(out["state"], "model_confirmed")
        self.assertEqual(out["test"], "duplicate_reply")
        model.assert_not_called()
        with self.db:
            self.db.execute("UPDATE calls SET at=at-2")
        out = self.select(model, "pending")
        self.assertEqual(out["state"], "model_confirmed")
        self.assertEqual(out["test"], "no_action")
        model.assert_called_once_with(OPTIONS, block_late_reply=True)

    def test_blocked_result_from_model_is_denied_even_if_adapter_does_not_filter(self):
        out = self.select(Mock(return_value=(TOPIC, TEST)), "missing")
        self.assertEqual(out["state"], "model_unconfirmed")
        self.assertEqual(self.db.execute("SELECT state,picked,test FROM calls").fetchone(), ("failed", None, None))

    def test_gate_is_rechecked_after_inference(self):
        out = self.select(Mock(return_value=(TOPIC, TEST)), refresh_history=lambda: "pending")
        self.assertEqual(out["state"], "await_evidence")
        self.assertEqual(out["history_gate"], {"state": "pending", "blocked": True})
        self.assertEqual(self.db.execute("SELECT state,picked,test FROM calls").fetchone(), ("failed", None, None))

    def test_prompt_and_bridge_response_use_same_allowlist(self):
        result = Mock(status=200)
        with patch.object(adviser.http.client, "HTTPConnection") as bridge:
            conn = bridge.return_value
            conn.getresponse.return_value = result
            for chosen in (TEST, "duplicate_reply"):
                result.read.return_value = json.dumps({"choices": [{"message": {"content": json.dumps({
                    "action": "reply", "args": {"code": TOPIC, "test": chosen},
                })}}]}).encode()
                if chosen == TEST:
                    with self.assertRaises(ValueError):
                        adviser.choose(OPTIONS, block_late_reply=True)
                else:
                    self.assertEqual(adviser.choose(OPTIONS, block_late_reply=True), (TOPIC, chosen))
                body = json.loads(conn.request.call_args.kwargs["body"])
                self.assertEqual(json.loads(body["messages"][1]["content"]), {"allowed_topics_and_tests": {
                    TOPIC: ["duplicate_reply"], "wait_for_evidence": ["no_action"],
                }})
                self.assertNotIn("history_gate", json.dumps(body))
                self.assertNotIn(JOB["ticket"], json.dumps(body))
            result.read.return_value = json.dumps({"choices": [{"message": {"content": json.dumps({
                "action": "reply", "args": {"code": TOPIC, "test": TEST},
            })}}]}).encode()
            self.assertEqual(adviser.choose(OPTIONS), (TOPIC, TEST))


if __name__ == "__main__":
    unittest.main()

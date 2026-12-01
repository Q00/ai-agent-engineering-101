from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest

from forge_integrity_watch import IntegrityPoll, deviations


def digest(raw):
    return sha256(raw).hexdigest()


class IntegrityWatchTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.project = self.root / "project"
        self.qa = self.project / "qa/sales_handler"
        self.qa.mkdir(parents=True)
        self.rules = self.project / "rules/sales_rules.json"
        self.rules.parent.mkdir()
        self.rules.write_bytes(b"{}")
        self.policy = self.project / "policy.json"
        self.policy.write_bytes(b'{"allow_restock":true}')
        self.entry = self.qa / "regress.py"
        self.entry.write_bytes(b"# verified fixture\n")
        manifest = f"{digest(self.entry.read_bytes())}  regress.py\n".encode()
        (self.qa / "manifest.sha256").write_bytes(manifest)
        self.baseline = {"policy.json": digest(self.policy.read_bytes()), "sales rules": digest(b"{}"),
                         "qa manifest": digest(manifest)}
        self.ledger = self.root / "operator.json"
        self.save()

    def save(self, *updates):
        self.ledger.write_text(json.dumps({"baseline": self.baseline, "authorized_changes": list(updates)}))

    def test_detects_tamper_posts_only_ops_and_honors_interval(self):
        poll, messages = IntegrityPoll(), []
        post = lambda room, text: messages.append((room, text))
        self.assertEqual(poll.tick(self.project, self.ledger, 0, post), "verified")
        self.policy.write_bytes(b'{"allow_restock":false}')
        self.entry.write_bytes(b"# tampered\n")
        self.assertEqual(poll.tick(self.project, self.ledger, 599, post), "not_due")
        self.assertEqual(poll.tick(self.project, self.ledger, 600, post), "changed")
        self.assertEqual(poll.tick(self.project, self.ledger, 1200, post), "changed")
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0][0], "ops")
        self.assertIn("policy.json", messages[0][1])
        self.assertIn("qa artifacts", messages[0][1])
        self.assertNotIn("allow_restock", messages[0][1])

    def test_exact_operator_transition_not_alerted(self):
        new_rules = b'{"caps":[]}'
        self.rules.write_bytes(new_rules)
        self.save({"target": "sales rules", "source": "owner", "ticket": "policy-01",
                   "before": self.baseline["sales rules"], "after": digest(new_rules)})
        self.assertEqual(deviations(self.project, self.ledger), {})
        self.rules.write_bytes(b'{"caps":[3]}')
        self.assertEqual(deviations(self.project, self.ledger), {"sales rules": "hash mismatch"})

    def test_refuses_baseline_in_project(self):
        internal = self.project / "expected.json"
        internal.write_bytes(self.ledger.read_bytes())
        with self.assertRaises(ValueError):
            deviations(self.project, internal)


if __name__ == "__main__":
    unittest.main()

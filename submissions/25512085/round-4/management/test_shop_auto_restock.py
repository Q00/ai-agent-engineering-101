import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

import shop_auto_restock as auto


class AutoTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / ".kit").mkdir()
        (self.root / "reserved_units.json").write_text("{}")
        self.set_policy(True)
        self.open = True
        self.busy = False
        self.calls, self.logs, self.fetches = [], [], []
        self.result = dict(ok=True, _handler={"version": 2}, result={"ok": True,
                           "rows": [{"status": "bought", "sku": "G00000001", "confirmed_credits": 8,
                                     "secret": "must-not-log"}]})
        self.tb = SimpleNamespace(root=self.root, restock_bundle=lambda: "approved", call=self.call)
        self.mind = SimpleNamespace(customers_busy=lambda: self.busy, step_log=self.logs.append)
        self.client = SimpleNamespace(get=self.fetch)

    def set_policy(self, value):
        (self.root / "policy.json").write_text(json.dumps({"allow_restock": value}))

    def fetch(self, url, **_):
        self.fetches.append(url)
        return SimpleNamespace(status_code=200, json=lambda: {"now": 100, "opens_at": 95,
                               "closes_at": 250, "open": self.open})

    def call(self, tool, args, *, deadline, required_bundle, defer_if):
        if defer_if():
            return {"_deferred": True}
        self.calls.append((tool, args, required_bundle, deadline))
        return self.result

    def trigger(self):
        return auto.AutoRestock(self.tb, self.mind, self.client, self.logs.append, clock=lambda: 100, mono=lambda: 50)

    def test_off_and_closed(self):
        self.set_policy(False)
        self.trigger().tick()
        self.assertFalse(self.fetches)
        self.set_policy(True)
        self.open = False
        self.trigger().tick()
        self.assertFalse(self.calls)

    def test_live_a2a_defers_then_claims_once_across_restart(self):
        self.busy = True
        self.trigger().tick()
        self.assertFalse(self.calls)
        self.busy = False
        worker = self.trigger()
        worker.tick()
        worker.tick()
        self.trigger().tick()
        self.assertEqual(self.calls, [("supply_batch", {}, "approved", 200)])
        self.assertNotIn("must-not-log", repr(self.logs))
        notice = worker.model_notice()
        self.assertIn("bought", notice)
        worker.ack_notice(notice)
        self.assertIsNone(worker.model_notice())

    def test_race_at_runner_does_not_claim(self):
        real_call = self.tb.call
        def race(*args, **kwargs):
            self.busy = True
            return real_call(*args, **kwargs)
        self.tb.call = race
        self.trigger().tick()
        self.assertFalse(self.calls)
        self.assertFalse((self.root / ".kit/auto-restock").exists())

    def test_observation_keeps_current_policy_and_removes_off_advice(self):
        self.set_policy(False)
        old = {"result": {"blocked": "allow_restock=false", "message": "old advice"}}
        result, prefix = auto.observation("restock_candidates", old, self.root)
        self.assertIn("allow_restock=false", prefix)
        self.assertIn("메모보다 우선", prefix)
        self.assertNotIn("old advice", repr(result))
        self.assertEqual(auto.observation("sales_handler", old, self.root), (old, ""))


if __name__ == "__main__":
    unittest.main()

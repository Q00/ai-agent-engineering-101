import os
import tempfile
import unittest

import digest


class WatchSalesLabelTests(unittest.TestCase):
    def test_watch_sales_are_not_a_keep_verdict(self):
        deploy = {"version": "v1.57", "ts": 1796322389, "status": "watch",
                  "sales_before": 13, "sales_after": 21}
        with tempfile.TemporaryDirectory() as ctx:
            with open(os.path.join(ctx, "watchdog_state_6h.jsonl"), "w") as ticks:
                ticks.write("")
            watch = "\n".join(digest.s_score(ctx, {}, [deploy]))
            kept = "\n".join(digest.s_score(ctx, {}, [dict(deploy, status="kept")]))
        self.assertIn("2 h sales last stored by the deploy watcher", watch)
        self.assertIn("13 -> 21", watch)
        self.assertNotIn("keep verdict", watch)
        self.assertIn("2 h sales at its keep verdict 13 -> 21", kept)

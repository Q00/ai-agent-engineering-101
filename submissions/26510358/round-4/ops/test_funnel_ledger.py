import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import change_control
import harness_check


class DailyLedgerTest(unittest.TestCase):
    def test_busy_day_partial_pages_fixed_head_and_rollover(self):
        midnight = datetime(2026, 12, 2, tzinfo=timezone(timedelta(hours=9))).timestamp()
        skew = 153
        events = [
            {"seq": n + 1, "ts": midnight - skew - 100 + n, "kind": "settle",
             "data": {"shop": "ours" if n in (99, 100, 101, 7999, 8000) else "market"}}
            for n in range(8005)
        ]

        def fetch(path):
            seq = int(path.partition("=")[2])
            return events[7999:8000] if seq == -1 else events[seq:seq + 169]

        now = midnight + 7904
        result = harness_check.ledger_since(8004, now - skew, fetch)
        self.assertEqual([x["seq"] for x in result], list(range(1, 8001)))
        with tempfile.TemporaryDirectory() as folder, patch.object(change_control, "R", Path(folder)):
            (Path(folder) / "ops").mkdir()
            report = change_control.funnel(now, result, "ours", skew)
        self.assertEqual(report["today"], 3)
        self.assertEqual(report["s"], 1)

    def test_missing_page_cannot_publish_lower_daily_count(self):
        head = [{"seq": 15, "ts": 50}]
        with self.assertRaisesRegex(ValueError, "누락"):
            harness_check.ledger_since(500, 100, lambda path: head if path.endswith("=-1") else [])

if __name__ == "__main__":
    unittest.main()

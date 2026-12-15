import json
from pathlib import Path
import tempfile
import unittest

import digest


class DemandWindowTest(unittest.TestCase):
    def test_inquiry_summary_and_flag_use_scorecard_end_exclusively(self):
        with tempfile.TemporaryDirectory() as temp:
            demand = Path(temp) / "data" / "demand_6h.jsonl"
            demand.parent.mkdir()
            previous = [{"ts": 100, "order_signed": i < 24} for i in range(30)]
            current = [{"ts": 200, "order_signed": i < 18} for i in range(30)]
            late = [{"ts": ts, "order_signed": True} for ts in (300, 301)]
            demand.write_text("".join(json.dumps(row) + "\n" for row in previous + current + late))
            scorecard = {
                "window": {"from": 200, "to": 300},
                "previous": {"from": 100, "to": 200},
            }

            summary = "\n".join(digest.s_share(temp, scorecard, {}))
            flags = "\n".join(digest.flags(temp, {}, scorecard))
            self.assertIn("now 30 with 18 signed checkouts (60.0%)", summary)
            self.assertIn("to 60.0% (18/30)", flags)

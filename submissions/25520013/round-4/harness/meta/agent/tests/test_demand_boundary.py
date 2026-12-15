import json
import os
import tempfile
import unittest

import digest


class DemandBoundary(unittest.TestCase):
    def test_digest_includes_checkout_at_ledger_end_in_measurement_window(self):
        now = 1796462408
        ledger_end = now - 3
        with tempfile.TemporaryDirectory() as ctx:
            os.mkdir(os.path.join(ctx, "data"))
            fixture = {
                "measure.json": {"ts": now, "hours": 3},
                "scorecard.json": {
                    "window": {"from": ledger_end - 10800, "to": ledger_end},
                    "previous": {"from": ledger_end - 21600, "to": ledger_end - 10800},
                },
            }
            for name, data in fixture.items():
                with open(os.path.join(ctx, name), "w") as stream:
                    json.dump(data, stream)
            with open(os.path.join(ctx, "data", "demand_6h.jsonl"), "w") as stream:
                for ts, signed in ((ledger_end - 10800, False), (ledger_end, True)):
                    stream.write(json.dumps({"ts": ts, "order_signed": signed}) + "\n")
            output = digest.build(ctx, now, "live")
        self.assertIn("now 1 with 1 signed checkouts (100.0%); before 1 with 0", output)

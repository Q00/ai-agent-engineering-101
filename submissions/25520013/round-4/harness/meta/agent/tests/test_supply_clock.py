"""The deploy verdict includes a known supply window."""
import tempfile
import unittest
from pathlib import Path

import digest


class SupplyClockTest(unittest.TestCase):
    def test_imminent_supply_blocks_deploy(self):
        now = 1796311200
        with tempfile.TemporaryDirectory() as folder:
            ctx = Path(folder)
            (ctx / "queue.json").write_text(
                '{"entries": [{"version": "v1.01", "status": "queued"}], "deny": []}'
            )
            result = digest.build(
                str(ctx), now, "live",
                restock={"open": False, "opens_at": now + 10, "closes_at": now + 190},
            )
        self.assertIn("deploy_queue` dispatch conditions", result)
        self.assertIn("supply_window", result)
        self.assertIn("deploy_new` dispatch timing: supply window", result)

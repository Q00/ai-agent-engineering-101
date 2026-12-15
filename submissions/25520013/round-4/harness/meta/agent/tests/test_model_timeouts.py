import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import digest


class ModelTimeouts(unittest.TestCase):
    def test_tool_audit_uses_window_timeout_count(self):
        measure = {
            "context": {"model_timeouts": 278},
            "efficiency": [{"id": "model_timeouts_window", "value": 3}],
        }
        with tempfile.TemporaryDirectory() as ctx:
            audit = "\n".join(digest.s_tools(ctx, measure))
            self.assertIn("model timeouts in the window 3.", audit)
            measure["efficiency"][0]["value"] = 0
            self.assertIn("model timeouts in the window 0.", "\n".join(digest.s_tools(ctx, measure)))
            measure.pop("efficiency")
            self.assertIn("model timeouts in the window unavailable.", "\n".join(digest.s_tools(ctx, measure)))

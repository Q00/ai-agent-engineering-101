import json
import os
from pathlib import Path
import tempfile
import unittest

import shop_restock_context as context


class ContextTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "project"
        self.root.mkdir()
        self.policy = self.root / "policy.json"
        self.status = self.root.parent / "tool-forge/approved-forge/state/restock-status.json"
        self.status.parent.mkdir(parents=True)
        self.status.write_text('{"open":true}')
        self.now = self.status.stat().st_mtime

    def test_file_value_beats_stale_notes_and_old_window(self):
        (self.root / "notes.md").write_text("allow_restock=false")
        self.policy.write_text('{"allow_restock":true}')
        fresh = context.status_prefix(self.root, self.now)
        self.assertIn("allow_restock=true", fresh)
        self.assertIn("입고창=open", fresh)
        self.assertIn("메모보다 우선", fresh)
        self.assertIn("+09:00", fresh)
        self.assertIn("입고창=unknown", context.status_prefix(self.root, self.now + 16))
        self.policy.write_text('{"allow_restock":false}')
        self.assertIn("allow_restock=false", context.status_prefix(self.root, self.now))

    def test_off_observation_keeps_full_result_and_replaces_no_lookup_advice(self):
        self.policy.write_text('{"allow_restock":false}')
        value = {"result": {"extra": "x" * 7000, "blocked": "allow_restock=false", "message": "old advice"}}
        out, prefix = context.observation("restock_candidates", value, self.root)
        self.assertNotIn("old advice", repr(out))
        self.assertIn("읽기 전용", out["result"]["message"])
        observed = prefix + "\n" + json.dumps(out)
        self.assertIn("allow_restock=false", observed[:2000])
        self.assertIn("allow_restock=false", observed[:6000])
        self.assertEqual(context.observation("sales_handler", value, self.root), (value, ""))

    def test_read_only_even_when_open(self):
        self.policy.write_text('{"allow_restock":true}')
        before = {p: p.read_bytes() for p in self.root.parent.rglob("*") if p.is_file()}
        self.assertIn("입고창=open", context.status_prefix(self.root, self.now))
        self.assertFalse(hasattr(context, "AutoRestock"))
        after = {p: p.read_bytes() for p in self.root.parent.rglob("*") if p.is_file()}
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()

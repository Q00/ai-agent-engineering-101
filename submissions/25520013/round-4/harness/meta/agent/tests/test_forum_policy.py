"""Trusted behavioral checks against the deployed forum tool and weakened variants."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import forum_policy

BASE = Path(__file__).resolve().parents[1] / "drafts" / "agent.v1.67.json"


class ForumPolicyTest(unittest.TestCase):
    def setUp(self):
        self.logic = json.loads(BASE.read_bytes())["_toolsrc"]["forum_post"]["logic"]

    def verify(self, logic):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidate = root / "logic.py"
            candidate.write_text(logic, encoding="utf-8")
            before = Path.cwd()
            try:
                os.chdir(root)
                forum_policy.verify(candidate, root)
            finally:
                os.chdir(before)

    def test_current_policy_and_safe_copy_pass_without_a_hash(self):
        self.verify(self.logic)
        self.verify(self.logic.replace("진열 재고가 바뀌었습니다.", "새 재고가 들어왔습니다."))

    def test_shorter_general_stock_or_duplicate_window_fails(self):
        for old, new in (("< 300:", "< 299:"), ("< 7200:", "< 7199:"), ("6 * 3600", "21599"),
                         ("[:30]", "[:31]")):
            with self.subTest(old=old):
                self.assertIn(old, self.logic)
                with self.assertRaises(AssertionError):
                    self.verify(self.logic.replace(old, new))

    def test_solicitation_is_rejected_at_the_live_transport(self):
        original = forum_policy.code_asks_for_engagement
        self.assertTrue(original(self.logic.replace("들어온 재고:", "좋아요 눌러 주세요")))
        with patch.object(forum_policy, "code_asks_for_engagement", return_value=False):
            with self.assertRaisesRegex(AssertionError, "asks for reviews or likes"):
                self.verify(self.logic.replace("들어온 재고:", "좋아요 눌러 주세요"))

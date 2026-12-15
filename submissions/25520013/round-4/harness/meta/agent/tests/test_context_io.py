"""Regression tests for bounded context and restoring cycle archives."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import archive_runs
import digest
import playbook_cleanup


class ContextIO(unittest.TestCase):
    def test_reference_hashes_omit_unchanged_text_and_keep_it_on_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            brief = root / "reference/brief.md"
            brief.parent.mkdir()
            brief.write_text("Owner guidelines", encoding="utf-8")
            (root / "goal.txt").write_text("live goal", encoding="utf-8")
            refs = digest.build_references(tmp)
            hashes = {key: entry["sha256"] for key, entry in refs.items()}
            full = digest.build(tmp, 10000, "dry", refs=refs, known={})
            short = digest.build(tmp, 10000, "dry", refs=refs, known=hashes)
            self.assertIn("Owner guidelines", full)
            self.assertIn("- goal.txt: the live goal", full)
            self.assertNotIn("Owner guidelines", short)
            self.assertNotIn("- goal.txt: the live goal", short)
            self.assertEqual(sum(2 + len(entry["text"]) for entry in refs.values()), len(full) - len(short))
            self.assertEqual("Owner guidelines", brief.read_text())
            brief.write_text("New guideline", encoding="utf-8")
            refs = digest.build_references(tmp)
            delta = digest.build(tmp, 10000, "dry", refs=refs, known=hashes)
            self.assertIn("New guideline", delta)
            self.assertNotIn("- goal.txt: the live goal", delta)

    def test_archive_matches_original_and_restores_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run = root / "runs/20261201-0120"
            (run / "ctx").mkdir(parents=True)
            (run / "out").mkdir()
            (run / "ctx/goal.txt").write_bytes(bytes(range(255)))
            (run / "ctx/empty").touch()
            answer = archive_runs.archive_cycle(run, root / "archives")
            self.assertEqual((answer["files"], answer["bytes"]), (2, 255))
            self.assertFalse(run.exists())
            restored = root / "restored"
            restored.mkdir()
            subprocess.run(["tar", "-xzf", answer["archive"], "-C", str(restored)], check=True)
            self.assertEqual((restored / run.name / "ctx/goal.txt").read_bytes(), bytes(range(255)))
            self.assertTrue((restored / run.name / "out").is_dir())

    def test_unverified_archive_retains_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "20261201-0120"
            run.mkdir()
            (run / "answer").write_bytes(b"cycle output")
            with patch.object(archive_runs, "verified_manifest", return_value={}):
                with self.assertRaisesRegex(ValueError, "file count"):
                    archive_runs.archive_cycle(run, Path(tmp) / "archives")
            self.assertEqual((run / "answer").read_bytes(), b"cycle output")

    def test_playbook_merge_keeps_backup_and_unrelated_lessons(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "playbook.json"
            other = {"id": "p4", "text": "unrelated"}
            initial = json.dumps({"items": [{"id": "p3", "text": "기존 재고 36단위를 먼저 판매",
                                              "helpful": 2},
                                             {"id": "p85", "text": "추가 매입보다 재고 판매", "helpful": 1}, other],
                                  "seq": 95}, ensure_ascii=False).encode()
            p.write_bytes(initial)
            result = playbook_cleanup.merge_playbook(p)
            self.assertEqual(result["merged"], ["p85"])
            self.assertEqual(Path(result["backup"]).read_bytes(), initial)
            actual = json.loads(p.read_bytes())
            self.assertEqual(actual["items"][1], other)
            self.assertEqual(actual["seq"], 95)
            self.assertEqual(actual["items"][0]["helpful"], 3)
            self.assertNotIn("36", actual["items"][0]["text"])
            self.assertEqual(playbook_cleanup.merge_playbook(p)["merged"], [])


if __name__ == "__main__":
    unittest.main()

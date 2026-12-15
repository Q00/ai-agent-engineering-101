import json
from pathlib import Path
import tempfile
import unittest

import autonomy
from harness import episodes, metrics
import toolsource


class ObservationTests(unittest.TestCase):
    def test_transition_counts_and_episode_idempotence(self):
        fixture = {
            "react": [
                {"ts": 101, "action": "look"}, {"ts": 103, "action": "price"},
                {"ts": 105, "action": "sleep"}, {"ts": 110, "action": "look"},
                {"ts": 111, "action": "customers"}, {"ts": 112, "action": "sleep"},
            ],
            "look": [{"ts": 100, "opens_at": 200, "stock_units": 22}],
            "book": [],
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "agent/data").mkdir(parents=True)
            episodes.collect(root, fixture, 120)
            episodes.collect(root, fixture, 120)
            rows = list(metrics.rows(root / episodes.FILE))
        assert len(rows) == 6 and all(r["state"] == "창 닫힘·재고 30 미만" for r in rows)
        counts = episodes.path_counts(fixture, 100, 120)
        self.assertEqual((counts["direct"], counts["customers_sleep"], counts["n"]), (1, 1, 2))

    def test_receipt_and_signer_rejection(self):
        source = {"logic": "import json\ndef run(args, kit): return 1\n",
                  "test": "def test(run, kit): assert run({}, kit) == 1\n",
                  "permission_yml": "name: assay\n", "version": 1, "kit": "v5.3"}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "assay"
            folder.mkdir()
            def install():
                for name, data in toolsource.payload(source).items():
                    (folder / name).write_bytes(data)
                record = {"tool": "assay", "version": 1, "sha256": toolsource.folder_hashes(folder)}
                (folder / "forge.json").write_text(json.dumps(record))
            install()
            self.assertFalse(autonomy.analysis_errors(folder, lambda _: {"permission": {}}))
            self.assertIn("wallet", autonomy.analysis_errors(folder, lambda _: {"permission": {"wallet": ["pay"]}}))
            source["logic"] = "import maroo\ndef run(args, kit): return 1\n"
            install()
            self.assertEqual(autonomy.analysis_errors(folder, lambda _: {"permission": {}}),
                             ["결제·서명 또는 시스템 실행 모듈"])


class QuarantineTests(unittest.TestCase):
    def test_preserves_files_and_disables_only_offending_forge(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            agent, meta = root / "agent", root / "meta"
            (agent / "data").mkdir(parents=True)
            (meta / "snap").mkdir(parents=True)
            source = {"logic": "",
                      "test": "def test(run, kit): pass" + chr(10),
                      "version": 1, "kit": "v5.3"}
            source["logic"] = "import statistics" + chr(10) + "def run(args, kit): return 1" + chr(10)
            def install(name, writes):
                folder = agent / "tools" / name
                folder.mkdir(parents=True)
                perm = f"name: {name}" + chr(10) + "permission:" + chr(10) + f"  write: [{writes}]" + chr(10)
                entry = dict(source, permission_yml=perm)
                for key, value in toolsource.payload(entry).items():
                    (folder / key).write_bytes(value)
                (folder / "forge.json").write_text(json.dumps({
                    "tool": name, "version": 1, "sha256": toolsource.folder_hashes(folder)}))
                return folder
            good = install("analysis_ok", "data/forged/analysis_ok/")
            bad = install("lookfix", "data/lookfix.json")
            original = (bad / "logic.py").read_bytes()
            import unittest.mock
            def parse(text):
                found = next(line for line in text.splitlines() if "write:" in line)
                return {"permission": {"write": [found.split("[", 1)[1][:-1]]}}
            with unittest.mock.patch.object(autonomy, "parser", return_value=parse):
                events = autonomy.quarantine_forges(agent, meta, {}, root / "forge_runner.py")
                self.assertEqual(autonomy.quarantine_forges(agent, meta, {}, root / "forge_runner.py"), [])
            self.assertEqual([event["name"] for event in events], ["lookfix"])
            self.assertTrue(autonomy.record_matches(good))
            self.assertTrue((agent / "data/forged/analysis_ok").is_dir())
            self.assertTrue(autonomy.quarantined(bad))
            self.assertFalse((bad / "forge.json").exists())
            self.assertEqual((Path(events[0]["archive"]) / "logic.py").read_bytes(), original)
            namespace = {}
            exec((bad / "logic.py").read_text(), namespace)
            self.assertTrue(namespace["run"]({}, None).startswith("FAIL: 격리됨"))

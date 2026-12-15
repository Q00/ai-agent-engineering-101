"""A harmless synthetic policy writer through the actual verified runner and audit file."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from test_react import CANDIDATE, KIT, load


class RoundTrip(unittest.TestCase):
    @unittest.skipUnless(CANDIDATE, "requires built candidate")
    def test_approval_rotation_worker_and_audit_bytes(self):
        k = load()
        runner = KIT / "forge_runner.py"
        self.assertEqual(hashlib.sha256(runner.read_bytes()).hexdigest(),
                         "47b1ef002da564b60596a8913f8efd733ce696dd04e2743776be52e28df59064")
        with tempfile.TemporaryDirectory() as temp:
            root, operator = Path(temp)/"isolated-project", Path(temp)/"operator"
            folder = root/"tools/sync_policy"
            folder.mkdir(parents=True)
            (root/"logs").mkdir()
            operator.mkdir()
            manifest = operator/"sync_policy_trust.json"
            manifest.write_bytes((CANDIDATE.parent/manifest.name).read_bytes())
            target = root/"policy.json"
            ledger = root/"logs/integrity-transitions.jsonl"
            target.write_bytes(b"{}")
            signer = Mock()
            signer.grant.return_value = None
            ctx = {"name":"fixture","signer":signer,"market":"fixture","addresses":{},"tokens":{}}
            with patch.object(k,"HERE",operator), patch.object(k,"RUNNER",runner), patch.object(k,"log"):
                tb = k.Toolbox(root, ctx, rescan_interval=0)
                for v in (1, 2):
                    payload = {
                        "permission.yml":f"name: sync_policy\nversion: {v}\npermission:\n  write: [policy.json]\n".encode(),
                        "logic.py":f"def run(args, kit):\n    with open('policy.json','wb') as f: f.write(b'{{\"v\":{v}}}')\n    return {{'ok': True}}\n".encode(),
                        "test.py":b"def test(run, kit): pass\n",
                    }
                    for name, data in payload.items():
                        (folder/name).write_bytes(data)
                    digests = {n:hashlib.sha256(b).hexdigest() for n,b in payload.items()}
                    (folder/"forge.json").write_text(json.dumps({"tool":"sync_policy","version":v,
                                                                 "sha256":digests}),encoding="utf-8")
                    before = target.read_bytes()
                    self.assertFalse(tb.run("sync_policy","call")["ok"])
                    self.assertEqual(before, target.read_bytes())
                    self.assertEqual(signer.grant.call_count,v-1)
                    snap = k.versions.read_version(root/"tools","sync_policy")
                    manifest.write_text(json.dumps([snap.bundle_sha]),encoding="utf-8")
                    result = tb.run("sync_policy","call")
                    self.assertTrue(result["ok"], result.get("error"))
                    after = target.read_bytes()
                    self.assertEqual(after, f'{{"v":{v}}}'.encode())
                    rows = [json.loads(x) for x in ledger.read_bytes().splitlines()]
                    self.assertEqual(len(rows),v)
                    for field, raw in (("before",before),("after",after)):
                        self.assertEqual(rows[-1][field], hashlib.sha256(raw).hexdigest())
                    self.assertEqual(rows[-1]["source"],"sync_policy")


if __name__ == "__main__":
    unittest.main()

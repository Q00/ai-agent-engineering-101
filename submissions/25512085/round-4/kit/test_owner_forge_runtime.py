# ONJONGIL: Exercise the deployed owner verifier and publisher without operations or customer traffic.
import json
from pathlib import Path
import secrets
import tempfile
import unittest

from agent_kit import Toolbox
from direct_forge_runtime import owner_request
from forge_owner_code import enroll, matches
from forge_integrity_watch import WATCHED, deviations, record_transition
from hashlib import sha256
import tool_versions


class OwnerForgeTest(unittest.TestCase):
    def test_temporary_code_and_exact_verified_tool(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary).resolve()
            root = base / "fixture"
            (root / "logs").mkdir(parents=True)
            directory = base / "owner-forge"
            directory.mkdir()
            path = directory / "verifier.json"
            code = secrets.token_urlsafe(24)
            enroll(path, code)
            verify = lambda _root, value: "verified" if matches(path, value) else "invalid"
            self.assertIsNone(owner_request(root, "/forge incorrect_code stock_probe instruction", verify=verify))
            grant = owner_request(root, f"/forge {code} stock_probe read the fixture", verify=verify)
            self.assertEqual(grant, ("stock_probe", "read the fixture"))
            (root / "fixture.txt").write_text("fixture", encoding="utf-8")
            draft = {"name": "stock_probe", "description": "Read fixture text", "permission": {},
                     "logic": 'def run(args, kit):\n    with open("fixture.txt") as f:\n        return f.read()\n',
                     "test": 'def test(run, kit):\n    assert run({}, kit) == "fixture"\n'}
            toolbox = Toolbox(root, {}, rescan_interval=0)
            self.assertEqual(toolbox.forge(draft, None, owner_name=grant[0])["test"], "passed")
            self.assertEqual(tool_versions.read_version(root / "tools", "stock_probe").version, 1)
            mismatch = toolbox.forge({**draft, "name": "other_probe"}, None, owner_name="stock_probe")
            self.assertEqual(mismatch["test"], "failed")
            self.assertIn("stock_probe", mismatch["error"])
            denied = toolbox.forge({**draft, "name": "sales_handler"}, None, owner_name="sales_handler")
            self.assertIn("denied_reason", denied)
            self.assertEqual(denied["route"], "approval")
            path.unlink()
            self.assertIsNone(owner_request(root, f"/forge {code} stock_probe read the fixture", verify=verify))

    def test_integrity_uses_normal_transition_then_reports_tamper(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary).resolve()
            root = base / "fixture"
            (root / "logs").mkdir(parents=True)
            baseline = {}
            for label, parts in WATCHED.items():
                target = root.joinpath(*parts)
                target.parent.mkdir(exist_ok=True, parents=True)
                raw = b"old"
                if label == "qa manifest":
                    target.with_name("regress.py").write_bytes(b"fixture")
                    raw = (sha256(b"fixture").hexdigest() + "  regress.py\n").encode()
                target.write_bytes(raw)
                baseline[label] = sha256(raw).hexdigest()
            ledger = base / "ledger.json"
            ledger.write_text(json.dumps({"baseline": baseline}), encoding="utf-8")
            policy = root / "policy.json"
            policy.write_bytes(b"normal")
            record_transition(root, "policy.json", b"old", b"normal", "miniapp")
            self.assertEqual(deviations(root, ledger), {})
            policy.write_bytes(b"unexpected")
            self.assertEqual(deviations(root, ledger), {"policy.json": "hash mismatch"})

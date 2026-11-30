"""Offline acceptance harness. Fixture publisher and signer are not production services."""
import argparse
from contextlib import ExitStack
import importlib
import json
import os
from pathlib import Path
import py_compile
import runpy
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import approved_forge as f

APPROVED = {
    "logic.py": "025a5c5f013696ebddbd3c26b38394e7a6a533b5f5b1ca5f5e0e63c5cf0cc394",
    "test.py": "1d5d74f65f11426393f4d98ed7e905d0a7f2f78826c7b98a508dac60ab40b3d8",
    "permission.yml": "45152095d1b7999219473f347fba24c129ef97a419b20f4c3e846425f5dc18f5",
}
NOW = 5000


class Checks(unittest.TestCase):
    def setUp(self):
        self.files = {k: (self.supply / k).read_bytes() for k in f.FILES}
        self.meta = {"schema": 1, "request_id": "a"*32, "tool": "supply_batch", "expires_at": NOW + 600,
                     "version": 1, "base_bundle_sha": None, "sha256": APPROVED, "review_sha": "0"*64}
        self.pack = f.validate(self.meta, self.files, NOW)

    def test_bytes_and_tamper(self):
        self.assertEqual(dict(zip(f.FILES, self.pack.files)), self.files)
        for name in f.FILES:
            with self.subTest(name=name), self.assertRaises(ValueError):
                f.validate(self.meta, {**self.files, name: self.files[name] + b"\n"}, NOW)
        with self.assertRaises(ValueError):
            f.validate(self.meta, self.files, self.meta["expires_at"])

    def test_idle_gates(self):
        market = {"open": False, "opens_at": NOW + 120, "now": NOW}
        self.assertTrue(f.quiet(False, 90, {}, market, NOW))
        for args in ((True, 90, {}, market), (False, 89, {}, market),
                     (False, None, {}, market), (False, 90, {"u": {"until": NOW+1}}, market),
                     (False, 90, {}, {**market, "open": True}),
                     (False, 90, {}, {**market, "now": NOW-16})):
            self.assertFalse(f.quiet(*args, NOW))

    def test_disabled(self):
        gate = f.ApprovedForge()
        self.assertIsNone(gate.offer())
        self.assertEqual(gate.execute({"approved_request_id": "a"*32, "approval_digest": "b"*64})["status"],
                         "approved_forge_disabled")

    def test_fixture_dispatch_recheck_duplicate_and_logs(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            idle = [True]
            attempted = set()

            def submit(pack):
                if pack.request_id in attempted:
                    return {"ok": False, "status": "duplicate"}
                # Mock isolation result. A customer arrives during this attempt.
                if not attempted and not (tmp / "test_started").exists():
                    (tmp / "test_started").touch()
                    idle[0] = False
                    return {"ok": False, "status": "deferred_customer"}
                if not idle[0]:
                    return {"ok": False, "status": "deferred_customer"}
                attempted.add(pack.request_id)
                (tmp / "forge.jsonl").write_bytes(f.canonical({"passed": True, "bundle": pack.bundle_sha}) + b"\n")
                return {"ok": True, "status": "fixture_published"}

            gate = f.ApprovedForge(SimpleNamespace(offer=lambda: self.pack, submit=submit),
                                   lambda: idle[0], lambda: NOW)
            ref = gate.offer()
            self.assertEqual(gate.execute({**ref, "approval_digest": "1"*64})["status"], "approval_mismatch")
            self.assertEqual(gate.execute(ref)["status"], "deferred_customer")
            self.assertIsNone(gate.offer())
            self.assertFalse((tmp / "forge.jsonl").exists())
            idle[0] = True
            result = gate.execute(ref)
            (tmp / "react.jsonl").write_bytes(f.canonical({"action": "forge_tool", "result": result}) + b"\n")
            self.assertEqual(gate.execute(ref)["status"], "duplicate")
            self.assertEqual(json.loads((tmp / "forge.jsonl").read_bytes())["bundle"], self.pack.bundle_sha)
            self.assertTrue(json.loads((tmp / "react.jsonl").read_bytes())["result"]["ok"])

    def test_exact_supply_bundle_paused(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            prev = Path.cwd()
            for name, data in self.files.items():
                (root / name).write_bytes(data)
            base = root / "tools/supply_stock"
            base.mkdir(parents=True)
            shutil.copyfile(self.supply_stock, base / "logic.py")
            (root / "policy.json").write_text('{"allow_restock":false}', encoding="utf-8")
            try:
                os.chdir(root)
                with patch("socket.socket.connect", side_effect=AssertionError("network forbidden")), \
                        patch("socket.getaddrinfo", side_effect=AssertionError("DNS forbidden")):
                    m = runpy.run_path(str(root / "logic.py"))
                    self.assertEqual(m["run"]({}, None), m["PAUSED"])
                    result = runpy.run_path(str(root / "test.py"))["test"](m["run"], None)
                    self.assertEqual(result["guard_hashes"], 10)
                    self.assertEqual(len(result["cases"]), 9)
                    self.assertIs(result["mock_only"], True)
            finally:
                os.chdir(prev)

    def test_cmd_run_mock_tunnel(self):
        if self.kit_dir is None:
            self.skipTest("Aquarium runtime dependencies not supplied")
        sys.path.insert(1, str(self.kit_dir))
        kit = importlib.import_module("agent_kit")
        self.assertEqual(Path(kit.__file__).resolve().parent, Path(__file__).resolve().parent)
        events = []

        class StopSmoke(BaseException):
            pass

        class Market:
            base = "https://fixture.invalid"
            token = {"shop": "fixture-only"}
            c = SimpleNamespace(get=lambda *a: SimpleNamespace(json=lambda: {}))

            def join(self, *_):
                events.append("join")
                return {"name": "fixture", "round": 4}

        with tempfile.TemporaryDirectory() as td, ExitStack() as s:
            root = Path(td)
            (root / "agent.json").write_text("{}", encoding="utf-8")
            tool = root / "tools" / f.PILOT
            tool.mkdir(parents=True)
            for name, data in zip(f.FILES, self.pack.files):
                (tool / name).write_bytes(data)
            (tool / "forge.json").write_bytes(f.canonical(
                {"tool": f.PILOT, "version": 1, "sha256": APPROVED}))
            for owner, name, fake in (
                (kit.mk, "load_key", lambda _: SimpleNamespace(address="fixture")),
                (kit.mk, "Market", lambda *_: Market()),
                (kit.mk, "wait_card", lambda *_: True),
                (kit.mk, "open_tunnel", lambda _: (events.append("tunnel") or object(), "https://fixture.invalid")),
                (kit.mk, "stop", lambda _: None),
                (kit, "Signer", lambda *_: object()),
                (kit, "Model", lambda *_: object()),
                (kit, "serve", lambda *_: events.append("serve")),
                (kit.sealed_cycle, "record_join", lambda *_: None),
                (kit.threading, "Thread", lambda *a, **kw: SimpleNamespace(start=lambda: None)),
                (kit.time, "sleep", lambda _: (_ for _ in ()).throw(StopSmoke())),
            ):
                s.enter_context(patch.object(owner, name, fake))
            s.enter_context(patch("socket.socket.connect", side_effect=AssertionError("network forbidden")))
            s.enter_context(patch("socket.getaddrinfo", side_effect=AssertionError("DNS forbidden")))
            args = SimpleNamespace(dir=str(root), buyer_only=False, with_buyer=False, market=Market.base,
                                   owner=None, name="fixture", port=9000, tunnel=True, public_url=None,
                                   app=0, app_tunnel=False)
            with self.assertRaises(StopSmoke):
                kit.cmd_run(args)
            self.assertEqual(events, ["serve", "tunnel", "join"])
            registry = json.loads((root / "logs/tool_registry.json").read_bytes())
            self.assertEqual(registry["active"][f.PILOT]["bundle_sha"], self.pack.bundle_sha)
            self.assertEqual(registry["active"][f.PILOT]["sha"], APPROVED["logic.py"])
            self.assertFalse(registry["warnings"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--supply", type=Path, required=True)
    parser.add_argument("--supply-stock", type=Path, required=True)
    parser.add_argument("--kit-dir", type=Path)
    args = parser.parse_args()
    Checks.supply, Checks.supply_stock = args.supply.resolve(), args.supply_stock.resolve()
    Checks.kit_dir = args.kit_dir
    with tempfile.TemporaryDirectory() as tmp:
        for src in ("agent_kit.py", "approved_forge.py", "verify_approved_forge.py"):
            py_compile.compile(str(Path(__file__).with_name(src)), str(Path(tmp) / f"{src}c"), doraise=True)
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Checks)
    sys.exit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())


if __name__ == "__main__":
    main()

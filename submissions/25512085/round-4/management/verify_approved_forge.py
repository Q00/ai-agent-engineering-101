"""Offline acceptance harness. Fixture publisher and signer are not production services."""
import argparse
import asyncio
import copy
from collections import deque
from contextlib import ExitStack
import importlib
import io
from itertools import count
import json
import os
from pathlib import Path
import py_compile
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from uuid import UUID
from unittest.mock import patch

import approved_forge as f
import approved_forge_broker as broker
from approved_forge_control import set_switch
from approved_forge_market import RESTOCK_URL, refresh_restock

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
                     (False, 90, {}, {**market, "now": NOW-2, "opens_at": NOW-1}),
                     (False, 90, {}, {**market, "now": NOW-16})):
            self.assertFalse(f.quiet(*args, NOW))

    def test_official_restock_snapshot(self):
        class Response(io.BytesIO):
            status = 200

            def geturl(self):
                return RESTOCK_URL

        with tempfile.TemporaryDirectory() as td:
            snapshot = Path(td) / "restock-status.json"

            def sample(raw):
                def fetch(url, *, timeout):
                    self.assertEqual((url, timeout), (RESTOCK_URL, 4))
                    return Response(raw)
                return refresh_restock(snapshot, clock=lambda: NOW, fetch=fetch)

            closed = {"open": False, "now": NOW, "opens_at": NOW + 30}
            for bad in (f.canonical({**closed, "open": True}), f.canonical({**closed, "now": NOW - 16}),
                        b'{"open":true,"open":false,"now":5000,"opens_at":5030}',
                        b'{"open":false,"now":5000,"opens_at":Infinity}', b"x" * 8193):
                self.assertTrue(sample(f.canonical({**closed, "ignored": "not persisted"})))
                self.assertEqual(json.loads(snapshot.read_bytes()), closed)
                self.assertFalse(sample(bad))
                self.assertEqual(json.loads(snapshot.read_bytes()), {"open": True})

            def offline(*_args, **_kw):
                raise TimeoutError

            self.assertTrue(sample(f.canonical(closed)))
            self.assertFalse(refresh_restock(snapshot, fetch=offline))
            self.assertEqual(json.loads(snapshot.read_bytes()), {"open": True})

    def test_disabled(self):
        gate = f.ApprovedForge()
        self.assertIsNone(gate.offer())
        self.assertEqual(gate.execute({"approved_request_id": "a"*32, "approval_digest": "b"*64})["status"],
                         "approved_forge_disabled")

    def test_reservation_summary_handoff(self):
        from approved_forge_reservation_summary import loop, publish, zero_reservations
        import approved_forge_worker as worker
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            project = root / "project"
            (project / "logs").mkdir(parents=True)
            (project / "policy.json").write_bytes(b'{"allow_restock":true}')
            talk = project / "logs/talk.jsonl"
            talk.touch()
            summary = root / "tool-forge/approved-forge/shop-state/reservations.json"
            summary.parent.mkdir(parents=True)
            status = root / "restock.json"
            source = project / "reserved_units.json"
            source.write_bytes(b"{}")
            traces = []
            stop = SimpleNamespace(is_set=lambda: bool(traces), wait=lambda _: None)
            loop(project, stop, traces.append)
            self.assertTrue(zero_reservations(summary, time.time()))
            self.assertEqual(traces, ["[approved-forge] reservation summary updated"])
            os.utime(talk, (NOW-100, NOW-100))
            status.write_bytes(f.canonical({"open": False, "now": NOW, "opens_at": NOW+30}))
            with patch.object(worker, "PROJECT", project), patch.object(worker, "STATUS", status), \
                    patch.object(worker, "RESERVATIONS", summary), \
                    patch.object(worker, "refresh_restock", return_value=True), \
                    patch.object(worker.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout=b"QUIET")), \
                    patch.object(worker.time, "time", return_value=NOW):
                publish(source, summary, lambda: NOW-11)
                self.assertFalse(worker.gate())
                source.write_bytes(b'{"fixture-unit":{"until":9000}}')
                publish(source, summary, lambda: NOW)
                self.assertFalse(worker.gate())
                self.assertNotIn(b"fixture-unit", summary.read_bytes())
                source.write_bytes(b"{}")
                publish(source, summary, lambda: NOW)
                source.unlink()  # The worker must not need the source file.
                self.assertFalse(worker.gate())  # No supply-idle proof yet.
                activity = summary.with_name("supply-activity.json")
                activity.write_bytes(f.canonical({"schema": 1, "sampled_at": NOW, "idle": True}))
                self.assertTrue(worker.gate())
                with patch.object(worker, "refresh_restock", return_value=False):
                    self.assertFalse(worker.gate())  # Open or unknown window.
                activity.write_bytes(f.canonical({"schema": 1, "sampled_at": NOW, "idle": False}))
                self.assertFalse(worker.gate())
                publish(source, summary, lambda: NOW)
                self.assertFalse(worker.gate())

    def test_non_a2a_replacement_and_restore(self):
        if self.kit_dir is None:
            self.skipTest("Aquarium runtime dependencies not supplied")
        sys.path.insert(1, str(self.kit_dir))
        from tool_versions import read_version
        for pinned in (False, True):
            with self.subTest(pinned=pinned), tempfile.TemporaryDirectory() as td:
                root = Path(td).resolve()
                (root / ".approved-forge-clone").touch()
                (root / "switch.json").write_bytes(b'{"enabled":true}')
                for sub in ("inbox", "approvals", "requests", "results", "logs", "tools/.active",
                            "tools/.versions"):
                    (root / sub).mkdir(parents=True, exist_ok=True)
                srv = broker.Broker(root, lambda: True, lambda p: {
                    "passed": True, "paid": 0, "bundle_sha": p.bundle_sha}, clock=lambda: NOW)
                tool = "example_stock"
                def bundle(ver):
                    return {"permission.yml": f"name: {tool}\npermission:\n  handles: []\nversion: {ver}\n".encode(),
                            "logic.py": b"def run(args, kit): return None\n",
                            "test.py": b"def test(run, kit): return {'passed': True}\n"}
                oldfiles = bundle(1)
                hashes = {k: f.digest(v) for k, v in oldfiles.items()}
                base = f.digest(f.canonical({"name": tool, "version": 1, "sha256": hashes}))
                old = root / f"tools/.versions/{tool}/{base}" if pinned else root / "tools" / tool
                old.mkdir(parents=True)
                for k, v in oldfiles.items():
                    (old / k).write_bytes(v)
                (old / "forge.json").write_bytes(f.canonical({"tool": tool, "version": 1, "sha256": hashes}))
                pointer = root / "tools/.active" / f"{tool}.json"
                previous = f.canonical({"schema": 1, "name": tool, "version": 1, "bundle_sha": base})
                if pinned:
                    pointer.write_bytes(previous)
                req = "1" * 32
                inbox = root / "inbox" / req
                inbox.mkdir()
                files = bundle(2)
                for k, v in files.items():
                    (inbox / k).write_bytes(v)
                evidence = {"replay_turns": 300, "real_utterances": True, "wrong_issuances": 0, "fixture": True}
                meta = dict(self.meta, request_id=req, tool=tool, version=2, base_bundle_sha=base,
                            sha256={k: f.digest(v) for k, v in files.items()},
                            review_sha=f.digest(f.canonical(evidence)))
                pack = f.validate(meta, files, NOW)
                self.assertFalse(srv._base(f.validate({**meta, "base_bundle_sha": "0" * 64}, files, NOW))[0])
                same = f.validate({**meta, "version": 1, "base_bundle_sha": None}, files, NOW)
                self.assertFalse(srv._base(same)[0])
                self.assertEqual(srv.approve(req, meta, evidence, reviewed_bundle=pack.bundle_sha), pack)
                self.assertTrue(srv.submit(pack)["ok"])
                self.assertEqual(srv.tick(req), "published")
                self.assertEqual(read_version(srv.tools, tool).bundle_sha, pack.bundle_sha)
                self.assertEqual(srv.tick(req), "duplicate_or_reconcile")
                (root / "switch.json").write_bytes(b'{"enabled":false}')
                srv.rollback_new_pilot(req, pack.bundle_sha)
                self.assertEqual(read_version(srv.tools, tool).bundle_sha, base)
                self.assertEqual(pointer.read_bytes() if pointer.exists() else None, previous if pinned else None)

    def test_shop_adapter_idle_inputs(self):
        if self.kit_dir is None:
            self.skipTest("Aquarium runtime dependencies not supplied")
        kit = importlib.import_module("agent_kit")
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            project = base / "project"
            project.mkdir()
            store = base / "tool-forge" / "approved-forge"
            (store / "state").mkdir(parents=True)
            activity = SimpleNamespace(idle=lambda: True)
            mind = kit.Mind(project, {}, None, SimpleNamespace(forge_supply_activity=activity), {}, ["shop"])
            adapter = f.for_shop(mind)
            reservations = project / "reserved_units.json"
            reservations.write_bytes(b"{}")
            (store / "switch.json").write_bytes(b'{"enabled":true}')
            now = time.time()
            (store / "state" / "restock-status.json").write_bytes(
                f.canonical({"open": False, "now": now, "opens_at": now + 30}))
            self.assertFalse(adapter.gate())
            mind.last_a2a_at = time.monotonic() - 91
            self.assertTrue(adapter.enabled())
            self.assertTrue(adapter.gate())
            activity.idle = lambda: False
            self.assertFalse(adapter.gate())
            activity.idle = lambda: True
            mind.a2a_active = 1
            self.assertFalse(adapter.gate())
            mind.a2a_active = 0
            reservations.write_bytes(f.canonical({"unit": {"until": now + 30}}))
            self.assertFalse(adapter.gate())

    def test_switch_fail_closed_and_reload(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "switch.json"
            for raw in (None, b'{"enabled":false}', b'{"enabled":1}',
                        b'{"enabled":true,"enabled":true}', b'[["enabled",true]]', b'{'):
                if raw is not None:
                    p.write_bytes(raw)
                self.assertFalse(f.switch_enabled(p))
            gate = f.ApprovedForge(SimpleNamespace(offer=lambda: self.pack),
                                   lambda: True, lambda: NOW, enabled=lambda: f.switch_enabled(p))
            p.write_bytes(b'{"enabled":true}')
            ref = gate.offer()
            self.assertIsNotNone(ref)
            p.write_bytes(b'{"enabled":false}')
            self.assertIsNone(gate.offer())
            self.assertEqual(gate.execute(ref)["status"], "approved_forge_disabled")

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
                                   lambda: idle[0], lambda: NOW, enabled=lambda: True)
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

    def test_operations_clone_roundtrip(self):
        if self.kit_dir is None:
            self.skipTest("Aquarium runtime dependencies not supplied")
        kit = importlib.import_module("agent_kit")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            (root / ".approved-forge-clone").touch()
            switch = root / "switch.json"
            switch.write_bytes(b'{"enabled":false}')
            for path in ("inbox", "shop-inbox", "approvals", "requests", "results",
                         "logs", "tools/.active", "tools/.versions"):
                (root / path).mkdir(parents=True, exist_ok=True)
            request = self.pack.request_id
            proposal = root / "inbox" / request
            proposal.mkdir()
            for name, data in self.files.items():
                (proposal / name).write_bytes(data)
            # This is synthetic evidence of the schema, not a real 300-turn report.
            review = {"replay_turns": 300, "real_utterances": True, "wrong_issuances": 0, "fixture": True}
            meta = {**self.meta, "review_sha": f.digest(f.canonical(review))}
            runner = Path(__file__).with_name("approved_forge_fixture_runner.py")
            idle = [True]
            reports = []
            kernel_stage = os.environ.get("AQ_APPROVED_FORGE_KERNEL_STAGE")
            rejected_id = "b" * 32

            def sandbox(pack):
                if pack.request_id == rejected_id:
                    return {"passed": True, "paid": 0, "bundle_sha": "0" * 64}
                if kernel_stage:
                    if not reports:
                        command = ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                                   "-File", str(Path(kernel_stage) / "check-approved-forge-kernel.ps1"),
                                   "-Stage", kernel_stage]
                        result = subprocess.run(command, timeout=95, capture_output=True)
                        def records():
                            for line in result.stdout.splitlines():
                                if line.startswith(b"{"):
                                    yield json.loads(line)
                        evidence = list(records())
                        self.assertEqual(result.returncode, 0,
                                         result.stderr.decode("utf-8", errors="replace"))
                        launcher, report = evidence
                        self.assertEqual(launcher, {"exit": 0, "appcontainer": True, "capabilities": 0,
                                                    "job_active_process_limit": 1})
                        self.assertEqual((report["bundle_sha"], len(report["cases"]), report["paid"]),
                                         (pack.bundle_sha, 9, 0))
                        reports.append(report)
                        print("AppContainer valid; cases=9 paid=0", flush=True)
                        idle[0] = False
                    return reports[0]
                with tempfile.TemporaryDirectory(dir=root) as workdir:
                    job = Path(workdir)
                    inp, work = job / "input", job / "work"
                    inp.mkdir()
                    baseline = work / "tools/supply_stock"
                    baseline.mkdir(parents=True)
                    shutil.copyfile(self.supply_stock, baseline / "logic.py")
                    (work / "policy.json").write_text('{"allow_restock":false}', encoding="utf-8")
                    for name, data in zip(f.FILES, pack.files):
                        (inp / name).write_bytes(data)
                    (inp / "dispatch.json").write_bytes(f.canonical(
                        {"approval": meta, "validated_at": NOW, "bundle_sha": pack.bundle_sha}))
                    # Process isolation only: does not claim AppContainer/Shop SID.
                    cmd = [sys.executable, "-I", "-B", "-c",
                           "import runpy,sys; p=sys.argv.pop(1); sys.path.insert(0,p); "
                           "src=sys.argv.pop(1); runpy.run_path(src,run_name='__main__')",
                           str(runner.parent), str(runner), str(job)]
                    subprocess.run(cmd, check=True, timeout=25, cwd=work, capture_output=True)
                    report = json.loads((work / "report.json").read_bytes())
                    self.assertEqual((len(report["cases"]), report["paid"]), (9, 0))
                    reports.append(report)
                    if len(reports) == 1:
                        idle[0] = False
                    return report

            service = broker.Broker(root, lambda: idle[0], sandbox, clock=lambda: NOW)
            with self.assertRaisesRegex(ValueError, "disabled"):
                service.approve(request, meta, review, reviewed_bundle=self.pack.bundle_sha)
            set_switch(service, True)
            a2a_id = "c" * 32
            a2a_files = {**self.files, "permission.yml": self.files["permission.yml"].replace(
                b"permission:", b"permission:\n  handles: ['a2a']", 1)}
            self.assertNotEqual(a2a_files["permission.yml"], self.files["permission.yml"])
            a2a_source = root / "inbox" / a2a_id
            a2a_source.mkdir()
            for name, raw in a2a_files.items():
                (a2a_source / name).write_bytes(raw)
            a2a_meta = {**meta, "request_id": a2a_id,
                        "sha256": {name: f.digest(raw) for name, raw in a2a_files.items()}}
            a2a_pack = f.validate(a2a_meta, a2a_files, NOW)
            with self.assertRaisesRegex(ValueError, "A2A tools"):
                service.approve(a2a_id, a2a_meta, review, reviewed_bundle=a2a_pack.bundle_sha)
            self.assertFalse((root / "approvals" / a2a_id).exists())
            self.assertFalse(service.pointer.exists())
            with self.assertRaisesRegex(ValueError, "evidence incomplete"):
                service.approve(request, meta, {**review, "replay_turns": 299},
                                reviewed_bundle=self.pack.bundle_sha)
            if kernel_stage:
                bad = root / "inbox" / rejected_id
                shutil.copytree(proposal, bad)
                rejected = service.approve(rejected_id, {**meta, "request_id": rejected_id}, review,
                                           reviewed_bundle=self.pack.bundle_sha)
                self.assertTrue(broker.ShopClient(root, clock=lambda: NOW).submit(rejected)["ok"])
                self.assertEqual(service.work_once()[rejected_id], "sandbox_rejected")
                self.assertFalse(service.pointer.exists())
            pack = service.approve(request, meta, review, reviewed_bundle=self.pack.bundle_sha)
            toolbox = kit.Toolbox(root, {}, rescan_interval=0)
            options = {"approved_request_id": request, "approval_digest": pack.approval_digest}
            model_inputs = []
            by_id = getattr(self, "request_id_cutover", False)
            def complete(messages):
                model_inputs.extend(m["content"] for m in messages
                                    if m["content"].startswith(("Approved forge reference", "Submit the approved ")))
                args = {"approved_request": request} if by_id else options
                return json.dumps({"action": "forge_tool", "args": args})
            model = SimpleNamespace(complete=complete)
            mind = kit.Mind(root, {"run_minutes": 1, "max_steps": 1}, model, toolbox, {}, ["shop"])
            mind.context = lambda _: "fixture"
            diagnostic = []
            def trace(event, **fields):
                diagnostic.append({"event": event, **fields})
            client = broker.ShopClient(root, clock=lambda: NOW, report=trace)
            mind.approved_forge = f.ApprovedForge(client, lambda: idle[0], lambda: NOW,
                                                  enabled=lambda: f.switch_enabled(switch), trace=trace)
            self.assertEqual(mind.approved_forge.offer(), options)
            if by_id:
                self.assertEqual(mind.approved_forge.execute({"approved_request": "e" * 32})["status"],
                                 "approval_mismatch")
                self.assertEqual(toolbox.forge({"approved_request": request, "logic": "unapproved"},
                                               mind.approved_forge)["status"], "invalid_approval_reference")
                self.assertFalse((root / "shop-inbox" / f"{request}.json").exists())
            mind.run_once([])
            react = json.loads((root / "logs/react.jsonl").read_bytes())
            self.assertEqual(react["action"], "forge_tool")
            self.assertEqual(json.loads(react["observation"])["status"], "queued_for_isolated_test")
            if getattr(self, "diagnostic_cutover", False):
                self.assertEqual(len(model_inputs), 1)
                self.assertIn({"event": "delivery", "delivered": True,
                               "text_sha256": f.digest(model_inputs[0].encode())}, diagnostic)
                self.assertIn({"event": "forge_call", "approved": True,
                               "result": "queued_for_isolated_test"}, diagnostic)
                self.assertTrue(any(row["event"] == "poll" and row["result"] == "offered" for row in diagnostic))
                self.assertNotIn(pack.approval_digest, json.dumps(diagnostic))
            if by_id:
                self.assertIn(json.dumps({"action": "forge_tool", "args": {"approved_request": request}},
                                         sort_keys=True), model_inputs[0])
                self.assertNotIn(pack.approval_digest, model_inputs[0])
                self.assertIsNone(mind.approved_forge.prompt(options))
                self.assertEqual(json.loads((root / "shop-inbox" / f"{request}.json").read_bytes()),
                                 {"request_id": request, "approval_digest": pack.approval_digest})
            self.assertEqual(service.work_once()[request], "deferred")
            self.assertFalse(service.pointer.exists())
            if kernel_stage:
                self.assertFalse(any(json.loads(line)["passed"] for line in service.log.read_bytes().splitlines()))
            else:
                self.assertFalse(service.log.exists())
            idle[0] = True
            set_switch(service, False)
            self.assertEqual(service.work_once(), {})
            self.assertFalse(service.pointer.exists())
            set_switch(service, True)
            self.assertEqual(service.work_once()[request], "published")
            toolbox.load()
            registry = json.loads((root / "logs/tool_registry.json").read_bytes())
            self.assertEqual(registry["active"][f.PILOT]["bundle_sha"], pack.bundle_sha)
            self.assertEqual(service.tick(request), "duplicate_or_reconcile")
            self.assertEqual(client.submit(pack)["status"], "duplicate")
            logged = service.log.read_bytes().splitlines()
            self.assertEqual(len(logged), 2 if kernel_stage else 1)
            self.assertEqual(json.loads(logged[-1])["bundle_sha"], pack.bundle_sha)
            with self.assertRaisesRegex(ValueError, "disabled"):
                service.rollback_new_pilot(request, pack.bundle_sha)
            set_switch(service, False)
            service.rollback_new_pilot(request, pack.bundle_sha)
            self.assertFalse(service.pointer.exists())
            self.assertTrue((root / "tools/.versions" / f.PILOT / pack.bundle_sha / "logic.py").exists())
            self.assertEqual(service.log.read_bytes().splitlines(), logged)

    def test_cmd_run_mock_tunnel(self):
        if self.kit_dir is None:
            self.skipTest("Aquarium runtime dependencies not supplied")
        sys.path.insert(1, str(self.kit_dir))
        kit = importlib.import_module("agent_kit")
        self.assertEqual(Path(kit.__file__).resolve().parent, Path(__file__).resolve().parent)
        events = []
        def fake_thread(*_args, **kw):
            return SimpleNamespace(start=lambda: events.append("reservation-loop")
                                   if kw.get("name") == "forge-reservations" else None)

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
                (kit.threading, "Thread", fake_thread),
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
            expected = ["serve", "tunnel", "join"]
            if getattr(self, "reservation_cutover", False):
                expected.append("reservation-loop")
            self.assertEqual(events, expected)
            registry = json.loads((root / "logs/tool_registry.json").read_bytes())
            self.assertEqual(registry["active"][f.PILOT]["bundle_sha"], self.pack.bundle_sha)
            self.assertEqual(registry["active"][f.PILOT]["sha"], APPROVED["logic.py"])
            self.assertFalse(registry["warnings"])

    def test_pyc_quarantine_and_rollback(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "sealed_fixture.py"
            timestamp = 1700000000

            def put(raw):
                stage = root / "stage.py"
                stage.write_bytes(raw)
                os.utime(stage, (timestamp, timestamp))
                os.replace(stage, src)

            def loaded():
                return subprocess.check_output(
                    [sys.executable, "-I", "-B", "-c",
                     "import sys; sys.path.insert(0,sys.argv[1]); import sealed_fixture; print(sealed_fixture.TAG)",
                     str(root)], text=True).strip()

            put(b"TAG = 'old'\n")
            cached = Path(py_compile.compile(str(src), doraise=True,
                                            invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP))
            put(b"TAG = 'new'\n")
            self.assertEqual(loaded(), "old")  # Reproduce stale timestamp bytecode.
            quarantine = root / "quarantine"
            quarantine.mkdir()
            cached.rename(quarantine / "apply.pyc")
            self.assertEqual(loaded(), "new")
            py_compile.compile(str(src), doraise=True,
                               invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP)
            cached.rename(quarantine / "rollback.pyc")
            put(b"TAG = 'old'\n")
            self.assertEqual(loaded(), "old")
            self.assertEqual(len(list(quarantine.glob("*.pyc"))), 2)

    def test_a2a_route_and_artifact_match(self):
        if self.kit_dir is None:
            self.skipTest("Aquarium runtime dependencies not supplied")
        sys.path.insert(1, str(self.kit_dir))
        from a2a import helpers
        from a2a.server import request_handlers, routes, tasks
        kit = importlib.import_module("agent_kit")
        old = runpy.run_path(str(Path(__file__).with_name("agent_kit.before.py")))
        before = SimpleNamespace(agent_app=old["agent_app"])

        def sample(app, deferred, *, current=None, fixture=None, text="합성 요청", on_handler=None,
                   toolbox=None):
            trace = []
            holder = {}

            class Update:
                def __init__(self, **_):
                    pass

                def new_agent_message(self, parts):
                    return parts

                async def add_artifact(self, parts, name):
                    trace.append((name, parts))

                async def complete(self, msg):
                    trace.append(("completed", msg))

                async def requires_input(self, msg):
                    trace.append(("input_required", msg))

                async def reject(self, msg):
                    trace.append(("rejected", msg))

            def setup(**kw):
                holder["agent"] = kw["agent_executor"]
                return object()

            def call(name, args, **kw):
                self.assertEqual((name, kw["handler_kind"]), ("sales_handler", "a2a"))
                trace.append(("handler", args["text"], args["task_id"]))
                if on_handler:
                    self.assertEqual(mind.a2a_active, 1)
                    on_handler()
                value = {"defer": True} if deferred else {
                    "reply": "합성 결제서", "data": {"checkout_jwt": "fixture-only", "price": 123},
                    "state": "completed"}
                version = 74
                if current:
                    code, path, version = current
                    kit_stub = fixture.FakeKit()
                    ns = {"__file__": str(path)}
                    with patch("socket.socket.connect", side_effect=AssertionError("network forbidden")), \
                            patch("socket.getaddrinfo", side_effect=AssertionError("DNS forbidden")):
                        exec(code, ns)
                        ids = count(1)
                        ns.update(_fetch_inventory=lambda _kit: copy.deepcopy(list(fixture.STOCK)),
                                  _load_rules=lambda: {**copy.deepcopy(fixture.RULES), "private_all_sales": True},
                                  uuid=SimpleNamespace(uuid4=lambda: UUID(int=next(ids))),
                                  _now=lambda: 1_800_000_000)
                        value = ns["run"](args, kit_stub)
                    self.assertEqual(kit_stub.calls["pay"], 0)
                    trace.append(("signed", kit_stub.signed))
                return {"ok": True, "result": value, "_handler": {"version": version, "tool": name}}

            def deliver(event):
                trace.append(("mind_fallback", event.task))
                event.done.set()

            app_globals = app.__globals__
            observation = lambda *a, **kw: trace.append(("talk", a[5], kw["handler"]["version"]))
            with tempfile.TemporaryDirectory() as d, ExitStack() as ctx:
                root = Path(d)
                mind = kit.Mind(root, {}, None, None, {}, ["shop"])
                mind.deliver = deliver
                mind.finish_customer_wait = lambda _: {"reply": "합성 안내", "state": "input_required"}
                tb = toolbox if toolbox is not None else SimpleNamespace(ctx={})
                ctx.enter_context(patch.object(tb, "call", new=call, create=True))
                hooks = {"talk_seen": observation}
                if toolbox is None:
                    hooks["_auto_sales_handler"] = lambda *_: "sales_handler"
                ctx.enter_context(patch.dict(app_globals, hooks))
                ctx.enter_context(patch.object(kit.versions, "checkout_summary", return_value=None))
                ctx.enter_context(patch.object(helpers, "get_message_text", return_value=text))
                ctx.enter_context(patch.object(helpers, "get_data_parts", return_value=[]))
                ctx.enter_context(patch.object(helpers, "new_data_part", side_effect=lambda d: d))
                ctx.enter_context(patch.object(helpers, "new_text_part", side_effect=lambda s: s))
                ctx.enter_context(patch.object(tasks, "TaskUpdater", Update))
                ctx.enter_context(patch.object(request_handlers, "DefaultRequestHandler", side_effect=setup))
                ctx.enter_context(patch.object(routes, "create_jsonrpc_routes", return_value=[]))
                app(root, "fixture", mind, tb, [None])
                request = SimpleNamespace(current_task=SimpleNamespace(id="fixture-task", context_id="fixture-context"),
                                          message=SimpleNamespace(parts=[], HasField=lambda _: False))
                previous = Path.cwd()
                try:
                    os.chdir(root)
                    asyncio.run(holder["agent"].execute(request, None))
                finally:
                    os.chdir(previous)
                self.assertEqual(mind.a2a_active, 0)
            return trace

        for deferred in (False, True):
            with self.subTest(deferred=deferred):
                baseline = sample(before.agent_app, deferred)
                result = sample(kit.agent_app, deferred)
                self.assertEqual(result, baseline)
                self.assertEqual(result[0][0], "handler")
                self.assertEqual(any(k[0] == "mind_fallback" for k in result), deferred)
                self.assertEqual(any(k[0] == "data" for k in result), not deferred)

        if self.sales_project:
            sys.path.insert(2, str(self.sales_fixtures))
            fixture = importlib.import_module("regression_auto")
            tools = self.sales_project / "tools"
            snap = kit.versions.read_version(tools, "sales_handler")
            registry = self.sales_project / "logs/tool_registry.json"

            def pinned():
                return json.loads(registry.read_bytes())["active"]["sales_handler"]["bundle_sha"]

            self.assertEqual(pinned(), snap.bundle_sha)
            with tempfile.TemporaryDirectory() as d:
                path = Path(d) / "logic.py"
                source = snap.as_bytes()["logic.py"]
                self.assertEqual(f.digest(source), snap.sha)
                path.write_bytes(source)
                current = compile(path.read_bytes(), str(path), "exec"), path, snap.version
                texts = [x[1] for x in (*fixture.REGRESSIONS, *fixture.FOCUS.values())]
                texts += ["총각김치 있나요", "간편식 있나요", "청소기 무보증 주세요"]
                issued = 0
                for i in range(300):
                    text = texts[i % len(texts)]
                    kwargs = dict(current=current, fixture=fixture, text=text)
                    baseline = sample(before.agent_app, False, **kwargs)
                    result = sample(kit.agent_app, False, **kwargs)
                    self.assertEqual(result, baseline, f"routing mismatch at turn {i + 1}")
                    self.assertEqual(result[0][0], "handler")
                    issued += sum(len(row[1]) for row in result if row[0] == "signed")
                self.assertGreater(issued, 0)

                if self.real_talk:
                    self.assertEqual((snap.version, snap.sha), self.sales_pin)
                    utterances = deque(maxlen=300)
                    with self.real_talk.open("rb") as stream:
                        for line in stream:
                            try:
                                row = json.loads(line)
                            except ValueError:
                                continue
                            if (isinstance(row, dict) and row.get("handler_tool") == "sales_handler"
                                    and (self.talk_cutoff is None or row.get("ts", 0) <= self.talk_cutoff)
                                    and isinstance(row.get("text"), str) and row["text"].strip()):
                                utterances.append(row["text"])
                    self.assertEqual(len(utterances), 300)
                    boxes = []
                    replacements = getattr(self, "replacement_pack", None)
                    pilot_tools = [(f.PILOT, 1, self.files)]
                    if replacements:
                        fixture_hashes = json.loads((replacements / "verification.json").read_bytes())["sha256"]
                        pilot_tools = []
                        for name, ver in (("supply_stock", 8), ("supply_batch", 2)):
                            files = {leaf: (replacements / name / leaf).read_bytes() for leaf in f.FILES}
                            self.assertEqual({k: f.digest(v) for k, v in files.items()}, fixture_hashes[name])
                            pilot_tools.append((name, ver, files))
                    for with_pilot in (False, True):
                        root = Path(d) / f"replay-{int(with_pilot)}"
                        (root / "logs").mkdir(parents=True)
                        for name, ver, files in [("sales_handler", snap.version, snap.as_bytes())] + (
                                pilot_tools if with_pilot else []):
                            target = root / "tools" / name
                            target.mkdir(parents=True)
                            for fname, raw in files.items():
                                (target / fname).write_bytes(raw)
                            (target / "forge.json").write_bytes(f.canonical(
                                {"tool": name, "version": ver,
                                 "sha256": {k: f.digest(v) for k, v in files.items()}}))
                        tb = kit.Toolbox(root, {}, rescan_interval=0)
                        tb.load()
                        self.assertEqual(tb.handler("a2a"), "sales_handler")
                        for name, ver, files in pilot_tools:
                            self.assertEqual(name in tb.names(), with_pilot)
                            if with_pilot:
                                expected = f.digest(f.canonical({"name": name, "version": ver,
                                    "sha256": {k: f.digest(v) for k, v in files.items()}}))
                                self.assertEqual(tb.activation[name]["bundle_sha"], expected)
                        boxes.append(tb)
                    signed = 0
                    issued_units = []
                    for turn, text in enumerate(utterances, 1):
                        kwargs = dict(current=current, fixture=fixture, text=text)
                        a = sample(before.agent_app, False, toolbox=boxes[0], **kwargs)
                        b = sample(kit.agent_app, False, toolbox=boxes[1], **kwargs)
                        self.assertTrue(a == b, f"live utterance differential failed at turn {turn}")
                        self.assertTrue(b and b[0][0] == "handler", f"missing handler at turn {turn}")
                        signed += sum(len(row[1]) for row in b if row[0] == "signed")
                        if replacements:
                            issued_units.extend((turn, p.get("unit"), p.get("claim"), p.get("price"))
                                                for row in b if row[0] == "signed" for p in row[1])
                    print(json.dumps({"real_utterances": True, "replay_turns": 300,
                                      "matched_turns": 300, "fixture_signed": signed,
                                      "supply_batch_calls": 0, "actual_paid": 0,
                                      "wrong_issuances": None, "sales_sha": snap.sha,
                                      "bundle_sha": self.pack.bundle_sha if not replacements else None,
                                      "other_tool_calls": 0,
                                      "fixture_issuances": issued_units if replacements else None}), flush=True)

                # Interleave at the exact pointer commit: a new A2A has entered
                # the real executor and publish completes before its first reply.
                root = (Path(d) / "race").resolve()
                root.mkdir()
                (root / ".approved-forge-clone").touch()
                (root / "switch.json").write_bytes(b'{"enabled":true}')
                for folder in ("inbox", "approvals", "requests", "results", "logs",
                               "tools/.active", "tools/.versions"):
                    (root / folder).mkdir(parents=True, exist_ok=True)
                request = self.pack.request_id
                proposal = root / "inbox" / request
                proposal.mkdir()
                for name, raw in self.files.items():
                    (proposal / name).write_bytes(raw)
                review = {"replay_turns": 300, "real_utterances": True, "wrong_issuances": 0, "fixture": True}
                meta = {**self.meta, "review_sha": f.digest(f.canonical(review))}
                service = broker.Broker(root, lambda: True, lambda p: {
                    "passed": True, "paid": 0, "bundle_sha": p.bundle_sha}, clock=lambda: NOW)
                pack = service.approve(request, meta, review, reviewed_bundle=self.pack.bundle_sha)
                self.assertTrue(service.submit(pack)["ok"])
                kwargs = dict(current=current, fixture=fixture, text=texts[0])
                expected = sample(before.agent_app, False, **kwargs)
                self.assertTrue(any(row[0] == "data" for row in expected))
                real_link = os.link

                def interleave(src, dst):
                    def publish_during_a2a():
                        self.assertFalse(service.pointer.exists())
                        real_link(src, dst)
                        self.assertTrue(service.pointer.exists())
                    self.assertEqual(sample(kit.agent_app, False, on_handler=publish_during_a2a,
                                            **kwargs), expected)

                with patch.object(broker.os, "link", side_effect=interleave) as link:
                    self.assertEqual(service.tick(request), "published")
                    link.assert_called_once()
            self.assertEqual(kit.versions.read_version(tools, "sales_handler"), snap,
                             "sales handler changed; re-run at cutover")
            self.assertEqual(pinned(), snap.bundle_sha, "registry changed; re-run at cutover")
            print(json.dumps({"sales_version": snap.version, "sales_sha": snap.sha,
                              "matched_turns": 300, "fixture_signed": issued, "actual_paid": 0}))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--supply", type=Path, required=True)
    parser.add_argument("--supply-stock", type=Path, required=True)
    parser.add_argument("--kit-dir", type=Path)
    parser.add_argument("--sales-project", type=Path)
    parser.add_argument("--sales-fixtures", type=Path)
    parser.add_argument("--real-talk", type=Path)
    parser.add_argument("--sales-version", type=int)
    parser.add_argument("--sales-sha")
    parser.add_argument("--diagnostic-cutover", action="store_true")
    parser.add_argument("--request-id-cutover", action="store_true")
    parser.add_argument("--reservation-cutover", action="store_true")
    parser.add_argument("--replacement-pack", type=Path)
    parser.add_argument("--talk-cutoff", type=int)
    args = parser.parse_args()
    Checks.supply, Checks.supply_stock = args.supply.resolve(), args.supply_stock.resolve()
    Checks.kit_dir = args.kit_dir
    Checks.sales_project, Checks.sales_fixtures = args.sales_project, args.sales_fixtures
    Checks.real_talk = args.real_talk
    Checks.diagnostic_cutover = args.diagnostic_cutover
    Checks.request_id_cutover = args.request_id_cutover
    Checks.reservation_cutover = args.reservation_cutover
    Checks.replacement_pack, Checks.talk_cutoff = args.replacement_pack, args.talk_cutoff
    Checks.sales_pin = (args.sales_version, args.sales_sha)
    if args.real_talk and (not args.sales_project or not args.sales_version or not args.sales_sha
                           or not f.SHA.fullmatch(args.sales_sha)):
        parser.error("--real-talk requires --sales-project, --sales-version and --sales-sha")
    if bool(args.sales_project) != bool(args.sales_fixtures):
        parser.error("supply both --sales-project and --sales-fixtures")
    with tempfile.TemporaryDirectory() as tmp:
        for src in ("agent_kit.py", "approved_forge.py", "approved_forge_broker.py", "approved_forge_control.py",
                    "approved_forge_market.py", "approved_forge_worker.py",
                    "approved_forge_reservation_summary.py",
                    "approved_forge_fixture_runner.py", "approved_forge_kernel_clone.py", "verify_approved_forge.py"):
            py_compile.compile(str(Path(__file__).with_name(src)), str(Path(tmp) / f"{src}c"), doraise=True)
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Checks)
    sys.exit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())


if __name__ == "__main__":
    main()

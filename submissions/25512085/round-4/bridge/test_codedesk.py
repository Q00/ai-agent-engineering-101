"""Offline API integration using the real miniapp and shared Toolbox.forge."""

import asyncio
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest.mock import Mock, patch

import httpx

from codedesk import CodeDesk, datafile
from codedesk_forge import Rejected, canonical, check_candidate, toolbox_class
from codedesk_sandbox import Sandbox, SandboxUnavailable
from codedesk_test_runner import MockKit
import codedesk_test_runner as harness


from codex_keepalive import scripts_dir

SHARED = scripts_dir()
sys.path.insert(0, str(SHARED))
import miniapp
from codedesk_web import wrap_app

spec = importlib.util.spec_from_file_location("desk_real_kit", SHARED / "agent_kit.py")
kit = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {"maroo": types.ModuleType("maroo"),
                              "market_kit": types.SimpleNamespace(log=lambda *_: None, write_json=lambda *_: None)}):
    spec.loader.exec_module(kit)

CANDIDATE = {
    "name": "sum_tool", "description": "Add two numbers", "permission": {},
    "logic": "import httpx\n\ndef run(args, kit):\n    return args['a'] + args['b']\n",
    "test": "def test(run, kit):\n    assert run({'a': 1, 'b': 2}, kit) == 3\n"
            "    assert run({'a': -1, 'b': 1}, kit) == 0\n",
}


class Model:
    model = "offline-model"
    key = "fake-bridge-key-not-for-model"

    def __init__(self):
        self.entered, self.release = threading.Event(), threading.Event()
        self.calls = []

    def complete(self, messages, **limits):
        self.calls.append((messages, limits))
        self.entered.set()
        if not self.release.wait(4):
            raise TimeoutError("mock timed out")
        return json.dumps({"thought": "not part of the draft", "action": "forge_tool", "args": CANDIDATE})


class FakeSandbox:
    def __init__(self):
        self.calls = []
        self.fail = False
        self.block = False

    def verify(self, candidate):
        if self.block:
            raise SandboxUnavailable("mock blocked")
        self.calls.append(candidate)
        return {"ok": not self.fail, "probe": "mock", "exit": int(self.fail)}


class MockPermissionTests(unittest.TestCase):
    def test_no_declared_permissions_denies_token_signature_and_payment(self):
        fake = MockKit({})
        for operation in (
            lambda: fake.token("buyer"), lambda: fake.address("buyer"), lambda: fake.sign({}, "buyer"),
            lambda: fake.sign_jwt({}, "buyer"), lambda: fake.pay("test", 1),
        ):
            with self.assertRaises(PermissionError):
                operation()

    def test_mock_uses_declared_role_wallet_and_pay_limit(self):
        fake = MockKit({"identity": ["buyer"], "wallet": ["pay"], "pay_limit": 2})
        self.assertEqual(fake.token("buyer"), "test-only-buyer")
        self.assertEqual(fake.pay("test", 2 * 10**15), "0x" + "0" * 64)
        for operation in (lambda: fake.token("shop"), lambda: fake.sign({}, "buyer"),
                          lambda: fake.pay("test", 2 * 10**15 + 1), lambda: fake.pay("test", -1)):
            with self.assertRaises(PermissionError):
                operation()


class HarnessStartupTests(unittest.TestCase):
    def test_output_redirect_after_inode_guard_never_requests_create(self):
        for test_error in (None, AssertionError("not exposed")):
            with self.subTest(test_error=type(test_error).__name__):
                guarded = False

                def install_guard():
                    nonlocal guarded
                    guarded = True

                def open_sink(path, flags):
                    self.assertTrue(guarded)
                    self.assertEqual(path, "/dev/null")
                    self.assertEqual(flags, os.O_WRONLY)
                    return 7

                def exit_process(code):
                    raise SystemExit(code)

                fake_os = types.SimpleNamespace(
                    write=Mock(), _exit=Mock(side_effect=exit_process), dup=Mock(return_value=5),
                    O_WRONLY=os.O_WRONLY, open=Mock(side_effect=open_sink), dup2=Mock(), close=Mock(),
                )
                with patch.object(harness, "os", fake_os), patch.object(harness, "Path"), \
                        patch.object(harness, "sys", types.SimpleNamespace(argv=["/runner.py", "test"])), \
                        patch.object(harness, "guard", side_effect=install_guard), \
                        patch.object(harness, "run_test", side_effect=test_error) as exercise, \
                        patch.object(harness, "open", side_effect=PermissionError("O_CREAT denied"), create=True):
                    with self.assertRaises(SystemExit) as context:
                        harness.main()
                self.assertEqual(context.exception.code, 20 if test_error else 0)
                exercise.assert_called_once_with()
                fake_os.dup2.assert_any_call(7, 1)
                fake_os.dup2.assert_any_call(7, 2)
                fake_os.close.assert_called_once_with(7)
                verdict, data = fake_os.write.call_args.args
                self.assertEqual(verdict, 5)
                self.assertNotIn(b"not exposed", data)


class API(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="codedesk-test-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "logs").mkdir()
        self.model, self.sandbox = Model(), FakeSandbox()
        # Any accidental shared Toolbox.run test would try to access a missing signer and fail.
        self.toolbox = toolbox_class(kit)(self.root, {"tokens": {"shop": "fake-external-token"}})
        self.mind = types.SimpleNamespace(model=self.model, app_tools={}, history=[])

        def create(*args, **kwargs):
            self.desk = CodeDesk(*args, **kwargs, sandbox_factory=lambda: self.sandbox)
            self.addCleanup(self.desk.close)
            return self.desk

        self.addCleanup(setattr, kit, "cmd_run", kit.cmd_run)
        kit.cmd_run = lambda args: self.make(self.root, self.mind, self.toolbox, kit.Event, key=args.key)
        self.make = wrap_app(miniapp, kit, create)
        self.web = kit.cmd_run(types.SimpleNamespace(app_host="127.0.0.1", app_tunnel=True, key="owner-code-local"))
        self.addCleanup(self.model.release.set)
        script = self.req("GET", "/codedesk.js", headers={})
        self.assertEqual(script.status_code, 200)
        self.assertEqual(script.headers["cache-control"], "no-store")
        self.tokens = {"x-page-token": self.web.state.page_token,
                       "x-code-token": re.search(r'const codeToken = "([^"]+)"', script.text)[1]}
        self.payload = {"tool": "sum_tool", "requirements": "Add signed integer values", "request_id": "f" * 32,
                        "model_consent": True}

    def req(self, method, path="/api/code/jobs", *, headers=None, cookie=True, tls=True, **kwargs):
        async def send():
            transport = httpx.ASGITransport(app=self.web)
            cookies = {miniapp.COOKIE: "owner-code-local"} if cookie else {}
            proxy = {"cf-ray": "sample", "cf-visitor": '{"scheme":"https"}', "x-forwarded-proto": "https"} if tls else {}
            async with httpx.AsyncClient(transport=transport, base_url="http://test.trycloudflare.com", cookies=cookies) as client:
                return await client.request(method, path, headers={**proxy, **(self.tokens if headers is None else headers)}, **kwargs)
        return asyncio.run(send())

    def submit(self):
        response = self.req("POST", json=self.payload)
        self.assertEqual(response.status_code, 202, response.text)
        return response.json()

    def wait(self, job, state):
        for _ in range(120):
            response = self.req("GET", f"/api/code/jobs/{job['id']}")
            self.assertEqual(response.status_code, 200, response.text)
            result = response.json()
            if result["state"] == state:
                return result
            time.sleep(0.02)
        self.fail(f"Expected {state}, got {result}")

    def review(self):
        self.model.release.set()
        return self.wait(self.submit(), "review_required")

    def approve(self, job, **kwargs):
        hashes = {k: job["review"][k] for k in ("base_sha", "candidate_sha")}
        return self.req("POST", f"/api/code/jobs/{job['id']}/approve", json={"approved": True, **hashes}, **kwargs)

    def test_auth_and_no_public_routes(self):
        redirect = self.req("GET", "/?k=owner-code-local", cookie=False)
        self.assertEqual(redirect.status_code, 303)
        self.assertIn("Secure", redirect.headers["set-cookie"])
        self.assertEqual(redirect.headers["cache-control"], "no-store")
        self.assertEqual(self.req("GET", "/codedesk.js", cookie=False).status_code, 401)
        self.assertEqual(self.req("GET", cookie=False).status_code, 401)
        for headers in ({}, {"x-page-token": self.tokens["x-page-token"]}, {"x-code-token": self.tokens["x-code-token"]}):
            self.assertEqual(self.req("GET", headers=headers).status_code, 403)
            self.assertEqual(self.req("POST", headers=headers, json=self.payload).status_code, 403)
        self.assertEqual(self.req("GET", "/codedesk.js", headers={"sec-fetch-site": "cross-site"}).status_code, 403)
        self.assertEqual(self.req("GET", headers={**self.tokens, "sec-fetch-site": "cross-site"}).status_code, 403)
        self.assertEqual(self.req("GET", "/api/state", headers={}).status_code, 200)
        self.assertEqual(self.req("GET", "/codedesk.js", headers={}, tls=False).status_code, 403)
        self.assertEqual(self.req("GET", tls=False).status_code, 403)
        self.assertNotIn("/api/code", miniapp.PUBLIC_PATHS)
        self.web = kit.cmd_run(types.SimpleNamespace(app_host="0.0.0.0", app_tunnel=True, key="owner-code-local"))
        self.assertEqual(self.req("GET", "/codedesk.js").status_code, 404)
        self.assertEqual(self.req("GET", "/api/state").status_code, 200)
        self.web = self.make(self.root, self.mind, self.toolbox, kit.Event)
        self.assertEqual(self.req("GET", "/codedesk.js").status_code, 404)

    def test_fast_receipt_idempotency_capacity_and_no_autoapply(self):
        job = self.submit()  # model blocks until we release it below
        self.assertEqual(job["state"], "queued")
        self.assertTrue(self.model.entered.wait(1))
        self.assertTrue(self.model.calls)
        self.assertEqual(self.submit()["id"], job["id"])
        self.assertEqual(self.req("POST", json={**self.payload, "requirements": "different"}).status_code, 409)
        for i in range(4):
            self.assertEqual(self.req("POST", json={**self.payload, "request_id": f"{i:032x}"}).status_code, 202)
        self.assertEqual(self.req("POST", json={**self.payload, "request_id": "e" * 32}).status_code, 429)
        self.assertFalse((self.root / "tools" / "sum_tool").exists())
        self.model.release.set()
        review = self.wait(job, "review_required")
        self.assertEqual(self.mind.history, [])
        messages, limits = self.model.calls[0]
        self.assertEqual(limits, {"max_tokens": 6000, "timeout": 175})
        self.assertIn(kit.FORMAT, messages[0]["content"])
        self.assertNotIn(self.model.key, str(messages))
        self.assertIn("+def run", review["review"]["diff"])
        self.assertFalse((self.root / "tools" / "sum_tool").exists())

    def test_approval_promotes_only_after_second_isolation(self):
        job = self.review()
        self.assertEqual(self.req("GET", f"/api/code/jobs/{job['id']}", headers={}).status_code, 403)
        self.assertEqual(self.approve(job, headers={}).status_code, 403)
        wrong_hash = {"approved": True, "base_sha": None, "candidate_sha": "1" * 64}
        self.assertEqual(self.req("POST", f"/api/code/jobs/{job['id']}/approve", json=wrong_hash).status_code, 409)
        self.assertNotIn("sum_tool", self.toolbox.tools)
        self.assertEqual(self.approve(job).status_code, 202)
        self.wait(job, "applied")
        self.assertEqual(self.approve(job).status_code, 409)
        self.assertEqual(len(self.sandbox.calls), 2)
        self.assertEqual(self.toolbox.snapshot("sum_tool")["version"], 1)
        folder = self.desk.directory / job["id"]
        journal = (folder / "events.jsonl").read_text(encoding="utf-8")
        for word in ("offline-model", "approval", "candidate_sha", "installed_sha", "verification"):
            self.assertIn(word, journal)
        if sys.platform.startswith("linux"):
            self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
            self.assertEqual((folder / "candidate.json").stat().st_mode & 0o777, 0o600)

    def test_second_verification_failure_preserves_old_tool(self):
        first = self.review()
        self.assertEqual(self.approve(first).status_code, 202)
        self.wait(first, "applied")
        old = self.toolbox.snapshot("sum_tool")
        self.payload["request_id"] = "a" * 32
        second = self.review()
        self.sandbox.fail = True
        self.assertEqual(self.approve(second).status_code, 202)
        self.wait(second, "failed")
        self.assertEqual(self.toolbox.snapshot("sum_tool"), old)
        self.assertFalse((self.root / "tools" / ".new-sum_tool").exists())
        self.assertFalse((self.root / "tools" / ".deprecated").exists())

    def test_non_desk_forge_and_tests_denied_live_calls_preserved(self):
        with patch.object(kit.Toolbox, "forge") as forge:
            self.assertEqual(self.toolbox.forge(CANDIDATE)["test"], "denied")
            forge.assert_not_called()
        self.assertFalse((self.root / "tools" / "sum_tool").exists())
        self.assertFalse((self.root / "tools" / ".new-sum_tool").exists())
        with patch.object(kit.Toolbox, "run", return_value={"ok": True}) as live:
            self.assertFalse(self.toolbox.run("sum_tool", "test")["ok"])
            live.assert_not_called()
        first = self.review()
        self.assertEqual(self.approve(first).status_code, 202)
        self.wait(first, "applied")
        self.payload["request_id"] = "a" * 32
        second = self.review()
        previous = json.loads(self.model.calls[-1][0][1]["content"])["previous_source"]
        self.assertEqual(set(previous), {"permission.yml", "logic.py", "test.py"})
        self.assertEqual(self.approve(second).status_code, 202)
        self.wait(second, "applied")
        with patch.object(kit.Toolbox, "run", return_value={"ok": True}) as live:
            self.assertEqual(self.toolbox.run("sum_tool", "call"), {"ok": True})
            live.assert_called_once_with("sum_tool", "call", None, None)
        self.assertEqual(self.toolbox.snapshot("sum_tool")["version"], 2)
        self.assertTrue((self.root / "tools" / ".deprecated" / "sum_tool@1" / "forge.json").is_file())

    def test_candidate_hash_and_changed_base_become_stale(self):
        draft = self.review()
        (self.desk.directory / draft["id"] / "candidate.json").write_bytes(canonical({
            **CANDIDATE, "description": "tampered"}))
        self.assertEqual(self.approve(draft).status_code, 202)
        self.wait(draft, "stale")
        self.payload["request_id"] = "a" * 32
        first = self.review()
        self.payload["request_id"] = "b" * 32
        second = self.review()
        self.assertEqual(self.approve(first).status_code, 202)
        self.wait(first, "applied")
        self.assertEqual(self.approve(second).status_code, 202)
        self.wait(second, "stale")
        self.assertEqual(self.toolbox.snapshot("sum_tool")["version"], 1)

    def test_staged_tamper_during_promotion_never_installs(self):
        job = self.review()
        original_verify = self.sandbox.verify

        def mutate_staging(candidate):
            (self.root / "tools" / ".new-sum_tool" / "logic.py").write_text("tampered", encoding="utf-8")
            return original_verify(candidate)

        with patch.object(self.sandbox, "verify", side_effect=mutate_staging):
            self.assertEqual(self.approve(job).status_code, 202)
            self.wait(job, "stale")
        self.assertFalse((self.root / "tools" / "sum_tool").exists())
        self.assertFalse((self.root / "tools" / ".new-sum_tool").exists())

    def test_extra_staged_entry_during_promotion_never_installs(self):
        job = self.review()
        original_verify = self.sandbox.verify

        def add_extra_entry(candidate):
            (self.root / "tools" / ".new-sum_tool" / "extra.txt").write_text("extra", encoding="utf-8")
            return original_verify(candidate)

        with patch.object(self.sandbox, "verify", side_effect=add_extra_entry):
            self.assertEqual(self.approve(job).status_code, 202)
            self.wait(job, "stale")
        self.assertFalse((self.root / "tools" / "sum_tool").exists())
        self.assertFalse((self.root / "tools" / ".new-sum_tool").exists())

    def test_extra_final_entry_triggers_recovery_lock(self):
        job = self.review()
        parent = kit.Toolbox.forge

        def add_extra_entry(toolbox, candidate):
            out = parent(toolbox, candidate)
            (self.root / "tools" / "sum_tool" / "extra.txt").write_text("extra", encoding="utf-8")
            return out

        with patch.object(kit.Toolbox, "forge", add_extra_entry):
            self.assertEqual(self.approve(job).status_code, 202)
            self.wait(job, "recovery_required")
        self.assertFalse(self.toolbox.run("sum_tool", "call")["ok"])

    def test_failed_applied_write_quarantines_then_reconciles_without_repromotion(self):
        job = self.review()
        original = self.desk._event
        attempted = threading.Event()

        def fail_applied(record, state, *args, **proof):
            if state == "applied" and not attempted.is_set():
                attempted.set()
                raise OSError("injected one-time applied append failure")
            return original(record, state, *args, **proof)

        with patch.object(self.desk, "_event", side_effect=fail_applied):
            self.assertEqual(self.approve(job).status_code, 202)
            self.assertTrue(attempted.wait(2))
            self.assertFalse(self.toolbox.call("sum_tool", {})["ok"])
        self.desk.queue.join()
        self.assertEqual(self.wait(job, "applying")["state"], "applying")
        self.assertEqual(self.approve(job).status_code, 409)
        records = (self.desk.directory / job["id"] / "events.jsonl").read_bytes().splitlines()
        self.assertEqual(json.loads(records[-1])["state"], "applying")
        toolbox, restored = self.restart_after_last_event(job)
        self.assertTrue(restored.detail(job["id"])["recovered"])
        self.assertEqual(restored.detail(job["id"])["state"], "applied")
        self.assertEqual(toolbox.snapshot("sum_tool")["version"], 1)
        self.assertEqual(len(self.sandbox.calls), 2)
        with self.assertRaises(Rejected):
            restored.approve(job["id"], {"approved": True, "base_sha": job["review"]["base_sha"],
                                        "candidate_sha": job["review"]["candidate_sha"]})
        with patch.object(kit.Toolbox, "run", return_value={"ok": True}) as live:
            self.assertTrue(toolbox.run("sum_tool", "call")["ok"])
            live.assert_called_once()

    def test_rejection_block_and_restart(self):
        self.sandbox.block = True
        self.model.release.set()
        self.wait(self.submit(), "blocked")
        self.sandbox.block = False
        self.payload["request_id"] = "c" * 32
        review = self.review()
        self.assertEqual(self.req("POST", f"/api/code/jobs/{review['id']}/decline",
                                  json={"declined": True}).status_code, 200)
        self.wait(review, "blocked")
        self.payload["request_id"] = "a" * 32
        review = self.review()
        # Emulate a crash just before entering the shared forge.
        with self.desk.lock:
            job = self.desk.jobs[review["id"]]
            self.desk._event(job, "applying", approval=datafile(job["path"] / "plan.json"))
        self.desk.close()
        restored = CodeDesk(self.root, kit, self.toolbox, self.model, sandbox_factory=lambda: self.sandbox)
        self.addCleanup(restored.close)
        saved = restored.detail(review["id"])
        self.assertEqual(saved["state"], "failed")
        self.assertIn("interrupted", saved["message"])
        self.assertFalse((self.root / "tools" / "sum_tool").exists())
        self.assertEqual(restored.submit(self.payload)["id"], review["id"])

    def restart_after_last_event(self, job, *, remove_last=False):
        self.desk.close()
        if remove_last:
            events = self.desk.directory / job["id"] / "events.jsonl"
            events.write_bytes(b"".join(events.read_bytes().splitlines(keepends=True)[:-1]))
        toolbox = type(self.toolbox)(self.root, self.toolbox.ctx)
        self.assertEqual(toolbox.run("sum_tool", "call")["ok"], False)
        restored = CodeDesk(self.root, kit, toolbox, self.model, sandbox_factory=lambda: self.sandbox)
        self.addCleanup(restored.close)
        return toolbox, restored

    def test_restart_after_forge_installed_and_before_applied_event(self):
        first = self.review()
        self.assertEqual(self.approve(first).status_code, 202)
        self.wait(first, "applied")
        self.payload["request_id"] = "a" * 32
        job = self.review()
        self.assertEqual(self.approve(job).status_code, 202)
        self.wait(job, "applied")
        toolbox, restored = self.restart_after_last_event(job, remove_last=True)
        result = restored.detail(job["id"])
        self.assertEqual(result["state"], "applied")
        self.assertTrue(result["recovered"])
        self.assertEqual(toolbox.snapshot("sum_tool")["version"], 2)
        self.assertNotIn("sum_tool", toolbox.quarantined)
        self.assertEqual(len(self.sandbox.calls), 4)  # reconciliation does not re-test or re-forge

    def test_restart_started_unchanged_and_partial_forge(self):
        job = self.review()
        local = self.desk.jobs[job["id"]]
        plan = datafile(local["path"] / "plan.json")
        self.desk._event(local, "applying", approval=plan)
        self.desk._event(local, "applying", forge_started=plan)
        toolbox, restored = self.restart_after_last_event(job)
        self.assertEqual(restored.detail(job["id"])["state"], "failed")
        self.assertNotIn("sum_tool", toolbox.quarantined)
        restored.close()
        # An incomplete install (directory created without forge metadata) cannot be trusted.
        events = local["path"] / "events.jsonl"
        events.write_bytes(b"".join(events.read_bytes().splitlines(keepends=True)[:-1]))
        (self.root / "tools" / "sum_tool").mkdir()
        toolbox, restored = self.restart_after_last_event(job)
        self.assertEqual(restored.detail(job["id"])["state"], "recovery_required")
        self.assertIn("sum_tool", toolbox.quarantined)
        with self.assertRaises(Rejected):
            restored.submit({**self.payload, "request_id": "6" * 32})

    def test_post_install_mismatch_quarantines_and_persists(self):
        job = self.review()
        parent_forge = kit.Toolbox.forge

        def mismatch(instance, args):
            out = parent_forge(instance, args)
            return {**out, "version": 999}

        with patch.object(kit.Toolbox, "forge", mismatch):
            self.assertEqual(self.approve(job).status_code, 202)
            self.wait(job, "recovery_required")
        self.assertEqual(self.req("POST", json={**self.payload, "request_id": "b" * 32}).status_code, 409)
        self.assertFalse(self.toolbox.call("sum_tool", {})["ok"])
        toolbox, restored = self.restart_after_last_event(job)
        self.assertIn("sum_tool", toolbox.quarantined)
        self.assertEqual(restored.detail(job["id"])["state"], "recovery_required")

    def test_live_call_waits_until_promotion_releases_toolbox_lock(self):
        first = self.review()
        self.assertEqual(self.approve(first).status_code, 202)
        self.wait(first, "applied")
        self.payload["request_id"] = "a" * 32
        job = self.review()
        entered, release, waiting, ran = (threading.Event() for _ in range(4))
        observed = []

        def isolated(_candidate):
            entered.set()
            return {"ok": release.wait(3)}

        def live(instance, name, *_args):
            observed.append(instance.snapshot(name)["version"])
            ran.set()
            return {"ok": True}

        def call():
            waiting.set()
            self.toolbox.call("sum_tool", {})

        caller = threading.Thread(target=call)
        with patch.object(self.sandbox, "verify", isolated), patch.object(kit.Toolbox, "run", live):
            try:
                self.assertEqual(self.approve(job).status_code, 202)
                self.assertTrue(entered.wait(1))
                caller.start()
                self.assertTrue(waiting.wait(1))
                self.assertFalse(ran.wait(0.1))
            finally:
                release.set()
                if caller.ident:
                    caller.join(4)
            self.wait(job, "applied")
        self.assertEqual(observed, [2])

    def test_secrets_and_static_limits(self):
        response = self.req("POST", json={**self.payload, "requirements": self.model.key})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(self.model.calls)
        self.assertEqual(self.req("POST", json={**self.payload, "model_consent": False}).status_code, 400)
        for candidate in ({**CANDIDATE, "permission": {"exec": True}},
                          {**CANDIDATE, "permission": {"write": ["../escape"]}},
                          {**CANDIDATE, "permission": {"write": [".kit/app.key"]}},
                          {**CANDIDATE, "permission": {"write": ["app/index.html"]}},
                          {**CANDIDATE, "logic": "def runnable(args, kit): pass"},
                          {**CANDIDATE, "test": "def test(run, kit):\n    run({}, kit)\n"},
                          {**CANDIDATE, "logic": "import ctypes\n" + CANDIDATE["logic"]}):
            with self.assertRaises(Rejected):
                check_candidate(kit, "sum_tool", candidate)


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("bwrap"), "real smoke needs Linux bwrap")
class SandboxSmoke(unittest.TestCase):
    def test_probe_and_candidate(self):
        sandbox = Sandbox()
        passed = sandbox.verify(CANDIDATE)
        self.assertTrue(passed["ok"], passed)
        self.assertTrue(passed["test_verdict"], passed)
        self.assertEqual(passed["probe"], "passed")
        for source in ("def test(run, kit):\n    assert run({'a': 0, 'b': 0}, kit) == 1\n",
                       "def test(run, kit):\n    print('codedesk: test returned after calling run, JSON result checked')\n"):
            rejected = sandbox.verify({**CANDIDATE, "test": source})
            self.assertFalse(rejected["ok"], rejected)
            self.assertTrue(rejected["test_verdict"], rejected)

    def test_timeout_or_cpu_limit(self):
        result = Sandbox().verify({**CANDIDATE, "test": "def test(run, kit):\n    while True: pass\n"})
        self.assertFalse(result["ok"], result)
        self.assertFalse(result["test_verdict"], result)

    def test_mock_denies_undeclared_wallet_in_candidate(self):
        result = Sandbox().verify({**CANDIDATE,
            "logic": "def run(args, kit):\n    return kit.pay('test', 1)\n",
            "test": "def test(run, kit):\n    assert run({}, kit) == '0x' + '0' * 64\n"})
        self.assertFalse(result["ok"], result)
        self.assertTrue(result["test_verdict"], result)


if __name__ == "__main__":
    unittest.main()

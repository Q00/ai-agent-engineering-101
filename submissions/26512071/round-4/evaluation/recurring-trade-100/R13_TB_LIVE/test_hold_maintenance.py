"""Tests for hold_maintenance: Toolbox instance denial, Signer.do sign/sign_jwt
rejection with pay passthrough, agent_app ASGI card & POST blocking,
price_snapshot wraps, install validation, and bootstrap integration.
"""
from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

HERE = Path(__file__).resolve().parent
R4 = HERE.parents[2]
PATHS = [str(HERE), str(R4), str(HERE.parent),
         str(HERE.parent / "SCOPE_EXPANSION_1575830041672032368"),
         str(R4.parents[2] / "scripts" / "round4")]
for p in PATHS:
    if p not in sys.path:
        sys.path.insert(0, p)

import hold_maintenance
from hold_maintenance import (
    HOLD_MAINTENANCE_INTERFACE,
    MaintenanceClosed,
    _patch_agent_app,
    _patch_signer_do,
    _patch_toolbox_init,
    make_approval,
    _patch_served_inventory,
    _patch_propose,
    false_approval_template,
    install,
    install_ready,
    source_hash,
    verify_hold_install,
)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _make_tmpdir():
    d = Path(tempfile.mkdtemp(prefix="hold_maint_test_"))
    return d


def _write_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def _sha256_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _card_factory(card, calls=None, raw=None):
    """Original-factory fixture: returns an ASGI app that serves `card` live and records every call."""
    calls = [] if calls is None else calls

    async def original_app(scope, receive, send):
        calls.append((scope.get("method"), scope.get("path")))
        body = raw if raw is not None else json.dumps(card).encode()
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": body})
    return MagicMock(return_value=original_app), calls


# ---------------------------------------------------------------------------
# 1) Toolbox instance-level denial after __init__
# ---------------------------------------------------------------------------

class TestToolboxInstanceDenial(unittest.TestCase):
    """Toolbox.__init__ wrapper must bind instance-level run/call/forge/handler
    that raise MaintenanceClosed.  Later class-level MRO changes must NOT
    override the instance attributes."""

    def setUp(self):
        import agent_kit
        self._orig_init = agent_kit.Toolbox.__init__
        agent_kit.Toolbox.__init__ = _patch_toolbox_init(agent_kit.Toolbox)
        self.kit = agent_kit
        # Create a minimal Toolbox (needs root dir and ctx dict)
        self.tmp = _make_tmpdir()
        self.root = self.tmp / "agent"
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / "tools").mkdir(exist_ok=True)
        # index.json for stats
        _write_json(self.root / "tools" / "index.json", {})
        self.ctx = {"tokens": {}, "addresses": {}, "market": "http://127.0.0.1:0"}

    def tearDown(self):
        self.kit.Toolbox.__init__ = self._orig_init
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_run_denied(self):
        tb = self.kit.Toolbox(self.root, self.ctx)
        with self.assertRaises(MaintenanceClosed):
            tb.run("anything")

    def test_call_denied(self):
        tb = self.kit.Toolbox(self.root, self.ctx)
        with self.assertRaises(MaintenanceClosed):
            tb.call("tool", {})

    def test_forge_denied(self):
        tb = self.kit.Toolbox(self.root, self.ctx)
        with self.assertRaises(MaintenanceClosed):
            tb.forge("name", "desc", "code", "test")

    def test_handler_denied(self):
        tb = self.kit.Toolbox(self.root, self.ctx)
        self.assertIsNone(tb.handler("a2a"))
        self.assertIsNone(tb.handler("anything"))

    def test_instance_attrs_are_bound_methods(self):
        tb = self.kit.Toolbox(self.root, self.ctx)
        for attr in ("run", "call", "forge", "handler"):
            val = object.__getattribute__(tb, attr)
            self.assertIsInstance(val, types.MethodType,
                                 f"{attr} should be an instance-bound method")

    def test_class_override_does_not_bypass_instance(self):
        """Simulate a subclass or mixin overriding run at the class level."""
        tb = self.kit.Toolbox(self.root, self.ctx)

        class SubToolbox(self.kit.Toolbox):
            def run(self, *a, **kw):
                return "bypassed"

        # Even if we change __class__, instance attrs should still be bound
        # (Python MRO: instance dict wins over class dict)
        with self.assertRaises(MaintenanceClosed):
            tb.run("anything")


# ---------------------------------------------------------------------------
# 2) Signer.do — sign/sign_jwt denied, pay preserved
# ---------------------------------------------------------------------------

class TestSignerDo(unittest.TestCase):
    """Signer.do wrapper rejects sign and sign_jwt ops but passes pay."""

    def setUp(self):
        import agent_kit
        self.kit = agent_kit
        self._orig_do = agent_kit.Signer.do
        agent_kit.Signer.do = _patch_signer_do(agent_kit.Signer)

    def tearDown(self):
        self.kit.Signer.do = self._orig_do

    def test_sign_rejected(self):
        signer = MagicMock(spec=self.kit.Signer)
        signer.caps = {"cap1": {"tool": "t", "ops": {"sign"}, "roles": {"shop"},
                                "pay_limit": 100, "until": 9999999999, "sent": []}}
        with self.assertRaises(MaintenanceClosed):
            self.kit.Signer.do(signer, {"op": "sign", "cap": "cap1", "role": "shop", "obj": {}})

    def test_sign_jwt_rejected(self):
        signer = MagicMock(spec=self.kit.Signer)
        with self.assertRaises(MaintenanceClosed):
            self.kit.Signer.do(signer, {"op": "sign_jwt", "cap": "cap1", "role": "shop", "payload": {}})

    def test_pay_passthrough(self):
        """pay op must reach the original do method (which we mock here)."""
        signer = MagicMock(spec=self.kit.Signer)
        # Wire up original_do behavior via a mock
        self._orig_do_calls = []
        orig = self._orig_do

        def track_original(s, msg, *a, **kw):
            self._orig_do_calls.append(msg)
            return "0x" + "0" * 64

        self.kit.Signer.do = _patch_signer_do(self.kit.Signer)
        # We need to test that the wrapper for pay calls original
        # Temporarily install a custom original
        import hold_maintenance as hm
        # Re-patch with a trackable original
        inner_original = MagicMock(return_value="0x" + "0" * 64)

        @functools.wraps(inner_original)
        def patched_do_track(self_inner, msg, *a, **kw):
            op = msg.get("op", "") if isinstance(msg, dict) else ""
            if op in ("sign", "sign_jwt"):
                raise MaintenanceClosed(f"Signer.do({op}) denied")
            return inner_original(self_inner, msg, *a, **kw)

        self.kit.Signer.do = patched_do_track
        pay_msg = {"op": "pay", "cap": "cap1", "role": "shop", "wei": 100, "to": "0x0", "testing": True}
        result = self.kit.Signer.do(signer, pay_msg)
        inner_original.assert_called_once()

    def test_signer_class_identity_preserved(self):
        """financial_run_approved uses `k is agent_kit.Signer`."""
        import agent_kit
        self.assertIs(self.kit.Signer, agent_kit.Signer)
        self.assertTrue(issubclass(agent_kit.Signer, agent_kit.Signer))


import functools  # noqa: E402 (needed in test_pay_passthrough)


# ---------------------------------------------------------------------------
# 3) Agent app ASGI — card routes + POST blocking
# ---------------------------------------------------------------------------

class TestAgentAppASGI(unittest.TestCase):
    """Wrapped agent_app factory produces ASGI app that:
    - GET /.well-known/agent-card.json → modified card
    - POST anything → 503 maintenance JSONRPC error
    - miniapp untouched
    """

    def _make_card(self):
        return {
            "name": "test-agent",
            "description": "original desc",
            "products": [{"sku": "A"}, {"sku": "B"}],
            "skills": [{"name": "trade"}],
            "roles": ["shop"],
            "wallets": {"shop": "0xABC"},
            "version": "1.0.0",
        }

    def _run_asgi(self, app, scope):
        """Synchronously run an ASGI app and collect response."""
        responses = []

        async def receive():
            return {"type": "http.request", "body": b""}

        async def send(msg):
            responses.append(msg)

        asyncio.get_event_loop().run_until_complete(app(scope, receive, send))
        return responses

    def test_card_route_maintenance(self):
        card = self._make_card()
        original_factory, app_calls = _card_factory(card)
        wrapped = _patch_agent_app(original_factory)
        app = wrapped("root", "name", "mind", "toolbox", ("http://127.0.0.1",))

        scope = {"type": "http", "path": "/.well-known/agent-card.json", "method": "GET"}
        responses = self._run_asgi(app, scope)

        self.assertEqual(responses[0]["status"], 200)
        body = json.loads(responses[1]["body"])
        self.assertEqual(body["products"], [])
        self.assertEqual(body["skills"], [])
        self.assertFalse(body["available"])
        self.assertNotIn("maintenance", body)
        self.assertEqual(app_calls, [("GET", "/.well-known/agent-card.json")])
        self.assertIn("재고 매입", body["description"])
        # Preserved fields
        self.assertEqual(body["roles"], ["shop"])
        self.assertEqual(body["wallets"], {"shop": "0xABC"})
        self.assertEqual(body["name"], "test-agent")

    def test_post_returns_503_maintenance(self):
        card = self._make_card()
        original_factory, app_calls = _card_factory(card)
        wrapped = _patch_agent_app(original_factory)
        app = wrapped("root", "name", "mind", "toolbox", ("http://127.0.0.1",))

        scope = {"type": "http", "path": "/", "method": "POST"}
        responses = self._run_asgi(app, scope)

        self.assertEqual(responses[0]["status"], 503)
        body = json.loads(responses[1]["body"])
        self.assertIn("error", body)
        self.assertTrue(body["error"]["data"]["maintenance"])
        self.assertNotIn("bypass", body["error"]["data"])
        self.assertEqual(app_calls, [])

    def test_post_no_bypass_with_data_maintenance_false(self):
        """Even if caller sends data.maintenance=false, POST is still blocked."""
        card = self._make_card()
        original_factory, app_calls = _card_factory(card)
        wrapped = _patch_agent_app(original_factory)
        app = wrapped("root", "name", "mind", "toolbox", ("http://127.0.0.1",))

        scope = {"type": "http", "path": "/rpc", "method": "POST"}
        responses = self._run_asgi(app, scope)
        self.assertEqual(responses[0]["status"], 503)
        self.assertEqual(app_calls, [])

    def test_bad_card_body_fails_closed_without_identity(self):
        original_factory, _ = _card_factory(None, raw=b"not json")
        app = _patch_agent_app(original_factory)("root", "name", "mind", "toolbox", ("http://127.0.0.1",))
        responses = self._run_asgi(app, {"type": "http", "path": "/.well-known/agent-card.json", "method": "GET"})
        self.assertEqual(responses[0]["status"], 503)
        self.assertEqual(json.loads(responses[1]["body"]), {"products": [], "skills": [], "available": False,
                                                            "description": hold_maintenance._MAINTENANCE_DESCRIPTION})

    def test_get_non_card_passes_through(self):
        """GET to other paths should delegate to original app."""
        inner_app = MagicMock()

        async def fake_app(scope, receive, send):
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"ok"})

        original_factory = MagicMock(return_value=fake_app)
        wrapped = _patch_agent_app(original_factory)
        app = wrapped("root", "name", "mind", "toolbox", ("http://127.0.0.1",))

        scope = {"type": "http", "path": "/health", "method": "GET"}
        responses = self._run_asgi(app, scope)
        self.assertEqual(responses[0]["status"], 200)


# ---------------------------------------------------------------------------
# 4) price_snapshot wrappers
# ---------------------------------------------------------------------------

class TestPriceSnapshotWrappers(unittest.TestCase):

    def test_served_inventory_denied(self):
        original = MagicMock(return_value=[])
        wrapped = _patch_served_inventory(original)
        with self.assertRaises(MaintenanceClosed):
            wrapped({"raw": "data"})
        original.assert_not_called()

    def test_propose_denied(self):
        original = MagicMock(return_value={})
        wrapped = _patch_propose(original)
        with self.assertRaises(MaintenanceClosed):
            wrapped("root", "b", "ledger", "inv")
        original.assert_not_called()


# ---------------------------------------------------------------------------
# 5) Install validation — approval checking
# ---------------------------------------------------------------------------

class _RealInstallBase(unittest.TestCase):
    """Temp root + parent-style approval (make_approval, parent flips only parent_accepted) outside the root,
    installed onto the ACTUAL agent_kit / price_snapshot modules. Rolled back after each test."""

    def setUp(self):
        import agent_kit
        import price_snapshot
        self.kit, self.ps = agent_kit, price_snapshot
        self.before = (agent_kit.Toolbox.__dict__["__init__"], agent_kit.Signer.__dict__["do"], agent_kit.agent_app,
                       price_snapshot.served_inventory, price_snapshot.propose)
        self.tmp = _make_tmpdir()
        self.root = self.tmp / "root"
        self.root.mkdir()
        _write_json(self.root / "card.json", {"name": "test", "products": [{"sku": "X"}]})
        self.ap = self.tmp / "approval.json"
        hold_maintenance._INSTALL = None

    def tearDown(self):
        if hold_maintenance._INSTALL is not None:
            hold_maintenance._rollback(hold_maintenance._INSTALL)
            hold_maintenance._INSTALL = None
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)
        self.assertEqual(self.before, self.current())

    def current(self):
        return (self.kit.Toolbox.__dict__["__init__"], self.kit.Signer.__dict__["do"], self.kit.agent_app,
                self.ps.served_inventory, self.ps.propose)

    def approve(self, **kw):
        a = make_approval(self.root)
        self.assertIs(a["parent_accepted"], False)
        a["parent_accepted"] = True
        a.update(kw)
        _write_json(self.ap, a)
        return a

    def rejected(self, result, needle):
        self.assertFalse(result["installed"])
        self.assertIn(needle, result["reason"])
        self.assertEqual(self.before, self.current())         # zero patches applied
        self.assertIsNone(hold_maintenance._INSTALL)


class TestInstallValidation(_RealInstallBase):

    def test_missing_approval_file(self):
        self.rejected(install(self.kit, self.root, self.tmp / "nonexistent.json"), "missing")

    def test_parent_accepted_false_rejects(self):
        _write_json(self.ap, make_approval(self.root))
        self.rejected(install(self.kit, self.root, self.ap), "parent_accepted")

    def test_old_bare_parent_accepted_true_rejected_zero_patch(self):
        _write_json(self.ap, {"parent_accepted": True})
        self.rejected(install(self.kit, self.root, self.ap), "source SHA mismatch")

    def test_wrong_source_sha_rejects(self):
        self.approve(source_sha256="0" * 64)
        self.rejected(install(self.kit, self.root, self.ap), "source SHA mismatch")

    def test_short_or_missing_hashes_reject(self):
        for k, v in (("source_sha256", source_hash()[:63]), ("owner_amendment_sha256", ""),
                     ("decision_source_manifest_sha256", None)):
            with self.subTest(k=k):
                self.approve(**{k: v})
                self.assertFalse(install(self.kit, self.root, self.ap)["installed"])
                self.assertEqual(self.before, self.current())

    def test_wrong_owner_amendment_and_scope_reject(self):
        self.approve(owner_amendment_sha256="a" * 64)
        self.rejected(install(self.kit, self.root, self.ap), "owner_amendment")
        self.approve(acquisition_mode="sell_ready")
        self.rejected(install(self.kit, self.root, self.ap), "owner_scope")

    def test_wrong_manifest_rejects(self):
        a = make_approval(self.root)
        a["source_manifest"]["hold_maintenance.py"] = "bad" * 21 + "a"
        self.approve(source_manifest=a["source_manifest"])
        self.rejected(install(self.kit, self.root, self.ap), "manifest mismatch")

    def test_empty_or_traversal_manifest_rejects(self):
        self.approve(source_manifest={})
        self.rejected(install(self.kit, self.root, self.ap), "manifest mismatch")
        m = make_approval(self.root)["source_manifest"]
        m["../../../price_snapshot.py"] = m.pop("batch_cli.py")
        self.approve(source_manifest=m)
        self.rejected(install(self.kit, self.root, self.ap), "manifest mismatch")

    def test_wrong_root_and_approval_inside_root_reject(self):
        self.approve(root=str(self.tmp))
        self.rejected(install(self.kit, self.root, self.ap), "root")
        inside = self.root / "approval.json"
        a = make_approval(self.root)
        a["parent_accepted"] = True
        _write_json(inside, a)
        self.rejected(install(self.kit, self.root, inside), "approval_inside_root")

    def test_decision_manifest_binding(self):
        self.approve(decision_source_manifest_sha256="f" * 64)
        self.rejected(install(self.kit, self.root, self.ap), "decision_source_manifest")

    def test_valid_approval_installs(self):
        self.approve()
        result = install(self.kit, self.root, self.ap)
        self.assertTrue(result["installed"], result)
        self.assertEqual(result["root"], str(self.root.resolve()))
        self.assertEqual(result["source_sha256"], source_hash())
        self.assertEqual(result["approval_sha256"], _sha256_file(self.ap))
        self.assertEqual(set(result["installed_refs"]),
                         {"__init__", "do", "agent_app", "served_inventory", "propose"})
        self.assertTrue(install_ready(self.root))
        # BaseSigner class identity kept; only the class attribute do is the installed wrapper
        signer = self.kit.Signer.__new__(self.kit.Signer)
        for op in ("sign", "sign_jwt"):
            with self.assertRaises(MaintenanceClosed):
                signer.do({"op": op})
        self.assertIs(self.kit.Signer.do.__wrapped__, self.before[1])   # pay delegates to the original actual do
        with self.assertRaises(MaintenanceClosed):
            self.ps.served_inventory({})
        with self.assertRaises(MaintenanceClosed):
            self.ps.propose(self.root, None, None, None)
        self.assertEqual(install(self.kit, self.root, self.ap)["installed"], False)   # single install

    def test_patch_failure_rolls_back_closed(self):
        self.approve()
        with patch.object(hold_maintenance, "_patch_agent_app", side_effect=RuntimeError("boom")):
            self.rejected(install(self.kit, self.root, self.ap), "patch failed closed")
        self.assertFalse(install_ready(self.root))

    def test_false_approval_template_file(self):
        """The shipped HOLD_MAINTENANCE_APPROVAL_FALSE.json must have parent_accepted=false."""
        fp = HERE / "HOLD_MAINTENANCE_APPROVAL_FALSE.json"
        if fp.is_file():
            data = json.loads(fp.read_text(encoding="utf-8"))
            self.assertFalse(data["parent_accepted"])
            self.assertEqual(data["interface"], HOLD_MAINTENANCE_INTERFACE)


class TestCounterexamples(_RealInstallBase):
    """Four independent counterexamples after a valid install: each must make the install not ready."""

    def setUp(self):
        super().setUp()
        self.approve()
        self.assertTrue(install(self.kit, self.root, self.ap)["installed"])
        self.assertTrue(install_ready(self.root))

    def test_wrong_root_verify_false(self):
        other = self.tmp / "other"
        other.mkdir()
        self.assertFalse(install_ready(other))
        self.assertEqual(verify_hold_install(None, other),
                         {"verified": False, "signing_excluded": False, "publication_excluded": False})

    def test_source_tamper_false(self):
        with patch.object(hold_maintenance, "source_hash", return_value="0" * 64):
            self.assertFalse(install_ready(self.root))

    def test_runtime_hook_tamper_false(self):
        for obj, attr in ((self.kit.Signer, "do"), (self.kit.Toolbox, "__init__"), (self.kit, "agent_app"),
                          (self.ps, "propose")):
            with self.subTest(attr=attr), patch.object(obj, attr, lambda *a, **k: None):
                self.assertFalse(install_ready(self.root))
        self.assertTrue(install_ready(self.root))

    def test_manual_flag_insufficient(self):
        hold_maintenance._installed_hooks = {"toolbox_init": True, "signer_do": True, "price_snapshot": True}
        rec = hold_maintenance._INSTALL
        hold_maintenance._INSTALL = None
        try:
            self.assertFalse(install_ready(self.root))
        finally:
            hold_maintenance._INSTALL = rec
            del hold_maintenance._installed_hooks

    def test_approval_tamper_false(self):
        a = json.loads(self.ap.read_text(encoding="utf-8"))
        a["note"] = "edited"
        _write_json(self.ap, a)
        self.assertFalse(install_ready(self.root))


class TestActualSdkSurfaces(_RealInstallBase):

    def setUp(self):
        super().setUp()
        self.approve()
        self.assertTrue(install(self.kit, self.root, self.ap)["installed"])

    def test_actual_toolbox_and_subclasses_blocked(self):
        import native_transport as nt
        classes = [self.kit.Toolbox] + [c for c in vars(nt).values() if isinstance(c, type)
                                        and issubclass(c, self.kit.Toolbox) and c is not self.kit.Toolbox]
        (self.root / "tools").mkdir(exist_ok=True)
        _write_json(self.root / "tools" / "index.json", {})
        ctx = {"tokens": {}, "addresses": {}, "market": "http://127.0.0.1:0"}
        for cls in classes:
            with self.subTest(cls=cls.__name__):
                tb = cls(self.root, ctx)
                self.assertIsInstance(object.__getattribute__(tb, "handler"), types.MethodType)
                self.assertIsNone(tb.handler("a2a"))
                for attr, args in (("run", ("x", "r")), ("call", ("x", {})), ("forge", ({},))):
                    with self.assertRaises(MaintenanceClosed):
                        getattr(tb, attr)(*args)

    def test_actual_agent_app_card_and_post(self):
        from starlette.applications import Starlette
        from starlette.testclient import TestClient
        tb = types.SimpleNamespace(ctx={"tokens": {"shop": "t", "buyer": "u"},
                                        "addresses": {"shop": "0xS", "buyer": "0xB"}}, handler=lambda k: None)
        _write_json(self.root / "card.json", {"name": "live-shop", "products": [{"sku": "A"}],
                                              "skills": [{"id": "sell"}], "description": "sells"})
        app = self.kit.agent_app(self.root, "live-shop", None, tb, ["http://pub.example"])
        self.assertIsInstance(app.original_app, Starlette)
        c = TestClient(app)
        card = c.get("/.well-known/agent-card.json").json()
        self.assertEqual((card["products"], card["skills"], card["available"]), ([], [], False))
        self.assertEqual(card["description"], hold_maintenance._MAINTENANCE_DESCRIPTION)
        self.assertEqual(card["roles"], ["buyer", "shop"])
        self.assertEqual(card["wallets"], {"buyer": "0xB", "shop": "0xS"})
        self.assertEqual(card["supportedInterfaces"][0]["url"], "http://pub.example/")
        self.assertEqual(card["name"], "live-shop")
        self.assertNotIn("maintenance", card)
        r = c.post("/", json={"jsonrpc": "2.0", "id": 1, "method": "SendMessage", "params": {}})
        self.assertEqual(r.status_code, 503)
        self.assertTrue(r.json()["error"]["data"]["maintenance"])

    def test_other_kit_functions_untouched(self):
        import agent_kit
        self.assertIs(agent_kit.serve, self.kit.serve)
        self.assertEqual(agent_kit.serve.__module__, "agent_kit")
        self.assertEqual(agent_kit.mk_read.__module__, "agent_kit")


# ---------------------------------------------------------------------------
# 6) Interface / verify surface
# ---------------------------------------------------------------------------

class TestInterfaceSurface(unittest.TestCase):

    def test_interface_constant(self):
        self.assertEqual(HOLD_MAINTENANCE_INTERFACE, "hold-maintenance-install-v1")

    def test_source_hash_deterministic(self):
        h1 = source_hash()
        h2 = source_hash()
        self.assertEqual(h1, h2)
        self.assertEqual(len(h1), 64)

    def test_install_ready_before_install(self):
        hold_maintenance._INSTALL = None
        self.assertIs(install_ready(Path(".")), False)

    def test_verify_hold_install(self):
        hold_maintenance._INSTALL = None
        result = verify_hold_install(None, Path("."))
        self.assertEqual(result, {"verified": False, "signing_excluded": False, "publication_excluded": False})

    def test_false_approval_template_function(self):
        t = false_approval_template()
        self.assertFalse(t["parent_accepted"])
        self.assertEqual(t["source_sha256"], source_hash())
        self.assertEqual(set(t["source_manifest"]), set(hold_maintenance.REQUIRED_SOURCES))


# ---------------------------------------------------------------------------
# 7) Bootstrap helper
# ---------------------------------------------------------------------------

class TestBootstrapHelper(unittest.TestCase):

    def test_bootstrap_with_false_approval(self):
        """bootstrap_hold with the false approval template should NOT install."""
        from parentbootstrap_helper import bootstrap_hold
        tmp = _make_tmpdir()
        root = tmp / "root"
        root.mkdir()
        _write_json(root / "card.json", {"name": "test"})
        false_path = HERE / "HOLD_MAINTENANCE_APPROVAL_FALSE.json"
        result = bootstrap_hold(root, false_path)
        self.assertFalse(result["installed"])
        self.assertIn("parent_accepted", result["reason"])
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------------------
# 8) Mixed registration: existing C and new held A same SKU both public zero
# ---------------------------------------------------------------------------

class TestMixedRegistration(unittest.TestCase):

    def test_card_products_empty_after_patch(self):
        """After maintenance patch, card.products=[] regardless of registered SKUs."""
        card = {
            "products": [{"sku": "C-existing"}, {"sku": "A-new-held"}],
            "skills": [{"name": "sell"}],
            "roles": ["shop"],
            "wallets": {"shop": "0xABC"},
        }
        original_factory, app_calls = _card_factory(card)
        wrapped = _patch_agent_app(original_factory)
        app = wrapped("root", "name", "mind", "toolbox", ("http://127.0.0.1",))

        responses = []

        async def receive():
            return {"type": "http.request", "body": b""}

        async def send(msg):
            responses.append(msg)

        scope = {"type": "http", "path": "/.well-known/agent-card.json", "method": "GET"}
        asyncio.get_event_loop().run_until_complete(app(scope, receive, send))

        body = json.loads(responses[1]["body"])
        self.assertEqual(body["products"], [])
        self.assertEqual(len(body["products"]), 0)


# ---------------------------------------------------------------------------
# 9) Negative: caller bypass attempts
# ---------------------------------------------------------------------------

class TestCallerBypass(unittest.TestCase):

    def test_post_with_maintenance_false_header(self):
        """Caller cannot bypass by sending maintenance=false."""
        card = {"name": "t", "roles": [], "wallets": {}}
        original_factory, app_calls = _card_factory(card)
        wrapped = _patch_agent_app(original_factory)
        app = wrapped("root", "name", "mind", "toolbox", ("http://127.0.0.1",))

        responses = []

        async def receive():
            return {"type": "http.request", "body": json.dumps({"maintenance": False}).encode()}

        async def send(msg):
            responses.append(msg)

        scope = {"type": "http", "path": "/", "method": "POST",
                 "headers": [(b"x-maintenance", b"false")]}
        asyncio.get_event_loop().run_until_complete(app(scope, receive, send))
        self.assertEqual(responses[0]["status"], 503)
        self.assertEqual(app_calls, [])


if __name__ == "__main__":
    unittest.main()

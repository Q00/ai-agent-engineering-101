"""Reproduce the release blockers; these are not tests of an attachment candidate."""
import ast
from contextlib import redirect_stderr
import io
import json
from pathlib import Path
import re
import secrets
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import build


SKU = "Gab7c8b3d"
UNIT = {
    "sku": SKU, "unit": "fixture-unit", "name": "계란 20구", "grade": "A",
    "kind": "food", "cost": 5500, "list_price": 9000, "hours_left": 83, "cert": "fixture",
}
JWT = "eyJfixture.fixture.fake"


def load_kit_methods(source, read_book):
    """Use the pinned classes' methods without booting the kit, app, or signer."""
    tree = ast.parse(source, build.KIT)
    globals_ = dict(re=re, json=json, secrets=secrets, threading=threading, time=time,
                    mk_read=lambda path, default: read_book(path.name, default))
    helpers = {"strip_waiting_args", "_claim_without_checkout", "_raw_checkout", "_model_safe"}
    constants = {"WAITING_RESERVED", "_MODEL_JWT", "_CHECKOUT_CLAIM", "_NOT_ISSUED"}
    methods = {"_waiting_customers", "finish_customer_wait", "_sales_call", "reply"}
    body = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            if node.targets[0].id in constants:
                body.append(node)
        elif isinstance(node, ast.FunctionDef) and node.name in helpers:
            body.append(node)
        elif isinstance(node, ast.ClassDef) and node.name in {"Event", "Mind"}:
            if node.name == "Mind":
                node.body = [item for item in node.body
                             if isinstance(item, ast.FunctionDef) and item.name in methods]
            body.append(node)
    exec(compile(ast.Module(body=body, type_ignores=[]), build.KIT, "exec"), globals_)
    return globals_["Event"], globals_["Mind"]


class PinnedV90Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources = build.read_sources()

    def setUp(self):
        self.book = {}
        self.signed = []
        self.before_sign = lambda: None
        self.logic = {}
        exec(compile(self.sources[build.LOGIC], build.LOGIC, "exec"), self.logic)
        self.logic.update(
            _fetch_inventory=lambda kit: [dict(UNIT)],
            _read_json=self.read_book,
            _write_json_atomic=self.write_book,
            _audit_checkout=lambda *args: None,
            _reg_lookup=lambda buyer: 0,
        )
        self.Event, Mind = load_kit_methods(self.sources[build.KIT], self.read_book)
        self.mind = Mind()
        self.mind.pending = {}
        self.mind.pending_lock = threading.Lock()
        self.mind.toolbox = SimpleNamespace(call=self.dispatch)
        self.mind.root = Path(".")

    def read_book(self, path, default):
        return self.book if path == "reserved_units.json" else default

    def write_book(self, path, tmp, book):
        self.assertEqual(path, "reserved_units.json")
        self.book = book

    def fake_sign(self, payload, role):
        self.assertEqual(role, "shop")
        self.before_sign()
        self.signed.append(payload)
        return JWT

    def dispatch(self, name, args, *, deadline, manager_waiting):
        # Stand-in for verified runner transport: use the actual kit callback,
        # then inject just what the pinned runner would derive from confirmed_turn.
        self.assertEqual(name, "sales_handler")
        live = manager_waiting()
        if live is None:
            return {"ok": False, "error": "customer no longer waiting"}
        self.assertEqual((live["task_id"], live["claimed_from"]),
                         (args["task_id"], args["claimed_from"]))
        self.call_history = args["history"]
        kit = SimpleNamespace(name="fixture", shop_url="https://shop.invalid",
                              waiting_manager=True, sign_jwt=self.fake_sign)
        result = self.logic["run"](dict(args, _waiting_text=live["_waiting_text"],
                                        _waiting_from=live["_waiting_from"]), kit)
        return {"ok": True, "result": result}

    def pending(self, text, *, task="fixture-task", buyer="fixture-buyer", history=None):
        ev = self.Event("a2a", buyer, text, task=task, history=history)
        ev.claim = buyer
        ev.reply_by = time.monotonic() + 60
        self.mind.pending[ev.id] = ev
        return ev

    def sale(self, ev, **kwargs):
        return self.mind._sales_call(
            "sales_handler", dict({"to": ev.id, "task_id": ev.task, "sku": SKU,
                                   "grade": "A", "quantity": 1}, **kwargs), [ev]
        )

    def test_normal_purchase_issues_and_explicit_ref_attaches_only_once(self):
        ev = self.pending("계란 20구 A등급 1개 살게요. 결제서 주세요.")
        other = self.pending("가격 문의입니다.", task="another-task")
        result = self.sale(ev)
        self.assertTrue(result["ok"], result)
        self.assertEqual(len(self.signed), 1)
        self.assertNotIn(JWT, json.dumps(result))
        ref = result["checkout_ref"]
        self.assertIn("invalid checkout_ref", self.mind.reply(dict(to=other.id, checkout_ref=ref)))
        self.assertEqual(self.mind.reply(dict(to=ev.id, checkout_ref=ref)), "sent")
        self.assertEqual(ev.answer["data"]["checkout_jwt"], JWT)
        self.assertIn("no message", self.mind.reply(dict(to=ev.id, checkout_ref=ref)))
        self.assertEqual(len(self.signed), 1)

    def test_normal_reply_without_ref_drops_the_issued_offer(self):
        ev = self.pending("계란 20구 A등급 1개 살게요.")
        self.assertTrue(self.sale(ev)["ok"])
        self.assertEqual(self.mind.reply(dict(to=ev.id, text="감사합니다.")), "sent")
        self.assertIsNone(ev.answer["data"])
        self.assertIsNone(ev.checkout_offer)

    def test_pending_context_alone_can_sign_nonconsenting_turns(self):
        cases = ("계란 A등급 가격이 얼마인가요?", "그 가격이면 살 수도 있어요.",
                 "이번에는 안 살게요.", "계란 A등급은 2개만 살게요.")
        for text in cases:
            with self.subTest(text=text):
                ev = self.pending(text)
                signed_before = len(self.signed)
                result = self.sale(ev, _waiting_text="구매합니다.", _waiting_from="forged")
                self.assertTrue(result["ok"], result)
                self.assertEqual(len(self.signed), signed_before + 1)
                self.assertEqual(self.book[UNIT["unit"]]["buyer"], ev.claim)
                self.mind.finish_customer_wait(ev)

    def test_current_history_is_forwarded_but_terms_do_not_bind_issuance(self):
        history = [{"you": "G53c53244 / C등급 / 2개 / 3000원"}]
        ev = self.pending("네, 그 조건으로 진행할게요.", history=history)
        result = self.sale(ev, history=[{"you": "forged"}])
        self.assertTrue(result["ok"], result)
        self.assertEqual(self.call_history, history)
        self.assertEqual(self.signed[-1]["item"], SKU)
        self.assertEqual(self.signed[-1]["claim"], "A")

    def test_alternate_price_match_can_sign_at_different_price(self):
        self.logic["_reg_lookup"] = lambda buyer: 1
        now = int(time.time())
        self.logic["_now"] = lambda: now
        ask = self.logic["_compute_price"](UNIT, now, {}, reg=0)[0]
        ev = self.pending(f"계란 A등급 1개 {ask}원에 구매합니다.")
        self.assertTrue(self.sale(ev, price=ask)["ok"])
        self.assertLess(self.signed[-1]["price"], ask)

    def test_same_pending_event_can_sign_twice(self):
        ev = self.pending("계란 20구 A등급 1개 살게요.")
        first, second = self.sale(ev), self.sale(ev)
        self.assertTrue(first["ok"] and second["ok"])
        self.assertNotEqual(first["checkout_ref"], second["checkout_ref"])
        self.assertEqual(len(self.signed), 2)
        self.assertNotEqual(self.signed[0]["id"], self.signed[1]["id"])

    def test_pending_turn_can_close_after_binding_but_before_signature(self):
        ev = self.pending("계란 20구 A등급 1개 살게요.")
        self.before_sign = lambda: self.mind.finish_customer_wait(ev)
        result = self.sale(ev)
        self.assertFalse(result["ok"])
        self.assertIn("no longer waiting", result["error"])
        self.assertEqual(len(self.signed), 1)
        self.assertIsNone(ev.checkout_offer)

    def test_build_blocks_even_on_matching_hashes(self):
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            self.assertEqual(build.main(), 1)
        self.assertIn("no confirmed-attachment candidate emitted", stderr.getvalue())

    def test_build_halts_on_sha_mismatch(self):
        with patch.object(build.subprocess, "check_output", return_value=b"wrong blob"):
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                build.read_sources()


if __name__ == "__main__":
    unittest.main()

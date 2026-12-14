"""Exercise the deployed kit's JSON-RPC route with the same first-checkout selection as the market buyer."""
import importlib.util
import json
import sys
import tempfile
import unittest
import uuid
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


class CheckoutArtifactsTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        try:
            import httpx
            from a2a.server.routes import create_jsonrpc_routes
            kit = Path(__file__).resolve().parents[1] / "kit/agent_kit.py"
            spec = importlib.util.spec_from_file_location("shop_checkout_kit", kit)
            module = importlib.util.module_from_spec(spec)
            with patch.object(sys, "path", sys.path.copy()):
                spec.loader.exec_module(module)
        except ModuleNotFoundError as e:
            self.skipTest(f"run with the Round 4 kit environment ({e})")
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        toolbox = Mock(ctx={"tokens": {}, "addresses": {}})
        self.addresses = toolbox.ctx["addresses"]
        toolbox.handler.return_value = "a2a"
        self.respond = toolbox.call
        self.kit_module, self.root = module, Path(root.name)

        # There is no blocking I/O in the fixture. Running the fake tool inline also lets the
        # isolated loop shut down where the sandbox blocks asyncio's cross-thread socket wakeup.
        async def run_fixture(call, *args):
            return call(*args)

        module.asyncio = SimpleNamespace(to_thread=run_fixture)

        def routes(handler, *args, **kwargs):
            self.addAsyncCleanup(handler.aclose)
            return create_jsonrpc_routes(handler, *args, **kwargs)

        with patch("a2a.server.routes.create_jsonrpc_routes", routes):
            self.app = module.agent_app(Path(root.name), "Test Shop", None, toolbox, ["http://shop.test"])
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url="http://shop.test")
        self.addAsyncCleanup(self.client.aclose)
        self.turn = 0

    async def rpc(self, method, params):
        response = await self.client.post("/", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                                          headers={"A2A-Version": "1.0"})
        response.raise_for_status()
        body = response.json()
        self.assertNotIn("error", body)
        result = body["result"]
        return result.get("task", result)

    async def send(self, reply, data=None, task_id=None, text=None, buyer=None):
        self.turn += 1
        self.respond.return_value = {"ok": True, "result": {"reply": reply, "data": data}}
        msg = {"messageId": uuid.uuid4().hex, "role": "ROLE_USER", "parts": [{"text": text or f"문의 {self.turn}"}]}
        if buyer:
            msg["metadata"] = {"from": buyer}
        if task_id:
            msg["taskId"] = task_id
        return await self.rpc("SendMessage", {"message": msg})

    @staticmethod
    def parts(task):
        return [p["data"] for a in task.get("artifacts", []) for p in a.get("parts", []) if "data" in p]

    def selected(self, task):
        # Visit.talk caches artifacts in wire order and Visit.buy(agent) selects the first top-level JWT.
        data = self.parts(task)
        self.assertTrue(data, "a text-only answer must also overwrite the buyer's last_data")
        return next((x["checkout_jwt"] for x in data if x.get("checkout_jwt")), None)

    async def test_shop_food_checkout_checks_three_hours_at_signature_even_without_substitution(self):
        signer = object.__new__(self.kit_module.Signer)
        signer.keys, signer.caps = {"shop": object()}, {}
        perms = {"wallet": ["sign_jwt"], "identity": ["shop"]}
        now = 1797241140
        with patch.object(self.kit_module.time, "time", return_value=now), \
                patch.object(self.kit_module.mk, "jwt_sign", return_value="fixture") as sign:
            for terms in (None, [("snack", "C", 3230)]):
                cap = signer.grant("a2a_handler", perms, 10, terms)
                def attempt(expiry, kind="food"):
                    product = dict(kind=kind, expires_at=expiry)
                    payload = dict(item="snack", unit="sample", claim="C", price=3230,
                                   cert={"cert": product}, iat=now-900)
                    return signer.do(dict(op="sign_jwt", role="shop", payload=payload, cap=cap))
                sign.reset_mock()
                for expiry in (now-1, now+181, now+10800, None, "later", float("nan"), float("inf")):
                    with self.assertRaises(PermissionError):
                        attempt(expiry)
                sign.assert_not_called()
                self.assertEqual(attempt(now+10801), "fixture")
                self.assertEqual(attempt(None, "goods"), "fixture")
                self.assertEqual(signer.revoke(cap), [])

    async def test_substitute_choice_binds_the_real_handler_signer_hold_and_payment_artifact(self):
        import customer_scenarios as cases
        kit = cases.FixtureKit()
        spec = importlib.util.spec_from_file_location("consent_handler", Path(__file__).resolve().parents[1] / "tools/a2a_handler/logic.py")
        handler = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(handler)
        (self.root / "public").mkdir()
        (self.root / "ops").mkdir()
        expiry = int(time.time()) + 7 * 86400
        alternate = dict(sku="RICE-2", name="국산 백미 쌀 2kg", grade="B", price=4000,
                         units=["u-rice"], floor_price=3400, warranty_hours=24)
        catalog = self.root / "public/catalog.json"
        catalog.write_text(json.dumps({"items": [alternate]}))
        (self.root / "ops/demand_signal.json").write_text(json.dumps({"rows": [
            {"sku": "RICE-5", "name": cases.GOODS["namedRice"][1]}, alternate]}))
        unit = dict(unit="u-rice", sku="RICE-2", name=alternate["name"], grade="B", kind="food",
                    expires_at=expiry, cert={"cert": {"expires_at": expiry}, "sig": "fixture"})
        handler.path = lambda a, key, default, testing: self.root / default
        signer = object.__new__(self.kit_module.Signer)
        signer.keys, signer.caps = {"shop": object()}, {}

        def call(name, args):
            terms = args.pop("_checkout_terms", None)
            cap = signer.grant(name, {"wallet": ["sign_jwt"], "identity": ["shop"]}, 10, terms)
            signing = SimpleNamespace(testing=True, name=kit.name, shop_url=kit.shop_url, address=kit.address,
                                      sign_jwt=lambda p, r: signer.do(dict(op="sign_jwt", role=r, payload=p, cap=cap)))
            try:
                with patch.object(self.kit_module.mk, "jwt_sign", side_effect=lambda key, p: kit.sign_jwt(p, "shop")):
                    return {"ok": True, "result": handler.run(dict(args, inventory_fixture={"units": [unit]}), signing)}
            finally:
                signer.revoke(cap)

        self.respond.side_effect = call
        original = cases.CASES["F-11"][2][0][0]
        msg = {"messageId": uuid.uuid4().hex, "role": "ROLE_USER", "parts": [
            {"text": original}, {"data": {"from": "손님1", "locale": "ko"}}]}
        first = await self.rpc("SendMessage", {"message": msg})
        self.assertIsNone(self.selected(first))
        self.assertIn("4000 credits", str(first))
        self.assertEqual(self.respond.call_count, 1)
        self.assertEqual(kit.signed, {})
        holds = self.root / "holds.json"
        def active_holds():
            return {k: v for k, v in json.loads(holds.read_text()).items() if not k.startswith("_")}
        self.assertEqual(active_holds(), {})
        for buyer, text in [("손님2", "그걸로 주세요"), ("손님1", "가격만 확인했습니다."), ("손님1", "결제서 주세요")]:
            task = await self.send("", task_id=first["id"], text=text, buyer=buyer)
            self.assertIsNone(self.selected(task))
            self.assertEqual(active_holds(), {})
        # The price changed after the stock quote. A shopper's outstanding selection authorizes 4000 only.
        catalog.write_text(json.dumps({"items": [dict(alternate, price=4300)]}))
        stale = await self.send("", task_id=first["id"], text="네, 그걸로 주세요.", buyer="손님1")
        self.assertIsNone(self.selected(stale))
        self.assertEqual(kit.signed, {})
        self.assertEqual(active_holds(), {})
        quoted = await self.send("", text=original, buyer="손님1")
        accepted = await self.send("", task_id=quoted["id"], text="네, 그걸로 주세요.", buyer="손님1")
        jwt = self.selected(accepted)
        self.assertEqual((kit.signed[jwt]["unit"], kit.signed[jwt]["price"]), ("u-rice", 4300))
        self.assertEqual(json.loads(holds.read_text())["u-rice"]["checkout"]["checkout_jwt"], jwt)

    async def test_return_request_uses_only_the_same_buyers_pack(self):
        first = await self.send("현재 품절입니다.", text="쌀 5kg 있나요?", buyer="손님1")
        ask = "쌀 다시 들어왔나요? 지난번 규격이면 살게요."
        await self.send("응대", task_id=first["id"], text=ask, buyer="손님1")
        turn = self.respond.call_args.args[1]
        self.assertIn("쌀 5kg", turn["text"])
        self.assertEqual(turn["history"][0]["text"], "쌀 5kg 있나요?")
        await self.send("응대", task_id=first["id"], text=ask, buyer="손님2")
        self.assertEqual(self.respond.call_args.args[1]["text"], ask)
        self.assertEqual(self.respond.call_args.args[1]["history"], [])

    async def test_react_only_does_not_invoke_pricing_on_its_own(self):
        toolbox = Mock(tools={"stock_and_price": {}})
        mind = self.kit_module.Mind(self.root, {}, None, toolbox, {}, ["shop"])
        (self.root / "pay_log.json").write_text(json.dumps([
            {"ts": time.time(), "state": "confirmed", "units": [{"unit": "rice"}]}]))
        with patch.object(self.kit_module, "REACT_ONLY", True):
            mind.list_received_stock()
        toolbox.call.assert_not_called()
        self.assertFalse((self.root / "public/catalog.json").exists())

    async def test_confirmed_units_reach_the_shelf_and_pricing_failures_retry(self):
        # The receipt-driven retry path belongs only to the legacy mode.
        self.enterContext(patch.object(self.kit_module, "REACT_ONLY", False))
        toolbox = Mock(tools={"stock_and_price": {}})
        mind = self.kit_module.Mind(self.root, {}, None, toolbox, {}, ["shop"])
        (self.root / "public").mkdir()
        (self.root / "logs").mkdir(exist_ok=True)
        now = time.time()
        orders = [{"ts": now, "state": state, "units": [{"unit": uid}]} for state, uid in
                  (("confirmed", "rice"), ("pending", "egg"), ("sent", "tea"))]
        path = self.root / "pay_log.json"
        path.write_text(json.dumps(orders))
        def price(name, args):
            self.assertEqual((name, args), ("stock_and_price", {"mode": "dynamic"}))
            if toolbox.call.call_count == 1:
                return {"ok": True, "result": {"ok": False}}
            units = ["milk"] if toolbox.call.call_count == 2 else ["rice", "milk"]
            (self.root / "public/catalog.json").write_text(json.dumps({"items": [{"units": units, "price": 100}]}))
            return {"ok": True, "result": {"ok": True}}
        toolbox.call.side_effect = price
        mind.list_received_stock()
        mind.list_received_stock()
        path.write_text(json.dumps(orders + [{"ts": now, "state": "confirmed", "units": [{"unit": "milk"}]}]))
        mind.list_received_stock()
        with patch.object(self.kit_module.time, "time", return_value=now+50):
            mind.list_received_stock()
            mind.list_received_stock()
        self.assertEqual(toolbox.call.call_count, 3)
        log = [json.loads(s) for s in (self.root / "logs/react.jsonl").read_text().splitlines()]
        self.assertEqual([r["listed_units"] for r in log], [0, 1, 1])

    def signed_offer(self):
        wallet = self.kit_module.maroo.Wallet.generate()
        self.addresses["shop"] = wallet.address
        claims = dict(shop="Test Shop", shop_url="http://shop.test", price=13546, item="rice", claim="B",
                      unit="rice-unit", warranty_hours=24, iat=int(time.time()))
        token = self.kit_module.mk.jwt_sign(wallet, claims)
        offer = dict(checkout_jwt=token, price=13546, sku="rice", grade="B", unit="rice-unit",
                     warranty_hours=24, hold_until=claims["iat"] + 180)
        return dict(offer, checkouts=[offer])

    @staticmethod
    def said(task):
        return " ".join(p.get("text", "") for p in task["status"]["message"]["parts"])

    async def test_single_checkout_help_in_the_buyer_message_preserves_the_signed_artifact(self):
        data = self.signed_offer()
        task = await self.send("쌀 B 13546", data, text="서명이 안 맞아요. 결제서 다시 보내주세요.")
        message = self.said(task)
        self.assertIn("buy", message)
        self.assertIn("가게 이름(Test Shop)만", message)
        self.assertIn("서명", message)
        self.assertIn("출금", message)
        self.assertNotIn(data["checkout_jwt"], message)
        self.assertEqual(self.selected(task), data["checkout_jwt"])
        self.assertEqual(len(self.parts(task)), 1)
        self.assertEqual(self.parts(task)[0], data)

    async def test_no_buy_help_for_ambiguous_or_unverified_artifacts(self):
        data = self.signed_offer()
        offer, = data["checkouts"]
        for bad in ({"checkouts": []}, {"checkouts": [offer]}, dict(data, checkouts=[offer, offer]),
                    dict(data, checkout_jwt="different"), dict(data, price=1),
                    dict(data, checkouts=[dict(offer, grade="A")]),
                    dict(data, hold_until=1, checkouts=[dict(offer, hold_until=1)]),
                    dict(data, receipt={"sig_seller": "other"})):
            self.assertEqual(self.said(await self.send("견적", bad)), "견적")
        self.signed_offer()  # A different, unrelated in-memory test signing key.
        self.assertEqual(self.said(await self.send("견적", data)), "견적")

    async def test_reissue_selection_and_empty_turns_through_sdk(self):
        first = await self.send("첫 제안", {"checkout_jwt": "first", "checkouts": [{"checkout_jwt": "first"}]})
        task_id = first["id"]
        self.assertEqual(self.selected(first), "first")
        second = await self.send("재발급", {"checkout_jwt": "second", "checkouts": [{"checkout_jwt": "second"}]}, task_id)
        self.assertEqual(self.selected(second), "second")
        self.assertNotIn("first", str(self.parts(second)))
        price = await self.send("가격 안내", {"checkouts": []}, task_id)
        self.assertIsNone(self.selected(price))
        meta = {"stock_note": "입고 예정"}
        await self.send("재고", meta, task_id)
        third = await self.send("다른 상품 선택", {"checkout_jwt": "third"}, task_id)
        self.assertEqual(self.selected(third), "third")
        text = await self.send("이번에는 보류", task_id=task_id)
        self.assertIsNone(self.selected(text))
        self.assertIn(meta, self.parts(text))
        task = await self.rpc("GetTask", {"id": task_id, "historyLength": 20})
        self.assertIsNone(self.selected(task))
        self.assertEqual(task["id"], first["id"])
        self.assertEqual(task["contextId"], first["contextId"])
        self.assertTrue(any("첫 제안" in str(m.get("parts")) for m in task["history"]))
        self.assertIsNone(self.selected(await self.send("새 대화에서 가격만 안내")))

    async def test_cancel_clears_active_payment_but_preserves_other_artifacts(self):
        first = await self.send("재고 안내", {"catalog": ["A"]})
        await self.send("결제서", {"checkout_jwt": "to-cancel"}, first["id"])
        cancelled = await self.rpc("CancelTask", {"id": first["id"]})
        self.assertIsNone(self.selected(cancelled))
        self.assertIn({"catalog": ["A"]}, self.parts(cancelled))

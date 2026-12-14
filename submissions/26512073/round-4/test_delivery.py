"""Offline harness tests. No market tools are forged and no payments are made."""
import io
import json
from pathlib import Path
import sys
import time
import tempfile
import types
import unittest
import urllib.error
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "course_support"))
import agent_kit as kit
from checkout_delivery import CheckoutDelivery


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        runtime = (ROOT / ".runtime").resolve()
        runtime.mkdir(exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=runtime, prefix="delivery-test-")
        self.root = Path(temp.name).resolve()
        assert self.root.parent == runtime
        self.addCleanup(temp.cleanup)
        (self.root / "logs").mkdir()
        self.wallet = kit.maroo.Wallet.generate()
        self.url = "https://test.invalid"
        self.payload = {"id": "test-checkout", "shop": "test-shop", "shop_url": self.url,
                        "unit": "test-unit", "item": "test-sku", "price": 1000}
        self.token = kit.mk.jwt_sign(self.wallet, self.payload)
        self.store = CheckoutDelivery(self.root, self.wallet.address)

    def mind(self, model=None, toolbox=None):
        toolbox = toolbox or types.SimpleNamespace(tools={}, listing=lambda: "none")
        return kit.Mind(self.root, {"max_steps": 8}, model, toolbox,
                        {"name": "test-shop", "market": self.url, "shop_url": self.url,
                         "addresses": {"shop": self.wallet.address}}, ["shop"])

    def test_reference_forwards_exact_original_after_restart(self):
        view = self.store.for_model({"ok": True, "result": {"checkout_jwt": self.token}})
        self.assertNotIn(self.token, json.dumps(view))
        ref = view["result"]["checkout_ref"]
        restored = CheckoutDelivery(self.root, self.wallet.address)
        sent = restored.outgoing(None, self.url, checkout_ref=ref)
        self.assertEqual(sent["checkout_jwt"], self.token)
        self.assertEqual(kit.mk.jwt_payload(sent["checkout_jwt"], self.wallet.address), self.payload)

    def test_corrupted_raw_token_does_not_complete_customer_event(self):
        mind = self.mind()
        ref = mind.checkout_delivery.remember(self.token)["checkout_ref"]
        h, b, sig = self.token.split(".")
        changed = dict(self.payload, shop_url="https://typo.invalid")
        bad = h + "." + kit.mk.b64url(kit.mk.canon(changed)) + "." + sig
        event = mind.deliver(kit.Event("a2a", "test", "buy"))
        answer = mind.reply({"to": event.id, "data": {"checkout_jwt": bad}})
        self.assertIn("error", answer)
        self.assertFalse(event.done.is_set())
        self.assertEqual(mind.reply({"to": event.id, "checkout_ref": ref}), "sent")
        self.assertEqual(event.answer["data"]["checkout_jwt"], self.token)

    def test_wrong_price_and_old_tunnel_are_rejected(self):
        ref = self.store.remember(self.token)["checkout_ref"]
        with self.assertRaises(ValueError):
            self.store.outgoing({"price": 1}, self.url, ref)
        with self.assertRaises(ValueError):
            self.store.outgoing(None, "https://new-tunnel.invalid", ref)

    def test_nested_tool_arguments_resolve_without_changing_the_model_args(self):
        ref = self.store.remember(self.token)["checkout_ref"]
        args = {"body": {"checkout_ref": ref, "price": 1000}}
        resolved = self.store.for_tool(args)
        self.assertEqual(resolved["body"]["checkout_jwt"], self.token)
        self.assertNotIn("checkout_jwt", args["body"])
        self.assertNotIn("checkout_ref", resolved["body"])

    def test_untrusted_incoming_token_is_not_exposed_to_model(self):
        view = self.store.for_model({"checkout_jwt": "broken"}, strict=False)
        self.assertNotIn("checkout_jwt", view)
        self.assertIn("checkout_delivery_error", view)

    def test_corrupt_store_is_not_silently_erased(self):
        self.store.remember(self.token)
        self.store.path.write_text('{"version":1,"records":{"wrong":"broken"}}', encoding="utf-8")
        before = self.store.path.read_bytes()
        with self.assertRaises(ValueError):
            CheckoutDelivery(self.root, self.wallet.address)
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_tool_cannot_invent_a_checkout_reference(self):
        for ref in ("invented-hash", self.token, [], None):
            with self.assertRaises(ValueError):
                self.store.for_model({"checkout_ref": ref, "price": 1000})
        ref = self.store.remember(self.token)["checkout_ref"]
        self.assertEqual(self.store.for_model({"checkout_ref": ref}), {"checkout_ref": ref})

    def test_maintenance_pauses_after_one_cycle(self):
        mind = self.mind()
        mind.agent["repair_only"] = True
        with patch.object(mind, "run_once") as cycle, patch.object(kit, "log"):
            mind.loop()
        cycle.assert_called_once()
        self.assertIn("maintenance cycle completed", mind.model_blocked)

    def test_unreviewed_trading_stops_before_model_or_market_initialization(self):
        (self.root / 'agent.json').write_text('{"trading_enabled":false}', encoding='utf-8')
        args = types.SimpleNamespace(dir=str(self.root), repair_only=False)
        with patch.object(kit, 'Model') as model, patch.object(kit.mk, 'Market') as market:
            with self.assertRaises(SystemExit) as stopped:
                kit.cmd_run(args)
        self.assertIn('Normal trading is paused', str(stopped.exception))
        model.assert_not_called()
        market.assert_not_called()

    def test_rejected_response_is_recorded_and_model_can_resubmit(self):
        token = "offline-registration-secret"
        key = "offline-provider-secret"
        bad = '{"action":"forge_tool","args": broken ' + token + key
        responses = iter([bad, '{"action":"forge_tool","args":{"name":"fixture"}}',
                          '{"action":"sleep","args":{"seconds":30}}'])
        def complete(messages):
            if len(messages) > 3 and messages[-2].get("content") == bad:
                self.assertIn("REJECTED RESPONSE", messages[-1]["content"])
            return next(responses)
        model = types.SimpleNamespace(complete=complete, key=key,
                                      last_response_meta={"finish_reason": "length"})
        toolbox = types.SimpleNamespace(tools={}, listing=lambda: "none",
                                        forge=Mock(return_value={"test": "passed"}))
        mind = self.mind(model, toolbox)
        mind.ctx["tokens"] = {"shop": token}
        with patch.object(kit, "log"):
            mind.run_once([])
        toolbox.forge.assert_called_once_with({"name": "fixture"})
        logs = (self.root / "logs/react.jsonl").read_text(encoding="utf-8")
        self.assertNotIn(token, logs)
        self.assertNotIn(key, logs)
        entry = json.loads(logs.splitlines()[0])
        self.assertEqual(entry["action"], "invalid_model_response")
        self.assertEqual(entry["response_meta"]["finish_reason"], "length")
        self.assertIn("[credential redacted]", entry["raw"])

    def test_disk_failure_does_not_register_an_unsaved_checkout(self):
        with patch("checkout_delivery.os.replace", side_effect=OSError("test disk failure")):
            with self.assertRaises(OSError):
                self.store.remember(self.token)
        self.assertFalse(self.store.records)

    def test_model_loop_uses_reference_without_retyping_signed_data(self):
        event = kit.Event("a2a", "test", "buy")
        count = 0
        def complete(messages):
            nonlocal count
            count += 1
            self.assertNotIn(self.token, json.dumps(messages))
            if count == 1:
                return json.dumps({"action": "fixture_checkout", "args": {}})
            if count == 2:
                ob = json.loads(messages[-1]["content"].removeprefix("Observation: "))
                return json.dumps({"action": "reply", "args": {
                    "to": event.id, "checkout_ref": ob["result"]["checkout_ref"]}})
            return '{"action":"sleep","args":{"seconds":30}}'
        toolbox = types.SimpleNamespace(tools={"fixture_checkout": {}}, listing=lambda: "fixture",
            call=lambda *args: {"ok": True, "result": {"checkout_jwt": self.token}})
        mind = self.mind(types.SimpleNamespace(complete=complete), toolbox)
        mind.pending[event.id] = event
        with patch.object(kit, "log"):
            mind.run_once([event])
        self.assertTrue(event.done.is_set())
        self.assertEqual(event.answer["data"]["checkout_jwt"], self.token)

    def test_exhausted_quota_pauses_once_and_answers_new_visitors(self):
        mind = self.mind()
        event = mind.deliver(kit.Event("a2a", "test", "buy"))
        with patch.object(mind, "run_once", side_effect=kit.ModelUnavailable("exhausted")) as call, patch.object(kit, "log"):
            mind.loop()
        call.assert_called_once()
        self.assertTrue(event.done.is_set())
        self.assertEqual(mind.model_blocked, "exhausted")
        self.assertTrue(mind.deliver(kit.Event("a2a", "test", "hello")).done.is_set())

    def test_repair_mode_does_not_call_live_trading_tool(self):
        steps = iter(['{"action":"wholesale_buy","args":{}}',
                      '{"action":"sleep","args":{"seconds":30}}'])
        toolbox = types.SimpleNamespace(tools={"wholesale_buy": {}}, listing=lambda: "buy", call=Mock())
        mind = self.mind(types.SimpleNamespace(complete=lambda _: next(steps)), toolbox)
        mind.agent["repair_only"] = True
        with patch.object(kit, "log"):
            mind.run_once([])
        toolbox.call.assert_not_called()
        records = (self.root / "logs/react.jsonl").read_text(encoding="utf-8")
        self.assertIn("repair-only", records)

    def test_repair_signer_blocks_pay_even_if_called_directly(self):
        signer = kit.Signer.__new__(kit.Signer)
        signer.allow_payments = False
        signer.keys = {"shop": object()}
        signer.caps = {"offline": {"ops": {"pay"}, "roles": {"shop"},
                                   "until": time.time() + 30, "pay_limit": 1000}}
        with patch.object(kit.maroo, "pay") as pay:
            with self.assertRaises(PermissionError):
                signer.do({"cap": "offline", "op": "pay", "role": "shop", "wei": 1})
        pay.assert_not_called()


class ModelErrorTests(unittest.TestCase):
    def test_usage_threshold_prevents_next_request_and_counts_cached_tokens(self):
        model = kit.Model({'llm': {'base': 'market', 'max_total_tokens': 100}},
                          'https://test.invalid', {'tokens': {'shop': 'offline'}})
        response = {'usage': {'prompt_tokens': 90, 'completion_tokens': 20, 'total_tokens': 110,
                              'prompt_tokens_details': {'cached_tokens': 80}},
                    'choices': [{'message': {'content': 'ok'}}]}
        with patch.object(kit.urllib.request, 'urlopen', return_value=io.BytesIO(json.dumps(response).encode())), patch.object(kit, 'log'):
            self.assertEqual(model.complete([]), 'ok')
        self.assertEqual(model.observed_tokens, 110)
        with patch.object(kit.urllib.request, 'urlopen') as request:
            with self.assertRaises(kit.ModelUnavailable):
                model.complete([])
        request.assert_not_called()

    def test_failed_network_attempts_also_consume_the_call_limit(self):
        model = kit.Model({'llm': {'base': 'market', 'max_calls': 1}},
                          'https://test.invalid', {'tokens': {'shop': 'offline'}})
        with patch.object(kit.urllib.request, 'urlopen', side_effect=TimeoutError('offline timeout')):
            with self.assertRaises(TimeoutError):
                model.complete([])
        with patch.object(kit.urllib.request, 'urlopen') as request:
            with self.assertRaises(kit.ModelUnavailable):
                model.complete([])
        request.assert_not_called()

    def test_provider_finish_reason_is_available_for_diagnosis(self):
        model = kit.Model({"llm": {"base": "market"}}, "https://test.invalid",
                          {"tokens": {"shop": "offline"}})
        with patch.object(kit.urllib.request, "urlopen", return_value=io.BytesIO(
                b'{"choices":[{"finish_reason":"length","message":{"content":"partial"}}]}')):
            self.assertEqual(model.complete([]), "partial")
        self.assertEqual(model.last_response_meta, {"finish_reason": "length"})

    def test_supervised_call_limit_stops_before_another_request(self):
        model = kit.Model({"llm": {"base": "market", "max_calls": 1}},
                          "https://test.invalid", {"tokens": {"shop": "test"}})
        with patch.object(kit.urllib.request, "urlopen", return_value=io.BytesIO(
                b'{"choices":[{"message":{"content":"ok"}}]}')):
            self.assertEqual(model.complete([]), "ok")
        with patch.object(kit.urllib.request, "urlopen") as request:
            with self.assertRaises(kit.ModelUnavailable):
                model.complete([])
        request.assert_not_called()

    def test_quota_error_is_terminal_and_does_not_echo_key(self):
        cfg = {"llm": {"base": "https://api.openai.com/v1", "model": "gpt-6.2-sol"}}
        model = kit.Model(cfg)
        body = json.dumps({"error": {"code": "credit_balance_exhausted",
                                     "message": "private provider details"}}).encode()
        error = urllib.error.HTTPError(model.base, 429, "quota", {}, io.BytesIO(body))
        with patch.object(kit.urllib.request, "urlopen", side_effect=error):
            with self.assertRaises(kit.ModelUnavailable) as caught:
                model.complete([])
        self.assertIn("credit_balance_exhausted", str(caught.exception))
        self.assertNotIn("private provider details", str(caught.exception))

    def test_model_desk_uses_registration_token_without_openai_key(self):
        ctx = {"tokens": {"shop": "offline-registration-token"}}
        model = kit.Model({"llm": {"base": "market"}}, "https://test.invalid", ctx)
        def fake(req, timeout):
            self.assertEqual(req.full_url, "https://test.invalid/llm/v1/chat/completions")
            self.assertEqual(req.get_header("Authorization"), "Bearer offline-registration-token")
            self.assertNotIn("reasoning_effort", json.loads(req.data))
            return io.BytesIO(b'{"choices":[{"message":{"content":"ok"}}]}')
        with patch.object(kit.urllib.request, "urlopen", fake):
            self.assertEqual(model.complete([]), "ok")


if __name__ == "__main__":
    unittest.main(verbosity=2)

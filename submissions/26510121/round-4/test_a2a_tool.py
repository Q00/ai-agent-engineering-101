import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")
import sys
import types
import unittest
from unittest.mock import patch

from shop import a2a_tool


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def raise_for_status(self):
        pass

    def json(self):
        return self.body


class FakeClient:
    posts = []

    def __init__(self, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get(self, path):
        return FakeResponse({"observed_at": 123} if path == "/api/chain" else {"units": [], "observed_at": 456})

    def post(self, url, json=None, headers=None):
        FakeClient.posts.append((url, headers["authorization"]))
        return FakeResponse({"choices": [{"message": {"content": "{\"items\": []}"}}]})


class Kit:
    market, name, shop_url, testing = "https://market.ourolabs.ai", "가게", "https://shop.example", False

    def token(self, role):
        return "token-" + role

    def sign_jwt(self, payload, role):
        return "jwt"


class A2AToolTests(unittest.TestCase):
    def test_reads_inventory_and_chain_signs_and_passes_the_model_desk(self):
        seen = {}

        def bridge(packet, sign, complete=None):
            seen.update(packet=packet, jwt=sign({"x": 1}), model=complete("p"))
            return {"reply": "확인", "state": "completed"}
        httpx = types.ModuleType("httpx")
        httpx.Client = FakeClient
        with patch.dict(sys.modules, {"httpx": httpx}), patch("shop.negotiation_bridge.local_stock_a2a", bridge):
            out = a2a_tool.run({"text": "재고 문의"}, Kit())
        self.assertEqual(out, {"reply": "확인", "state": "completed"})
        self.assertEqual((seen["packet"]["observed_at"], seen["jwt"]), (456, "jwt"))
        self.assertEqual(seen["model"], "{\"items\": []}")
        self.assertEqual(FakeClient.posts[-1], ("https://market.ourolabs.ai/llm/v1/chat/completions", "Bearer token-shop"))

    def test_no_model_call_inside_the_forge_test(self):
        seen = {}

        def bridge(packet, sign, complete=None):
            seen["complete"] = complete
            return {"reply": "확인", "state": "completed"}
        httpx = types.ModuleType("httpx")
        httpx.Client = FakeClient
        kit = Kit()
        kit.testing = True
        with patch.dict(sys.modules, {"httpx": httpx}), patch("shop.negotiation_bridge.local_stock_a2a", bridge):
            a2a_tool.run({"text": "문의"}, kit)
        self.assertIsNone(seen["complete"])


if __name__ == "__main__":
    unittest.main()

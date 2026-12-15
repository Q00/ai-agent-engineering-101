import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")  # the live signals file must not change expected prices
"""Exercise the official A2A and mini-app routes in-process, with a fake agent."""

from hashlib import sha256
import sys
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from starlette.testclient import TestClient

from launch import ROOT, kit_path
from kit_host import CapturedProcesses
from shop.negotiation_bridge import local_stock_a2a
from shop.settlement import pending_sales, reconcile_stock_sales
from shop.store import Store

sys.path.insert(0, str(kit_path().parent))
import agent_kit
import miniapp
from market_kit import b64url, jwt_payload, jwt_sign
from maroo import Wallet


class StubMind:
    def __init__(self):
        self.app_tools = {}
        self.events = []

    def deliver(self, event):
        self.events.append(event)
        event.answer = {"reply": "확인했습니다", "data": {"fixture": True}, "state": "completed"}
        event.done.set()
        return event


def stub_toolbox():
    return SimpleNamespace(tools={}, ctx={"addresses": {"shop": "fixture"}, "tokens": {"shop": "fixture"}},
                           handler=lambda _kind: None)


class KitTests(unittest.TestCase):
    def test_isolated_runner_keeps_korean_tool_output_in_utf8(self):
        command = [sys.executable, "-I", "-c", "import sys; print(sys.flags.utf8_mode); print('\uB0A0\uC528')"]
        # ASCII source keeps the Windows command decoding independent of the output under test.
        command[-1] = command[-1].encode("ascii", "backslashreplace").decode("ascii")
        result = CapturedProcesses.run(command, capture_output=True, text=True, encoding="utf-8", check=True)
        self.assertEqual(result.stdout.splitlines(), ["1", "날씨"])

    def test_capture_guard_keeps_official_no_marker_path_available(self):
        with patch("kit_host.subprocess.run", return_value=SimpleNamespace(
            stdout=None, stderr=None, returncode=1,
        )):
            out = CapturedProcesses.run(["runner"], capture_output=True, text=True)
        self.assertEqual((out.stdout, out.stderr, out.returncode), ("", "", 1))

    def test_non_market_fixture_forge_load_and_call(self):
        scratch = ROOT / ".runtime"
        scratch.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as isolated:
            root = Path(isolated)
            (root / "logs").mkdir()
            context = {
                "market": "https://offline.invalid", "name": "fixture", "addresses": {}, "tokens": {},
                "signer": SimpleNamespace(grant=lambda *_args: None),
            }
            toolbox = agent_kit.Toolbox(root, context)
            result = toolbox.forge({
                "name": "fixture_echo", "description": "Offline forge smoke test",
                "permission": {},
                "logic": 'def run(args, kit):\n    return {"echo": args["value"]}\n',
                "test": 'def test(run, kit):\n    assert kit.testing and run({"value": 3}, kit) == {"echo": 3}\n',
            })
            self.assertEqual(result["test"], "passed", result)
            reloaded = agent_kit.Toolbox(root, context)
            answer = reloaded.call("fixture_echo", {"value": 4})
            self.assertTrue(answer["ok"], answer)
            self.assertEqual(answer["result"]["echo"], 4)

    def test_forged_fixture_calls_negotiation_helper_in_isolated_runner(self):
        scratch = ROOT / ".runtime"
        scratch.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as isolated:
            root = Path(isolated)
            (root / "logs").mkdir()
            shutil.copytree(ROOT / "shop", root / "shop", ignore=shutil.ignore_patterns("__pycache__"))
            toolbox = agent_kit.Toolbox(root, {
                "market": "https://offline.invalid", "name": "fixture", "addresses": {}, "tokens": {},
                "signer": SimpleNamespace(grant=lambda *_args: None),
            })
            result = toolbox.forge({
                "name": "fixture_negotiation", "description": "Offline local decision boundary smoke test",
                "permission": {"write": [".runtime/negotiation"]},
                "logic": (
                    "def run(args, kit):\n"
                    "    import sys\n"
                    "    from pathlib import Path\n"
                    "    sys.dont_write_bytecode = True\n"
                    "    sys.path.insert(0, str(Path.cwd()))\n"
                    "    from shop.negotiation_bridge import local_turn\n"
                    "    return local_turn(args)\n"
                ),
                "test": (
                    "def test(run, kit):\n"
                    "    import sys\n"
                    "    from pathlib import Path\n"
                    "    sys.dont_write_bytecode = True\n"
                    "    sys.path.insert(0, str(Path.cwd()))\n"
                    "    from shop.negotiation_bridge import fixture_packet\n"
                    "    packet = fixture_packet()\n"
                    "    reply = run(packet, kit)\n"
                    "    assert reply['action'] == 'ask' and reply == run(packet, kit)\n"
                ),
            })
            self.assertEqual(result["test"], "passed", result)
            self.assertTrue((root / ".runtime" / "negotiation" / "state.sqlite3").is_file())

    def test_official_card_and_send_message(self):
        mind = StubMind()
        api = agent_kit.agent_app(self.sandbox(), "testshop", mind, stub_toolbox(), ["http://testserver"])
        with TestClient(api) as client:
            card = client.get("/.well-known/agent-card.json").json()
            self.assertEqual(card["roles"], ["shop"])
            self.assertEqual(card["supportedInterfaces"][0]["protocolVersion"], "1.0")
            response = client.post("/", headers={"A2A-Version": "1.0"}, json={
                "jsonrpc": "2.0", "id": "test", "method": "SendMessage",
                "params": {"message": {"messageId": "m1", "role": "ROLE_USER",
                                       "parts": [{"text": "비빔밥 있어요?"}]}},
            })
            self.assertEqual(response.status_code, 200, response.text)
            self.assertIn("result", response.json(), response.text)
            self.assertEqual(len(mind.events), 1)
            self.assertEqual(mind.events[0].text, "비빔밥 있어요?")

    def test_household_text_only_a2a_delivers_a_verifiable_checkout_to_the_buyer(self):
        mind = StubMind()
        key = Wallet.generate()
        shop = "fixture"
        url = "https://example.invalid"
        unit = {"unit": "unit-fixture", "sku": "G3314c8d9", "name": "보라티알 아르벨라 스파게티 500g x 3개", "grade": "B",
                "list_price": 5700, "cost": 3000, "expires_at": 200_000, "cert": {"unit": "unit-fixture"}}
        toolbox = stub_toolbox()
        toolbox.handler = lambda _kind: "fixture"
        packet = {"inventory": {"round": 4, "units": [unit]},
                  "chain": {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420}, "shop": shop, "shop_url": url}
        issued = []

        def route(_tool, args):
            now = 400 if "재발급" in args["text"] or "다시 발급" in args["text"] else 125 if args["history"] else 100

            def sign(claims):
                token = jwt_sign(key, claims)
                issued.append(token)
                return token

            return {"ok": True, "result": local_stock_a2a(
                dict(packet, args=args, now=now, observed_at=now), sign,
            )}

        def send(client, text, message_id, task_id=None):
            message = {"messageId": message_id, "role": "ROLE_USER", "parts": [{"text": text}],
                       "metadata": {"from": "household-fixture"}}
            if task_id:
                message["taskId"] = task_id
            response = client.post("/", headers={"A2A-Version": "1.0"}, json={
                "jsonrpc": "2.0", "id": 1, "method": "SendMessage", "params": {"message": message},
            })
            self.assertIn("result", response.json(), response.text)
            result = response.json()["result"]
            return result.get("task", result)

        toolbox.call = route
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            store = Store(root / "fixture.sqlite3")
            store.initialize()
            api = agent_kit.agent_app(root, shop, mind, toolbox, [url])
            with patch("shop.negotiation_bridge.prepare_store", return_value=store), TestClient(api) as client:
                quote = send(client, "게시판에 올리신 아르벨라 스파게티 500g 3개 할인 상품, 지금 실제 재고와 소비기한이 어떻게 되나요? 등급과 가격도 확인 부탁드려요. 간편식 재고도 있으면 함께 알려주세요.", "enter")
                # The first answer already carries the checkout; asking again in the same task reuses it.
                for index in range(2):
                    quote = send(client, "아르벨라 스파게티 가격과 남은 소비기한 알려 주세요.", f"quote-{index}", quote["id"])
                checkout = send(client, "네, 이 가격으로 결제서 보내주세요.", "accept", quote["id"])
                same = "상품은 아르벨라 스파게티 500g x 3개, SKU G3314c8d9이고 B등급, 4,104원 조건에 동의합니다."
                reported = ("결제 시 가게 지갑 서명이 맞지 않아 결제가 거부됐어요. "
                            "같은 상품과 4,104원 조건으로 유효하게 서명된 결제서를 다시 발급해 주실 수 있나요?")
                resent = send(client, reported, "reported-signature", quote["id"])
                requested = send(client, same + " 이 조건으로 서명된 결제서를 다시 발급해 주세요.",
                                 "exact-reissue", quote["id"])
                changed = send(client, same.replace("4,104원", "3,500원") +
                               " 이 조건으로 결제서를 다시 발급해 주세요.", "changed-price", quote["id"])
                paid = send(client, "이미 송금했어요. 결제서를 재발급해 주세요.", "might-have-paid", quote["id"])
                foreign = send(client, reported, "different-task")
            self.assertEqual(mind.events, [])
            parts = [p["data"] for a in checkout.get("artifacts", []) for p in a.get("parts", []) if "data" in p]
            tokens = [part["checkout_jwt"] for part in parts if "checkout_jwt" in part]
            # The task keeps every artifact; with the checkout in the first answer they all carry the same token.
            self.assertEqual(len(set(tokens)), 1)
            token = tokens[0]
            self.assertIn({"checkout_jwt": token}, parts[:3])
            # A reported signature failure gets the same terms signed again; later requests reuse that fresh token.
            self.assertEqual(issued[0], token)
            self.assertEqual(len(issued), 2)
            token = issued[-1]
            self.assertIn("새로 서명한", resent["status"]["message"]["parts"][0]["text"])
            for retry in (resent, requested):
                pieces = [p["data"] for a in retry["artifacts"] for p in a["parts"] if "data" in p]
                self.assertTrue(pieces)
                self.assertEqual(pieces[-1], {"checkout_jwt": token})
                text = retry["status"]["message"]["parts"][0]["text"]
                self.assertIn('{"agent":"fixture"}', text)
            self.assertIn("다른 조건", changed["status"]["message"]["parts"][0]["text"])
            self.assertIn("거래 해시", paid["status"]["message"]["parts"][0]["text"])
            self.assertFalse(foreign.get("artifacts"))
            claims = jwt_payload(token, key.address)
            self.assertIsNotNone(claims)
            self.assertEqual((claims["item"], claims["unit"], claims["claim"], claims["price"]),
                             (unit["sku"], unit["unit"], "B", 4104))
            self.assertEqual(claims["cert"], unit["cert"])
            receipt = {"round": 4, "kind": "settle", "seq": 4, "ts": 450, "data": {
                "checkout_hash": b64url(sha256(token.encode()).digest()), "shop": url,
                "amount": claims["price"], "sku": unit["sku"], "unit": unit["unit"], "shop_fee": 267,
            }}
            self.assertEqual(reconcile_stock_sales(store, pending_sales(store, shop), [receipt, receipt]), 1)
            self.assertEqual(store.operation_status(claims["task"]), "settled")

    def sandbox(self):
        """A throwaway copy of app/: from kit v5.2/v5.3 the app writes logs/talk.jsonl and .kit/chat.jsonl under its
        root, and tests must not leave fixture messages in the live shop's records."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        shutil.copytree(ROOT / "app", root / "app")
        (root / "logs").mkdir()
        return root

    def test_miniapp_assets_chat_and_state(self):
        mind = StubMind()
        app = miniapp.app(self.sandbox(), mind, stub_toolbox(), agent_kit.Event, name="testshop")
        with TestClient(app) as client:
            self.assertIn('src="/miniapp.js"', client.get("/").text)
            self.assertIn('src="/shop.js"', client.get("/").text)
            for route in ("/miniapp.js", "/shop.js", "/shop.css", "/manifest.webmanifest", "/apple-touch-icon.png"):
                self.assertEqual(client.get(route).status_code, 200, route)
            self.assertEqual(client.post("/api/chat", json={"text": ""}).status_code, 400)
            response = client.post("/api/chat", json={"text": "재고 확인", "user": "운영자"})
            self.assertEqual(response.json()["reply"], "확인했습니다")
            state = client.get("/api/state").json()
            self.assertEqual(state["agent"], "testshop")
            self.assertEqual(len(state["chat"]), 2)

    def test_remote_miniapp_access_gate(self):
        app = miniapp.app(self.sandbox(), StubMind(), stub_toolbox(), agent_kit.Event, key="local-fixture")
        with TestClient(app) as client:
            self.assertEqual(client.get("/").status_code, 401)
            self.assertEqual(client.get("/api/state").status_code, 401)


if __name__ == "__main__":
    unittest.main()

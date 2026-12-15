"""Exercise the shop entry point in a fresh interpreter without joining a market."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4

import httpx


ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[2]
SHARED = REPO / "scripts/round4"
URL = "https://shop.invalid"
SELLER = "0x" + "1" * 40


def load_kit(mode):
    sys.path.insert(0, str(ROOT))
    if mode == "shared":
        # shop_agent prepends the submission copy, so PYTHONPATH alone cannot select the kit.
        sys.path.insert(0, str(SHARED))
        import agent_kit

    # Run the real __main__ bindings, stopping at argparse before wallets or servers start.
    entry = str(ROOT / "shop_agent.py")
    with patch.object(sys, "argv", [entry, "run", "--help"]), redirect_stdout(io.StringIO()):
        try:
            runpy.run_path(entry, run_name="__main__")
        except SystemExit as exc:
            if exc.code != 0:
                raise
    kit = sys.modules["agent_kit"]
    print(f"{mode} -> {Path(kit.__file__).relative_to(REPO)} ({kit.KIT_VERSION})", flush=True)
    return kit


class ShopRoutes(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = TemporaryDirectory(dir=ROOT / "test")
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        (root / "logs").mkdir()
        os.environ.update(R4_SELLER_ADDRESS=SELLER, R4_PG_DSN="unused",
                          R4_MARKET_ID="https://market.invalid", R4_CHAIN_ID=str(kit.maroo.CHAIN_ID))
        self.ctx = dict(market=os.environ["R4_MARKET_ID"], name="shop-test", tokens={"shop": "offline"},
                        addresses={"shop": SELLER}, shop_url=URL,
                        signer=SimpleNamespace(keys={"shop": SimpleNamespace(address=SELLER)}))
        agent = {"llm": {"base": "market"}, "max_steps": 2}
        toolbox = kit.Toolbox(root, self.ctx)
        model = kit.Model(agent, self.ctx["market"], self.ctx)
        self.mind = kit.Mind(root, agent, model, toolbox, self.ctx, ["shop"])
        app = kit.agent_app(root, self.ctx["name"], self.mind, toolbox, [URL])
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=URL,
                                        headers={"A2A-Version": "1.0"})
        self.addAsyncCleanup(self.client.aclose)

    def test_entrypoint_bindings(self):
        expected = SHARED if mode == "shared" else ROOT / "scripts/round4"
        for module in (kit, kit.mk, kit.maroo, kit.forge_runner):
            self.assertEqual(Path(module.__file__).resolve().parent, expected)
        self.assertEqual(kit.agent_app.__name__, "shop_app")
        self.assertEqual(kit.Signer.__name__, "ShopSigner")
        self.assertIs(kit.Mind, sys.modules["model_limits"].ShopMind)
        self.assertIs(kit.Model, sys.modules["model_limits"].ShopModel)
        self.assertIs(kit.mk.open_tunnel, sys.modules["quick_tunnel"].open_tunnel)

    async def test_agent_and_acp_cards(self):
        with patch("talk_prices.card_stock", return_value="test inventory"):
            card = (await self.client.get("/.well-known/agent-card.json")).raise_for_status().json()
        self.assertEqual(card["wallets"], {"shop": SELLER})
        self.assertEqual(card["supportedInterfaces"][0]["url"], URL + "/")
        print("dynamic inventory on card:", card["description"] == "test inventory", flush=True)
        acp = (await self.client.get("/.well-known/acp.json")).raise_for_status().json()
        self.assertEqual(acp["endpoint"], URL + "/acp")
        self.assertEqual(acp["authentication"]["protocol"], "r4-acp/1")
        self.ctx["tokens"].clear()
        self.assertEqual((await self.client.get("/.well-known/acp.json")).status_code, 503)

    async def send(self, part, **fields):
        message = dict(messageId=uuid4().hex, role="ROLE_USER", parts=[part], **fields)
        response = await self.client.post("/", json={
            "jsonrpc": "2.0", "id": 1, "method": "SendMessage", "params": {"message": message}})
        body = response.raise_for_status().json()
        self.assertEqual(body["id"], 1)
        return body

    async def test_price_and_followup(self):
        unit = dict(sku="LAMP", name="램프", grade="A", available=True, ask=1234)
        snapshot = (True, datetime.now(timezone.utc), {"unit": unit})
        with patch("talk_prices.inquiry_snapshot", return_value=snapshot):
            first = await self.send({"text": "가격표 알려 주세요"})
            task = first["result"]["task"]
            text = task["status"]["message"]["parts"][0]["text"]
            self.assertIn("LAMP", text)
            self.assertIn("1,234", text)

            # Answer the kit event through its own Mind loop with a deterministic model.
            prompts = []
            def complete(messages):
                if prompts:
                    return json.dumps({"action": "sleep"})
                prompts.append(messages[1]["content"])
                return json.dumps({"action": "reply", "args": {
                    "to": next(iter(self.mind.pending)), "text": "확인했습니다.",
                    "data": {"checkout_jwt": "fixture"}}})

            deliver = self.mind.deliver
            def respond(event):
                deliver(event)
                self.mind.run_once(self.mind.fresh())
                return event

            with patch.object(self.mind.model, "complete", complete), patch.object(self.mind, "deliver", respond):
                followup = await self.send({"text": "램프 얼마예요?"}, taskId=task["id"])
        reply = followup["result"]["task"]
        self.assertEqual(reply["id"], task["id"])
        self.assertEqual(reply["contextId"], task["contextId"])
        self.assertIn("가격표 알려 주세요", prompts[0])
        self.assertIn("램프 얼마예요?", prompts[0])
        print("fresh price context:", '"shop_reference_prices":' in prompts[0], flush=True)
        self.assertEqual(reply["status"]["message"]["parts"][0]["text"], "확인했습니다.")
        self.assertNotIn("artifacts", reply)

    async def test_unsigned_checkout_rejected(self):
        response = await self.send({"data": {"protocol": "r4-checkout/1"}})
        self.assertEqual(response["error"]["code"], -32001)


if __name__ == "__main__":
    mode = sys.argv.pop(1)
    with patch.dict(os.environ, {}, clear=True):
        kit = load_kit(mode)
        unittest.main(verbosity=2)

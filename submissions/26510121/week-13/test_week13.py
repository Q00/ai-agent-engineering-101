import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import httpx

from protocol import digest
from run_trade import PRICE, ROOT, SELLER, SKU, create_app
from verify import replay


class MiniAppTradeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "trade.jsonl"
        self.mandate = json.loads((ROOT / "mandate.json").read_text(encoding="utf-8"))

    async def start(self):
        app = create_app(self.path, self.mandate)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://miniapp")
        self.addAsyncCleanup(self.client.aclose)
        self.assertEqual((await self.client.get("/")).status_code, 200)
        offer = await self.chat(f"quote {SKU} 6000")
        self.assertTrue(offer["ok"])
        self.offer_id = offer["offer"]["offer_id"]

    async def chat(self, message, user="buyer-demo"):
        response = await self.client.post("/api/chat", json={"text": message, "user": user})
        response.raise_for_status()
        return response.json()

    async def accept(self):
        return await self.chat(f"accept {self.offer_id}")

    async def refund(self):
        return await self.chat(f"refund {self.offer_id}")

    async def test_auto_route_and_refund_preserve_journal_prefix(self):
        await self.start()
        self.assertFalse((await self.chat(f"accept {self.offer_id}", "another-demo"))["ok"])
        self.assertEqual(self.path.read_bytes(), b"")
        self.assertEqual((await self.accept())["state"], "settled")
        settled = self.path.read_bytes()
        self.assertEqual((await self.refund())["state"], "refunded")
        full = self.path.read_bytes()
        self.assertTrue(full.startswith(settled))
        self.assertFalse((await self.refund())["ok"])
        self.assertFalse((await self.accept())["ok"])
        self.assertEqual(self.path.read_bytes(), full)
        with self.assertRaises(FileExistsError):
            create_app(self.path, self.mandate)
        self.assertEqual(self.path.read_bytes(), full)
        result = replay(self.path)
        self.assertEqual(result["rows"], 8)
        self.assertEqual(result["settled"], {"user": -5700, "seller": 5529, "platform": 171})
        self.assertEqual(result["refunded"], {"user": 0, "seller": 0, "platform": 0})

    async def test_confirmation_y_is_required_before_settlement(self):
        self.mandate["auto_limit"] = PRICE - 1
        await self.start()
        self.assertEqual((await self.accept())["state"], "awaiting_confirmation")
        self.assertFalse((await self.refund())["ok"])
        self.assertFalse((await self.chat("y", "another-demo"))["ok"])
        self.assertEqual((await self.chat("y"))["state"], "settled")
        self.assertEqual((await self.refund())["state"], "refunded")
        result = replay(self.path)
        self.assertEqual((result["route"], result["rows"]), ("confirm", 9))

    async def test_confirmation_n_and_blocked_seller_never_settle(self):
        self.mandate["auto_limit"] = PRICE - 1
        await self.start()
        self.assertEqual((await self.accept())["route"], "confirm")
        self.assertEqual((await self.chat("n"))["state"], "rejected")
        self.assertFalse((await self.refund())["ok"])
        self.assertNotIn("settlement_ledger", self.path.read_text(encoding="utf-8"))
        self.path = self.path.with_name("blocked.jsonl")
        self.mandate["blocked"].append(SELLER)
        await self.start()
        result = await self.accept()
        self.assertEqual((result["route"], result["state"]), ("reject", "rejected"))
        self.assertFalse((await self.chat("y"))["ok"])
        self.assertEqual(len(self.path.read_text(encoding="utf-8").splitlines()), 3)

    async def test_rehashed_tampering_still_fails_independent_replay(self):
        await self.start()
        await self.accept()
        await self.refund()
        source = self.path.read_text(encoding="utf-8")

        def write_tampered(name, row_index, mutate):
            rows = [json.loads(line) for line in source.splitlines()]
            mutate(rows[row_index]["data"])
            prior = None
            for row in rows:
                row.pop("sha256")
                row["previous"] = prior
                prior = row["sha256"] = digest(row)
            path = self.path.with_name(name)
            path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
            return path

        cases = (
            ("contract.jsonl", 1, lambda d: d["body"]["offer"].update(total=5500), "contract body hash"),
            ("receipt.jsonl", 4, lambda d: d.update(platform_auth_tag="0" * 64), "event HMAC"),
            ("refund.jsonl", 5, lambda d: d["appended"][0].update(delta=5699), "refund entries"),
        )
        for filename, row_index, mutate, message in cases:
            with self.subTest(filename=filename):
                with self.assertRaisesRegex(ValueError, message):
                    replay(write_tampered(filename, row_index, mutate))

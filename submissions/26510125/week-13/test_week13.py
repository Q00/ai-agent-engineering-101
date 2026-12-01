"""python -m unittest -v test_week13   (standard library only)"""
import json, os, tempfile, unittest
from pathlib import Path
import contract as ct, mock_payment as mp, trade, verify


class Negotiation(unittest.TestCase):
    def test_agrees_within_budget_and_floor(self):
        t = ct.negotiate("G0011e806", 2, 22000)
        a = t["agreement"]; self.assertIsNotNone(a)
        self.assertGreaterEqual(a["unit_price"], ct.seller_floor(ct.STOCK["G0011e806"][2]))
        self.assertLessEqual(a["unit_price"], 22000); self.assertEqual(a["total"], a["unit_price"] * 2)

    def test_no_deal_below_floor(self):
        t = ct.negotiate("G0011e806", 1, 10000)
        self.assertIsNone(t["agreement"]); self.assertTrue(t["messages"][-1].get("walk"))

    def test_seal_and_tags(self):
        t = ct.negotiate("G006cebbb", 1, 30000); w = ct.seal(t["agreement"], "n" * 64)
        self.assertTrue(ct.tags_ok(w)); self.assertEqual(w["body"]["schema"], ct.SCHEMA)
        w["body"]["offer"]["total"] -= 1; self.assertFalse(ct.tags_ok(w))          # any edit breaks the hash


class Pipeline(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.rec = os.path.join(self.d, "r.jsonl")
        self.mandate = os.path.join(self.d, "m.json")
        Path(self.mandate).write_text(json.dumps({"auto_limit": 50000, "trusted": ["yeonsong2"], "blocked": ["박리다매"]}))
        self.argv = ["--record", self.rec, "--mandate", self.mandate]

    def run_(self, *args):
        return trade.main(self.argv + list(args))

    def cid(self):
        return [l["data"]["body"]["contract_id"] for l in trade.Record(self.rec).lines if l["kind"] == "contract"][-1]

    def test_trade_settles_sum_zero_and_verifies(self):
        self.assertEqual(self.run_("trade"), 0)
        rec = trade.Record(self.rec); kinds = [l["kind"] for l in rec.lines]
        self.assertEqual(kinds[:4], ["negotiation", "contract", "state", "routing"])
        self.assertIn("ledger", kinds); self.assertIn("event", kinds); self.assertEqual(rec.state(self.cid()), "settled")
        led = rec.ledger(); self.assertEqual(sum(e["delta"] for e in led.entries), 0)
        self.assertEqual(verify.main(["--record", self.rec, "--mandate", self.mandate, "--head", rec.lines[-1]["hash"]]), 0)

    def test_refund_reverses_and_balances_return(self):
        self.run_("trade"); cid = self.cid(); led0 = trade.Record(self.rec).ledger()
        self.assertEqual(self.run_("refund", "--contract", cid), 0)
        rec = trade.Record(self.rec); led = rec.ledger()
        self.assertEqual(rec.state(cid), "refunded")
        self.assertEqual({k: led.balance(k) for k in ("user", "seller", "platform")}, {"user": 0, "seller": 0, "platform": 0})
        self.assertEqual(len(led.entries), 2 * len(led0.entries))                         # nothing removed: entries doubled
        self.assertEqual(self.run_("refund", "--contract", cid), 1)                       # a second refund is refused
        self.assertEqual(verify.main(["--record", self.rec, "--mandate", self.mandate]), 0)

    def test_over_limit_asks_a_person(self):
        self.assertEqual(self.run_("trade", "--sku", "G58b20aad", "--budget", "290000", "--no"), 1)
        rec = trade.Record(self.rec); self.assertEqual(rec.state(self.cid()), "canceled")
        self.assertEqual([l["data"]["decision"] for l in rec.lines if l["kind"] == "human"], ["no"])
        self.assertEqual(self.run_("trade", "--sku", "G58b20aad", "--budget", "290000", "--yes"), 0)
        self.assertEqual(trade.Record(self.rec).state(self.cid()), "settled")

    def test_blocked_seller_is_rejected(self):
        Path(self.mandate).write_text(json.dumps({"auto_limit": 50000, "trusted": [], "blocked": ["yeonsong2"]}))
        self.assertEqual(self.run_("trade"), 1); self.assertEqual(trade.Record(self.rec).state(self.cid()), "rejected")

    def test_tampered_record_fails_verify(self):
        self.run_("trade")
        lines = Path(self.rec).read_text().splitlines()
        i = next(i for i, l in enumerate(lines) if json.loads(l)["kind"] == "ledger")
        bad = json.loads(lines[i]); bad["data"]["moves"]["seller"] += 1; lines[i] = json.dumps(bad, ensure_ascii=False)
        Path(self.rec).write_text("\n".join(lines) + "\n")
        self.assertEqual(verify.main(["--record", self.rec, "--mandate", self.mandate]), 1)
        self.assertEqual(verify.main(["--record", self.rec, "--mandate", self.mandate, "--head", "0" * 64]), 1)


if __name__ == "__main__":
    unittest.main()

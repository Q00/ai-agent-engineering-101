"""Self-contained replay of the economic and evidence rules, using synthetic data only."""
import base64
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from demand_patch import risk_adjust
import onj_kpi as kpi
import onj_turn as turn


class Operations(unittest.TestCase):
    def test_conservative_auto_queue(self):
        self.assertIsNone(risk_adjust("goods",100000,50000,999,4,0,2,0,30000))
        self.assertIsNone(risk_adjust("goods",30000,650,999,4,0,2,0,None))
        self.assertEqual(risk_adjust("goods",30000,1200,999,4,0,2,0,None),300)
        self.assertIsNone(risk_adjust("food",2000,800,24,1,0,0,0,None))
        self.assertIsNone(risk_adjust("food",2000,800,48,3,0,1,0,-5))
        self.assertEqual(risk_adjust("food",2000,800,48,3,0,1,0,650),550)
        self.assertEqual(risk_adjust("food",2000,800,48,1,0,1,1,None),800)

    def test_carry_and_expiring_trial(self):
        current = {"exclude_skus":["G00000000"],"qty_override":{"G5c96ee78":2}}
        limited = turn.supply_limits(current,1797181199)
        self.assertEqual(limited["exclude_skus"],["G00000000","G831b99a0","Gee8c9d75"])
        self.assertEqual(limited["qty_override"],{"G5c96ee78":1,"G5e1cf31d":1})
        self.assertEqual(turn.supply_limits(current,1797181200)["qty_override"]["G5c96ee78"],2)

    def test_attached_not_inferred(self):
        self.assertIsNone(kpi.checkout({"reply":"결제서를 발급했습니다."}))
        self.assertIsNone(kpi.checkout({"checkout":{"jwt_sha256":"x"*64}}))
        raw = hashlib.sha256(b"example").digest()
        self.assertEqual(kpi.checkout({"checkout":{"jwt_sha256":raw.hex()}}),
                         base64.urlsafe_b64encode(raw).decode().rstrip("="))

    def test_economic_result(self):
        events = [dict(kind="settle",unit="A",amount=3000,shop_fee=240),
                  dict(kind="expire",cost=1000),
                  dict(kind="supply",ts=9000,qty=2,total=4000,storage=120,fees=40,network_wei=205254*10**12)]
        result = kpi.summarize(events,{"A":{"cost":2000}})
        self.assertEqual(result["net"],-605)
        self.assertEqual(result["network_confirmed"],1)
        self.assertEqual(result["network_next"],206)
        self.assertEqual(result["stock_in"],2)
        self.assertIsNone(kpi.summarize(events,{})["net"])
        self.assertIsNone(kpi.summarize(events+[dict(kind="settle",sealed=True)],{"A":{"cost":2000}})["net"])

    def test_incremental_ledger_rejects_gaps(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)/"project"
            (root/"app/customer-flow").mkdir(parents=True)
            (root.parent/"client-app/onj-release-1213").mkdir(parents=True)
            kpi.write(root/"app/customer-flow/ledger_settle_cache.json",
                      {"url_to_name":{"shop/":kpi.SHOP},"last_seq":3,"settles":[{"ts":20001,"seq":2}]})
            first = [{"seq":1,"ts":19000,"kind":"demo"},
                     {"seq":2,"ts":20001,"kind":"settle","data":{"shop":"shop","buyer":"private","amount":5}},
                     {"seq":3,"ts":20002,"kind":"settle","data":{"shop":"unrelated"}}]
            data=kpi.ledger(root,106400,lambda u:first)
            self.assertEqual([x["seq"] for x in data],[2])
            self.assertNotIn("private",json.dumps(data))
            self.assertEqual(kpi.ledger(root,106400,lambda u:[]),data)
            with self.assertRaisesRegex(ValueError,"sequence gap"):
                kpi.ledger(root,106400,lambda u:[dict(seq=5,ts=20010,kind="settle")])

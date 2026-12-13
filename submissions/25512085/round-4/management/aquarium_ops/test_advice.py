import json
import tempfile
import time
import unittest
from pathlib import Path
import onj_advice as advisor
import onj_service as service


def make_fixture(root, catalog):
    def put(name, data):
        path=root/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(data),encoding="utf8")
    now=int(time.time())
    pins=[dict(sku="G11111111",qty=2,source="owner",pinned=True),dict(sku="G22222222",qty=3,source="owner",pinned=True)]
    policy=dict(allow_restock=True,goods_clearance_prices={"G44444444":12000})
    owner=dict(orders=pins)
    put("policy.json",policy)
    put("restock_owner_orders.json",owner)
    put("app/market-control/shop_catalog.json",catalog)
    put("restock_order_queue.json",dict(orders=[dict(sku="G33333333",qty=1)]))
    plan=dict(version=2,active=True,generated_at=now,owner=advisor.fingerprint(owner),
              policy=advisor.fingerprint(policy),targets=[
                  dict(sku=pins[0]["sku"],base=2,cap=0,source="owner",profit=-50),
                  dict(sku=pins[1]["sku"],base=3,cap=2,source="owner",profit=100)])
    put("app/store-presence/owner-summary.json",dict(stock_current=True,pending=0,plan=plan))
    return now


class Advice(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.now=make_fixture(self.root,dict(generated_at=int(time.time()),source="authenticated_inventory",rows=[]))

    def test_caps_cannot_increase_or_reintroduce_unreviewed_queue(self):
        limits=advisor.cap_args(self.root,{"max_items":1,"exclude_skus":["G55555555"]},self.now)
        self.assertEqual(limits["max_items"],1)
        self.assertEqual(limits["qty_override"],{"G22222222":2})
        self.assertEqual(limits["exclude_skus"],["G11111111","G33333333","G44444444","G55555555"])
        reduced=advisor.cap_args(self.root,{"qty_override":{"G22222222":1}},self.now)
        self.assertEqual(reduced["qty_override"],{"G22222222":1})

    def test_stale_and_policy_changes(self):
        with self.assertRaises(ValueError):
            advisor.cap_args(self.root,{},self.now+241)
        (self.root/"policy.json").write_text('{"allow_restock":false}')
        with self.assertRaises(ValueError):
            advisor.cap_args(self.root,{},self.now)

    def test_reject_stock_change(self):
        self.assertEqual(service.price_sheet(self.root,None,{("G11111111","A"):1}),"")

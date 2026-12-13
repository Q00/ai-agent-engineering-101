import unittest
import json
import tempfile
from pathlib import Path
import onj_economy as econ


class Economics(unittest.TestCase):
    def test_no_double_carry(self):
        self.assertEqual(econ.estimate("goods",10000,2000,0,6,0,0,1400),1400)
        self.assertEqual(econ.estimate("goods",10000,2000,0,6,0,0,None),1505)
        self.assertLess(econ.estimate("goods",10000,1000,0,0,0,0,None),0)
        self.assertLess(econ.estimate("food",2400,600,36,2,2,5000,None),0)
        self.assertLess(econ.estimate("food",2400,160,36,2,0,0,None),0)
        self.assertEqual(econ.estimate("food",2400,197,72,3,0,0,None,network=206),-9)

    def test_new_target_is_within_owner_ceiling(self):
        for base in (1,2,3):
            for sold in range(8):
                h=dict(sold=sold,expired=0,missing=0,views=0,wins=0)
                target,_=econ.decide(base,"food",0,300,h,3)
                self.assertTrue(1<=target<=base)
                self.assertEqual(econ.decide(base,"food",0,-2,h,3)[0],0)
                self.assertEqual(econ.decide(base,"food",0,500,dict(h,views=4),2)[0],1)

    def test_reserved_clearance_is_excluded(self):
        row=dict(sku="G12345678",name="sample",grade="C",kind="goods",available_quantity=1,
                 quantity=1,sell_price=150000)
        catalog=dict(rows=[row],goods_carry=[dict(sku=row["sku"],hourly=1000)])
        owner=dict(goods_clearance_prices={row["sku"]:150000})
        evidence=econ.history([],{},[],None,10)
        offer=econ.clearance(catalog,evidence,[],owner,10)[0]
        self.assertEqual(offer["break_even_h"],6)
        self.assertEqual(offer["price"],150000)
        self.assertLess(offer["review_price"],offer["price"])
        row["available_quantity"]=0
        self.assertEqual(econ.clearance(catalog,evidence,[],owner,10),[])

    def test_loss_limits_new_lines_without_overwriting_owner_orders(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        now=300000
        def write(name,payload):
            f=root/name
            f.parent.mkdir(parents=True,exist_ok=True)
            f.write_text(json.dumps(payload),encoding="utf8")
            return f
        skus=["G%08d"%n for n in range(5)]
        owner={"orders":[dict(sku=skus[0],qty=3,source="owner",pinned=True)]}
        orders=write("restock_owner_orders.json",owner)
        write("policy.json",dict(allow_restock=True))
        write("app/market-control/shop_catalog.json",dict(rows=[]))
        write("app/market-control/moving_avg_costs.json",dict(costs={},updated_at=now))
        write("app/market-control/predicted_demand.json",dict(updated_at=now))
        write("app/customer-flow/ledger_settle_cache.json",dict(settles=[]))
        write("market_input/telemetry_unit_costs.json",{})
        write("data/catalog-map/catalog_map.json",[
            dict(sku=s,kind="food",shelf_hours=100,list_price=20000,
                 latest_observed_supply_unit_credits=5000) for s in skus])
        write("market_input/restock_demand_review.json",dict(updated_at=now,recommendations=[
            dict(sku=s,qty=2,inquiry_buyers=4,est_net_margin=m,risk_adjusted_margin=m)
            for s,m in zip(skus[1:],(600,800,100,700))]))
        info=dict(stock_current=True,period_net=-1,ledger_at=now,pending=0)
        plan=econ.make_plan(root,[],now,info,[],None)
        self.assertTrue(plan["active"] and plan["limited"])
        self.assertEqual([r["cap"] for r in plan["targets"]],[1,0,1,0,1])
        self.assertEqual(json.loads(orders.read_bytes()),owner)
        for update in (dict(stock_current=False),dict(ledger_at=now-601),dict(pending=None),dict(pending=1)):
            self.assertFalse(econ.make_plan(root,[],now,dict(info,**update),[],None)["active"])
        recovered=econ.make_plan(root,[],now,dict(info,period_net=1),[],None)
        self.assertEqual([r["cap"] for r in recovered["targets"]],[1,2,2,0,2])
        stale=econ.make_plan(root,[],now+301,info,[],None)
        self.assertEqual([r["sku"] for r in stale["targets"]],skus[:1])

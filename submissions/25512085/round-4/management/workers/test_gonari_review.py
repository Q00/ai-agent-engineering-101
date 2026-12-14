"""Exercise the real advisory and receipt handlers against disposable files only."""
import json
import unittest
from unittest.mock import patch

import test_gonari_handoff as base
from test_gonari_handoff import NOW, idle, audit, relay
import gonari_review as g
import gonari_policy as policy


class Review(unittest.TestCase):
    setUp = base.Delivery.setUp
    publish = base.Delivery.publish

    def write(self, name, obj):
        f = self.root / name
        f.parent.mkdir(exist_ok=True,parents=True)
        f.write_text(json.dumps(obj))

    def stock(self, age=0, qty=1, sell=9000):
        sku = 'Gabc123ef'
        plan = dict(generated_at=NOW, active=True, clearance=[dict(sku=sku, hourly=400, price=9000,
            wait_h=6, sold=0, quotes=2, market_sales=4, review_price=8000)])
        self.write("app/store-presence/owner-summary.json",dict(generated_at=NOW, stock_current=True,
                                                               plan=plan, carry=2500))
        self.write("app/market-control/shop_catalog.json",dict(source="authenticated_inventory",
            generated_at=NOW-age, rows=[dict(sku=sku, grade="C", kind="goods",
            name="PRIVATE", available_quantity=qty, sell_price=sell)]))

    def test_stock_evidence_and_no_stale_approval(self):
        for args in [dict(age=91),dict(qty=0),dict(sell=8999)]:
            self.stock(**args)
            self.assertEqual(self.publish()["stock"],[])
        self.stock()
        stock, = self.publish()["stock"]
        note, rows = relay.offer(None,idle(),"demo")
        for field in ("2400cr", "9000cr", "gonari_decisions", "price_review", stock["id"]):
            self.assertIn(field,note)
        for field in ("PRIVATE","8000"):
            self.assertNotIn(field, note)
            self.assertNotIn(field, self.feed.read_text())
        with patch.object(relay.time,"time",return_value=NOW+91):
            self.assertNotIn(stock["id"],relay.offer(None,idle(),"demo")[0])
        answer = dict(id=stock["id"],choice="price_review",reason="holding_cost",raw="PRIVATE")
        relay.record(rows,json.dumps(dict(action="sleep",gonari_decisions=[answer])))
        state = self.publish()
        self.assertEqual(state["stock"][0]["decision"]["choice"],"price_review")
        self.assertFalse(state["results"])
        self.assertNotIn("PRIVATE", self.receipts.read_text())
        self.assertNotIn("decision",state["items"][0])
        relay.RUNS.clear()
        relay.SEEN.clear()
        self.assertFalse(relay.offer(None,idle(),"demo")[1])

    def test_only_explicit_scoped_decisions(self):
        row = self.rows[0]
        good = dict(id=self.id,choice="improve",reason="repeated")
        protected = dict(row,review=True)
        self.assertIsNone(policy.decision(protected,good))
        self.assertIsNone(policy.decision(dict(protected,kind="carrying"),good))
        for picks in ([good,good],[dict(good,reason="PRIVATE")],[dict(good,id="unknown")],
                      [dict(good,choice="hold")],[None],{"free":"text"}):
            relay.SEEN.clear()
            relay.record([row],json.dumps(dict(action="sleep",gonari_decisions=picks)))
            self.assertNotIn("decision",self.publish()["items"][0])
        for v in policy.OPTIONS["tool"]:
            relay.record([row],json.dumps(dict(action="sleep",gonari_decisions=[dict(good,choice=v)])))
            state = self.publish()
            self.assertEqual(state["items"][0]["decision"]["choice"],v)
            self.assertFalse(state["results"])
        self.assertNotIn("PRIVATE",self.receipts.read_text())

    def test_quiet_then_recur_reopens(self):
        self.finding["last_at"] = NOW-2000
        log = self.root/"logs/react.jsonl"
        with log.open("w") as f:
            for i in range(5):
                print(json.dumps(dict(action=self.name,ts=NOW-10+i,transport_ok=True)),file=f)
        with patch.object(relay.time,"time",return_value=NOW+2):
            self.assertTrue(self.publish()["items"][0]["quiet"])
            relay.record(self.rows,json.dumps(dict(action="sleep",gonari_decisions=[
                dict(id=self.id,choice="observe",reason="recovered")])))
            row = self.publish()["items"][0]
            self.assertEqual(row["next_at"],NOW+2+21600)
            self.assertEqual(row["clean"],5)
        with patch.object(relay.time,"time",return_value=NOW+9):
            self.finding["last_at"] = NOW+8
            row = self.publish()["items"][0]
            self.assertFalse(row["quiet"])
            self.assertEqual(row["epoch"],NOW+8)
            self.assertIsNone(row["delivered"])
            self.assertNotIn("decision",row)
            self.assertIn("오류 재발",relay.offer(None,idle(),"demo")[0])
        self.assertFalse(g.condition(dict(last_error=NOW-2000),{},[],NOW)["quiet"])

    def test_policy_denials_and_insufficient_sample(self):
        samples = [dict(action=self.name,ts=NOW+i,transport_ok=True,
                   observation={"result":v}) for i,v in enumerate([{"blocked":"policy"},{"error":"429"},
                                                                  {"error":"fail"},{}])]
        pts = g.samples(samples,[self.name])[self.name]
        self.assertEqual(pts,[(NOW+2,False),(NOW+3,True)])
        self.assertIsNone(g.measurements(pts,NOW+3,NOW+5,0)["delta"])
        pts = [(NOW-i,True) for i in range(80,0,-1)] + [(NOW+i,i>=6) for i in range(40)]
        m = g.measurements(pts,NOW,NOW+50,0)
        self.assertEqual((m["before"]["n"],m["after"]["n"],m["delta"]),(30,30,-20))

    def test_correlated_permission_errors_and_recurrence(self):
        log = self.root / "logs/sales_inventory_snapshot.log"
        log.write_text(f"{NOW-9} PermissionError: blocked\n")
        (self.root/"logs/checkout_audit.jsonl").write_text("".join(
            json.dumps(dict(ts=NOW+t))+"\n" for t in [-9.25,-8.5,3.5]))
        self.write("app/market-control/sales_inventory_snapshot.json",dict(observed_at=NOW+3))
        active = dict(sales_handler=dict(version=91,bundle_sha=g.SALES_PATCH,activated_at=NOW))
        def check():
            _, effects = g.compare(self.root, active, {}, [], {}, {"sales_handler":[]},audit.records,NOW+12)
            return effects[0]["snapshot"]
        e = check()
        self.assertEqual((e["before"]["failed"],e["after"]["failed"],e["saved"]),(1,0,NOW+3))
        self.assertFalse(e["recurred"])
        with log.open("a") as f:
            f.write(f"{NOW+4} PermissionError: blocked\n")
        self.assertTrue(check()["recurred"])

    def test_unqueued_test_feedback_does_not_claim_a_publication(self):
        result = dict(test="failed",tool=self.name,error="PermissionError: this agent runs without its shop entity PRIVATE")
        event = dict(ts=NOW,action="forge_tool",observation=json.dumps(result))
        log = self.root/"logs/react.jsonl"
        log.write_text(json.dumps(event)+"\n")
        report = self.publish()
        self.assertFalse(report["results"])
        self.assertEqual(report["items"][0]["precheck"]["kind"],"mock_inventory")
        note, _ = relay.offer(None,idle(),"demo")
        self.assertIn("모의 재고",note)
        self.assertNotIn("PRIVATE",note)
        self.assertNotIn("PRIVATE",self.feed.read_text())
        self.assertFalse(g.latest_checks([event],{self.name:{"activated_at":NOW+1}},NOW+1))
        with log.open("a") as f:
            print(json.dumps(dict(event,observation=json.dumps(dict(result,test="passed")))),file=f)
        self.assertNotIn("precheck",self.publish()["items"][0])

    def test_changed_revision_retains_diagnosis(self):
        old = {"tracked":{self.name:dict(version=1,hash="a",at=NOW-100)}}
        history = {self.id:dict(tool=self.name,version=1,first=NOW-80,last=NOW-10)}
        active = {self.name:dict(version=2,bundle_sha="b",activated_at=NOW)}
        _, effects = g.compare(self.root,active,history,[],old,{self.name:[]},audit.records,NOW+2)
        self.assertEqual(effects[0]["ids"],[self.id])
        self.assertIsNone(effects[0]["delta"])

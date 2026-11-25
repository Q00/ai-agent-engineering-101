import hashlib
import json
from pathlib import Path
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import adviser
import evidence_worker as worker
import log_evidence as logs
from manager_policy import CHECKS, atomic, ticket


NOW = 1795582000
SENSITIVE = "fixture-must-never-be-published"


def event(action, obs, args=None, ts=NOW):
    return json.dumps({"ts":ts,"action":action,"observation":obs if isinstance(obs,str) else json.dumps(obs),
                       "thought":SENSITIVE,"args":args or {}})


class ManagerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.log = self.root/"react.jsonl"
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)

    def test_costs_from_exact_nested_fields_only_and_conflict_sticks(self):
        item={"unit":"demo-unit","cost":70,"name":SENSITIVE,"cert":{"unit":"wrong","cost":3}}
        d=hashlib.sha256(b"demo-unit").hexdigest()
        supply=event("supply_stock",{"ok":True,"result":{"confirm":{"units":[item]}}})
        row=event("shop_inventory",{"ok":True,"result":{"units":[item]}})
        noisy=event("sales_handler",{"ok":True,"result":{"reply":json.dumps(item)}})
        self.log.write_text("\n".join([supply,row,noisy])+"\n",encoding="utf-8")
        self.assertTrue(logs.scan(self.db,self.log,now=NOW)["complete"])
        self.assertEqual(logs.costs(self.db),{d:70})
        with self.log.open("a",encoding="utf8") as f:
            f.write(event("shop_inventory",{"ok":True,"result":{"units":[{**item,"cost":71}]}})+"\n")
        logs.scan(self.db,self.log,now=NOW)
        self.assertEqual(logs.costs(self.db),{d:None})
        self.assertNotIn(SENSITIVE,"\n".join(self.db.iterdump()))
        self.assertNotIn("demo-unit","\n".join(self.db.iterdump()))

    def test_complete_elements_only_in_a_kit_clipped_observation(self):
        payload=json.dumps({"ok":True,"result":{"units":[{"unit":"first","cost":21},{"unit":"later","cost":51,"pad":"x"*3000}]}})
        c,_,partial=logs.extract(event("shop_inventory",payload[:2000]))
        self.assertTrue(partial)
        self.assertEqual(c,[(hashlib.sha256(b"first").hexdigest(),21)])
        forged=json.dumps({"ok":True,"result":{"message":'[{"unit":"fake","cost":123}]'+"q"*3000}})[:2000]
        self.assertEqual(logs.extract(event("shop_inventory",forged))[0],[])
        with self.assertRaises(ValueError):
            logs.extract(event("shop_inventory",'{"ok":true,"result":{"units":[{"unit":"a","cost":1,"cost":2}]}}'))

    def test_request_is_not_a_checkout_or_a_sale(self):
        args={"data":{"unit":"u-one","price":15,"checkout_jwt":SENSITIVE}}
        self.assertEqual(logs.extract(event("sales_handler",{"ok":True,"result":{"defer":True}},args))[1],[])
        self.assertEqual(logs.extract(event("sales_handler",{"ok":False,"result":{"data":args["data"]}},args))[1],[])
        _,issued,_=logs.extract(event("sales_handler",{"ok":True,"result":{"data":{"checkouts":[args["data"]]}}}))
        self.assertEqual(issued[0][1],"issued")
        self.log.write_text(event("reply","sent",args)+"\n"+event("reply","error: closed",args)+"\n"+event("reply","sent",{"data":{"checkout_jwt":SENSITIVE}})+"\n",encoding="utf8")
        for _ in range(2):
            logs.scan(self.db,self.log,now=NOW)
        rows=logs.delivery(self.db,NOW)
        self.assertEqual([e[1] for e in rows],["sent","transport_error","sent"])
        self.assertIsNone(rows[-1][2]);self.assertNotIn(SENSITIVE,"\n".join(self.db.iterdump()))

    def test_null_token_is_not_a_reply_and_unverified_error_not_a_repeat_proposal(self):
        for v in (None,False,"",[]):
            self.assertFalse(logs.extract(event("reply","sent",{"data":{"checkout_jwt":v}}))[1])
        st=[(NOW,"transport_error","a",12),(NOW,"transport_error","b",12)]
        b={"count_settled":0,"count_costed":0,"count_margined":0,"known_margin_sum":None,"latest":[]}
        with patch.object(worker.ledger,"reconcile",return_value=b),patch.object(logs,"costs",return_value={}), \
             patch.object(logs,"delivery",side_effect=lambda *_:list(st)),patch.object(worker.ledger,"settled_units",return_value=set()):
            cfg={"complete":True,"clipped":0}
            self.assertNotIn("delivery_repeats",worker.section(self.db,cfg,NOW)[2])
            st[:0]=[(NOW-2,"issued","a",12),(NOW-1,"issued","b",12)]
            self.assertIn("delivery_repeats",worker.section(self.db,cfg,NOW)[2])
            _,ev,_=worker.section(self.db,{**cfg,"caught_up":False},NOW)
            self.assertIsNone(ev["sent"])

    def test_rotation_and_same_inode_rewrite_never_reuse_old_costs_or_events(self):
        def write(n,amt):
            self.log.write_text(event("shop_inventory",{"ok":True,"result":{"units":[{"unit":n,"cost":amt}]}})+"\n"+
                                event("reply","sent",{"data":{"unit":n,"checkout_jwt":"fixture"}})+"\n",encoding="utf8")
        def observe(n):
            self.assertTrue(logs.scan(self.db,self.log,now=NOW)["caught_up"])
            d=hashlib.sha256(n.encode()).hexdigest()
            self.assertEqual(list(logs.costs(self.db)),[d])
            self.assertEqual([x[2] for x in logs.delivery(self.db,NOW)],[d])
        write("aaa",10);observe("aaa")
        self.log.rename(self.root/"old.jsonl");write("bbb",11);observe("bbb")
        old=self.log.stat();write("ccc",22)
        os.utime(self.log,ns=(old.st_atime_ns,old.st_mtime_ns+1_000_000_000))
        self.assertEqual(self.log.stat().st_ino,old.st_ino)
        observe("ccc")

    def test_incomplete_last_record_blocks_advice_even_when_file_unchanged(self):
        a=event("shop_inventory",{"ok":True,"result":{"units":[{"unit":"one","cost":12}]}})
        b=event("reply","sent",{"data":{"checkout_jwt":"fixture"}})
        self.log.write_bytes((a+"\n"+b[:-1]).encode("utf8"))
        for _ in range(2):
            m=logs.scan(self.db,self.log,now=NOW)
            self.assertFalse(m["complete"])
            self.assertFalse(m["caught_up"])
            self.assertEqual(logs.delivery(self.db,NOW),[])
        with self.log.open("ab") as f:f.write((b[-1]+"\n").encode("utf8"))
        self.assertTrue(logs.scan(self.db,self.log,now=NOW)["caught_up"])
        self.assertEqual(len(logs.delivery(self.db,NOW)),1)

    def test_private_ids_filtered_and_pending_does_not_mean_defect(self):
        book={"count_settled":1,"count_costed":1,"count_margined":1,"known_margin_sum":7,"latest":[{
              "settle_seq":12,"settled_at":NOW,"order_seq":10,"supply_seq":4,"unit_hash":SENSITIVE,"order_hash":SENSITIVE,
              "price":20,"fee":2,"net":18,"cost":11,"margin":7}]}
        with patch.object(worker.ledger,"reconcile",return_value=book), patch.object(logs,"costs",return_value={}), \
             patch.object(logs,"delivery",return_value=[(NOW,"sent",SENSITIVE,50)]), patch.object(worker.ledger,"settled_units",return_value=set()):
            out,counts,options=worker.section(self.db,{"complete":True,"clipped":0},NOW)
        self.assertNotIn(SENSITIVE,json.dumps([out,counts,options]))
        self.assertIn("follow_receipt",options); self.assertNotIn("delivery_repeats",options)
        self.assertEqual(counts["unmatched_units"],1)

    def test_adviser_only_eligible_enum_and_no_paid_work_when_busy_or_stale(self):
        db=adviser.workdb(self.root/"calls.sqlite3");self.addCleanup(db.close)
        options=["verify_profitable","wait_for_evidence"]; key=ticket(options)
        job={"schema":1,"observed":NOW,"ready":True,"options":options,"ticket":key}
        self.assertEqual(adviser.decide(db,{**job,"observed":NOW-301},NOW,self.fail,self.fail)["state"],"await_evidence")
        self.assertEqual(adviser.decide(db,job,NOW,lambda:False,self.fail)["state"],"response_priority")
        def select(vals):
            self.assertEqual(vals,options)
            return "verify_profitable","fee_once"
        a=adviser.decide(db,job,NOW,lambda:True,select)
        self.assertEqual(a["state"],"model_confirmed")
        self.assertEqual(adviser.decide(db,job,NOW+1,self.fail,self.fail)["state"],"model_confirmed")
        self.assertEqual(db.execute("SELECT count(*) FROM calls").fetchone()[0],1)
        r=worker.advice(options,a,NOW+2)
        self.assertTrue(r["items"][0]["selected"])
        self.assertEqual(r["items"][0]["test"],CHECKS["verify_profitable"]["fee_once"])
        newer=["follow_receipt","wait_for_evidence"]
        self.assertEqual(worker.advice(newer,a,NOW+2)["state"],"await_evidence")
        changed={**job,"options":newer,"ticket":ticket(newer)}
        self.assertEqual(adviser.decide(db,changed,NOW+2,self.fail,self.fail)["state"],"budget_wait")
        when=NOW+4000
        denied=adviser.decide(db,{**changed,"observed":when},when,lambda:True,lambda v:("forge_tool",SENSITIVE))
        self.assertEqual(denied["state"],"model_unconfirmed")
        self.assertNotIn(SENSITIVE,"\n".join(db.iterdump()))
        self.assertNotIn(SENSITIVE,json.dumps(worker.advice(options,{**a,"test":SENSITIVE},NOW+1)))

    def test_atomic_snapshot_and_daily_cap(self):
        db=adviser.workdb(self.root/"calls.sqlite3");self.addCleanup(db.close)
        options=["wait_for_evidence"]
        for i in range(5):
            now=NOW+i*4000
            j={"schema":1,"observed":now,"ready":True,"options":options,"ticket":ticket(options)}
            r=adviser.decide(db,j,now,lambda:True,lambda v:("run_command","x"))
            self.assertEqual(r["state"],"budget_wait" if i==4 else "model_unconfirmed")
        p=self.root/"report.json";atomic(p,{"x":1},0o600,40)
        with self.assertRaises(ValueError):atomic(p,{"x":"a"*90},0o600,40)
        self.assertEqual(json.loads(p.read_text()),{"x":1})


if __name__=="__main__":
    unittest.main()

import hashlib
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import onj_accounts as a
import onj_kpi as k
import onj_network as network


class Accounts(unittest.TestCase):
    def test_profit_windows_inclusion_sign_and_fees(self):
        def sale(ts,margin):
            return dict(ts=ts,kind="settle",unit="a",amount=margin+110,shop_fee=10)
        def charge(ts):
            return dict(ts=ts,kind="supply",qty=1,storage=300,fees=3,network_wei=205254*10**12)
        start=100000
        now=start+86400
        history=[sale(start-3600,800),charge(start-3601),dict(ts=start-21600,kind="expire",cost=700)]
        events=[sale(start,55),charge(now-7200),sale(now-3600,285)]
        rows=k.profit_windows(events,history,start,start-21600,{"a":{"cost":100}})
        self.assertEqual([r["hours"] for r in rows],[1,3,6])
        self.assertEqual([r["recent"]["net"] for r in rows],[285,-223,-223])
        self.assertEqual([r["excluded"]["net"] for r in rows],[800,292,-408])
        self.assertEqual([r["impact"] for r in rows],[-800,-292,408])
        self.assertEqual([r["change"] for r in rows],[-515,-515,185])
        self.assertNotIn("unit",json.dumps(rows))

    def test_previous_day_migration_and_rotation(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            (root/"app/customer-flow").mkdir(parents=True)
            book=root/"ledger.json"
            start=100000
            k.write(root/"app/customer-flow/ledger_settle_cache.json",
                    dict(url_to_name={"shop":k.SHOP},last_seq=4,settles=[dict(ts=start-50,seq=2)]))
            e=dict(kind="expire",cost=70,ts=start,seq=3)
            k.write(book,dict(version=3,seq=4,first=start-30000,through=start+80000,prior_charge=0,ours=[e]))
            page=[dict(seq=1,ts=start-22000,kind="other"),
                  dict(seq=2,ts=start-50,kind="expire",data=dict(shop="shop",cost=90)),
                  dict(seq=3,ts=start,kind="expire",data=dict(shop="shop",cost=70))]
            def get(path):
                return page if path.endswith("after=0") else []
            self.assertEqual(k.ledger(root,start+86400,get,book),[e])
            self.assertEqual([v["seq"] for v in k.read(book)["exited"]],[2])
            for dt in [10,10,21600,21601]:
                self.assertEqual(k.ledger(root,start+86400+dt,lambda path:[],book),[])
                self.assertEqual([v["seq"] for v in k.read(book)["exited"]],
                                 [2,3] if dt==10 else [3] if dt==21600 else [])

    def test_incomplete_history_and_uncertain_costs(self):
        with self.assertRaises(ValueError):
            k.backfill_exits(dict(settles=[dict(seq=3,ts=99999)]),set(),100000,
                             lambda path:[dict(seq=3,ts=99999,kind="x")])
        missing=dict(ts=99999,kind="settle",sealed="unknown")
        unpriced=dict(ts=99999,kind="supply",qty=1)
        for history in ([missing],[unpriced]):
            rows=k.profit_windows([],history,100000,96000,{})
            self.assertIsNone(rows[0]["impact"])
            self.assertIsNone(rows[0]["change"])
            self.assertIsNone(rows[1]["excluded"])
            self.assertEqual(rows[2]["recent"]["net"],0)
        rows=k.profit_windows([dict(missing,ts=186399)],[],100000,78000,{})
        self.assertIsNone(rows[0]["recent"]["net"])
        self.assertIsNone(rows[0]["change"])
        self.assertEqual(rows[0]["impact"],0)

    def test_receipts_are_matched_once_and_rounded_after_summing(self):
        rows=[dict(kind="supply",tx_hash="0x"+digit*64) for digit in ("1","2","3")]
        def response(i,source):
            return dict(id=i,result=dict(status="0x1",transactionHash=rows[source]["tx_hash"],
                        gasUsed=hex(22806),effectiveGasPrice=hex(9000000000000)))
        network.reconcile(rows,lambda keys:[response(1,1),response(2,0),response(0,0)])
        self.assertNotIn("network_wei",rows[2])
        report=network.charges(rows)
        self.assertEqual((report["network_waiting"],report["network_actual"],report["network_total"]),(1,411,617))
        def later(keys):
            self.assertEqual(keys,[rows[2]["tx_hash"]])
            return [response(0,2)]
        network.reconcile(rows,later)
        network.reconcile(rows,lambda _:self.fail("rechecked a known receipt"))
        self.assertEqual(network.charges(rows)["network_total"],616)
        with self.assertRaises(ValueError):
            network.reconcile(rows+rows)

    def test_missing_and_failed_receipts_remain_estimates(self):
        row=dict(kind="supply",tx_hash="0x"+"f"*64)
        def unavailable(keys):
            raise TimeoutError()
        network.reconcile([row],unavailable)
        network.reconcile([row],lambda keys:[dict(id=0,result=dict(status="0x0",transactionHash=keys[0],
                                                              gasUsed="0x22",effectiveGasPrice="0x123"))])
        self.assertEqual(network.charges([row])["network_waiting"],1)
        self.assertEqual(network.charges([row])["network_total"],195)

    def test_sealed_matches_once_and_rejects_ambiguity(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            f=root/"data/sealed-cache/12.json"
            f.parent.mkdir(parents=True)
            digest=hashlib.sha256(b"sealed").hexdigest()
            entry=dict(seq=12,kind="settle",ts=1000,sealed=digest)
            receipt=dict(seq=12,sealed=digest,unit="unit",sku="sku",schema=1,price=5000,shop_fee=260)
            issued=dict(unit="unit",sku="sku",ts=980,data_matches=True,has_cert=True,price=5000,
                        jwt_sha256=hashlib.sha256(b"checkout").hexdigest())
            f.write_text(json.dumps(receipt))
            good=a.resolve(root,[entry],[issued])[0]
            self.assertEqual(good["amount"],5000)
            self.assertEqual(k.summarize([good],{"unit":{"cost":4100}})["net"],640)
            for audit in [[],[issued,issued],[dict(issued,price=1000)],[dict(issued,ts=500)],
                          [dict(issued,unit="other")],[dict(issued,has_cert=False)]]:
                self.assertNotIn("amount",a.resolve(root,[entry],audit)[0])
            f.write_text(json.dumps(dict(receipt,sealed="0"*64)))
            self.assertNotIn("amount",a.resolve(root,[entry],[issued])[0])
            self.assertNotIn("amount",entry)

    def test_no_double_charge(self):
        events=[dict(kind="supply",ts=7200,storage=2000),dict(kind="supply",ts=18000,storage=0),
                dict(kind="supply",ts=21600,storage=4000)]
        # Half of the first 2000, the next 4000, then 19.5 unbilled hours.
        self.assertEqual(a.accrued(events,3600,91800,100),(1000+4000+1950,1950))
        self.assertEqual(a.accrued(events,0,91800,100),(None,None))
        self.assertEqual(a.accrued([],3600,91800,100),(2400,2400))

    def test_conversion_waits_and_deduplicates(self):
        turn=dict(ts=100,elapsed_ms=6000,checkout=dict(jwt_sha256="0"*64))
        other=dict(turn,ts=900,checkout=dict(jwt_sha256="f"*64))
        report=a.performance([turn,turn,other],[dict(kind="settle",checkout_hash=k.checkout(turn))],1000,k.checkout)[0]
        self.assertEqual([report[x] for x in ("attached","waiting","eligible","converted","conversion_pct")],
                         [2,1,1,1,100.0])

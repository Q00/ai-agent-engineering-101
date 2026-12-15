import asyncio
import base64
import hashlib
import json
import os
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier, Event
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.parse import urlparse
from uuid import uuid4

import httpx
import psycopg
from psycopg.rows import dict_row

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src" / "negotiation"))
from checkout_service import CheckoutService, market
from acp_shop import GrantCheckedAcpShop, request_proof
from market_offer import quote_response
from forum_purchase import forum_purchase
from checkout_maintenance import deliver_next, expire_reservations, reconcile_page, recover_confirmed_sessions

PUBLIC = "https://shop.invalid"
DSN = os.environ.get("R4_PG_DSN")
NEST = os.environ.get("R4_NEST_SETTLEMENT_URL", "")


def signature(key, body):
    return base64.b64encode(key.sign(market.canon(body))).decode()

class Settlement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if (os.getenv("R4_DISPOSABLE_TEST") != "1" or os.getenv("PGHOST") != "127.0.0.1"
            or DSN != "dbname=round4" or urlparse(NEST).hostname != "127.0.0.1"
        ):
            raise RuntimeError("use npm run test:settlement")
        cls.shop = market.maroo.Wallet.generate()
        cls.buyer = market.maroo.Wallet.generate()
        os.environ["R4_SELLER_ADDRESS"] = cls.shop.address
        cls.ctx = {"addresses": {"shop": cls.shop.address}}
        cls.scope = ("test-market", 450815, cls.shop.address)
        cls.kit = SimpleNamespace(name="shop", shop_url=PUBLIC, address=lambda _: cls.shop.address,
                                  sign_jwt=lambda payload, _: market.jwt_sign(cls.shop, payload))
        cls.db = psycopg.connect(DSN, autocommit=True)
        cls.addClassCleanup(cls.db.close)
        if cls.db.execute("SELECT count(*) FROM negotiation_grant").fetchone()[0]:
            raise RuntimeError("expected an empty disposable database")

    def grant(self, name, sku=None, *, reserved=False, expired=False, buyer=None):
        sku = sku or name
        expiry = int(time.time()) + (-10 if expired else 300)
        self.db.execute("INSERT INTO inventory(sku,unit_cost,stock,ask_unit_price) VALUES (%s,1000,%s,5000) ON CONFLICT DO NOTHING",
            (sku, 0 if reserved else 1)
        )
        self.db.execute("""INSERT INTO negotiation_grant
            (trade_id,buyer,context_id,task_id,sku,quantity,unit_price,expires_at,inventory_unit,offer_version,fingerprint)
            VALUES (%s,%s,'ctx',%s,%s,1,5000,%s,%s,%s,%s)""",
            (name, buyer or self.buyer.address.lower(), name, sku, expiry, sku, name, "held" if reserved else None)
        )

        return dict(taskId=name, item=sku, unit=sku, version=name, price=5000, expiresAt=expiry*1000)

    def checkout(self, name, acp=False):
        offer = self.grant(name)
        unit = dict(unit=name, sku=name, cost=1000, grade="A", expires_at=None, supplied_at=1, cert={})
        stock = httpx.Response(200, request=httpx.Request("GET", PUBLIC), json={
            "round": 4, "wallet": self.shop.address, "units": [unit],
        })
        kit = SimpleNamespace(**vars(self.kit), market=PUBLIC, token=lambda _: "fixture",
                              sign=lambda body, _: signature(self.shop, body))
        # Only the external inventory and market are simulated. Issue through the seller.
        with psycopg.connect(DSN, autocommit=True, row_factory=dict_row) as db:
            service = CheckoutService(db, "ctx", kit)
            with patch("checkout_service.httpx.get", return_value=stock):
                artifact = service.issue(offer, self.buyer.address.lower(), "msg", "receipt" if acp else "jwt")
        self.assertIsNotNone(artifact)
        if acp:
            remote = Mock()
            remote.call.return_value = stock
            shop = GrantCheckedAcpShop(self.shop, remote)
            created = self.signed_post(shop, "acp/checkout_sessions", {
                **artifact, "line_items": [{"id": name, "quantity": 1}], "acceptable": [name],
            })
            self.assertEqual(created.status_code, 201)
            token = json.loads(created.body)["checkout_jwt"]
        else:
            token = artifact["checkout_jwt"]
        self.assertEqual(self.db.execute("SELECT stock FROM inventory WHERE sku=%s", (name,)).fetchone()[0], 0)
        return token, dict(order="order-" + name, item=name, unit=name, shop=PUBLIC, amount=5000,
                           shop_fee=260, buyer_fee=260, checkout_hash=market.b64url(hashlib.sha256(token.encode()).digest()))

    def signed_post(self, acp, path, data):
        buyer = self.buyer.address.lower()
        body = market.canon(data)
        expires = int(time.time()) + 60
        proof = request_proof("POST", path, body, self.shop.address, buyer, expires)
        req = SimpleNamespace(method="POST", headers={"x-r4-buyer": buyer, "x-r4-expires": str(expires),
                                                     "x-r4-signature": signature(self.buyer, proof)})
        return asyncio.run(acp.handle(req, path, body, PUBLIC))

    def acp_request(self, acp, token, name, action):
        session = market.jwt_payload(token, self.shop.address)["id"]
        path = f"acp/checkout_sessions/{session}/{action}"
        if action == "cancel":
            return self.signed_post(acp, path, {})
        order = "order-" + name
        digest = market.b64url(hashlib.sha256(token.encode()).digest())
        def signed(**terms):
            mandate = dict(order=order, checkout_hash=digest, **terms)
            return {"mandate": mandate, "sig": signature(self.buyer, mandate)}
        return self.signed_post(acp, path, {"payment_data": dict(order=order,
            checkout_mandate=signed(vct="mandate.checkout.1", checkout_jwt=token),
            payment_mandate=signed(vct="mandate.payment.1", amount=5000, payee=PUBLIC, currency="credits"))})

    def test_reconcile_and_replay(self):
        remote = Mock()
        remote.call.side_effect = httpx.ReadTimeout("lost market response")
        acp = GrantCheckedAcpShop(self.shop, remote)
        token, data = self.checkout("acp", True)
        def complete():
            return self.acp_request(acp, token, "acp", "complete")
        self.assertEqual(complete().status_code, 503)
        self.assertEqual(self.acp_request(acp, token, "acp", "cancel").status_code, 409)
        self.assertEqual(complete().status_code, 409)
        _, direct = self.checkout("direct")
        _, conflict = self.checkout("conflict")
        _, duplicate = self.checkout("duplicate")
        page = [dict(data, order="mismatched"), dict(data, checkout_hash="bad"), data, dict(duplicate, order=data["order"]), direct, conflict]
        rows = [dict(seq=i, kind="settle", data=row) for i, row in enumerate(page, 1)]
        def ledger(url, params, timeout):
            return httpx.Response(200, request=httpx.Request("GET", url), json=rows[params["after"]:])
        with patch("checkout_maintenance.httpx.get", side_effect=ledger):
            self.assertEqual(reconcile_page(self.db, PUBLIC, self.scope), len(rows))
            self.assertEqual(reconcile_page(self.db, PUBLIC, self.scope), 0)
        self.assertEqual(self.db.execute("SELECT ledger_seq,reason FROM settlement_conflicts ORDER BY ledger_seq").fetchall(),
                         [(1, "session_order_mismatch"), (4, "duplicate_market_order")])
        self.assertEqual(self.db.execute("SELECT direct_settled_seq FROM negotiation_checkout WHERE trade_id='duplicate'").fetchone(), (None,))
        acp = GrantCheckedAcpShop(self.shop, remote)
        recovered = complete()
        self.assertEqual(recovered.status_code, 202)
        result = json.loads(recovered.body)
        self.assertEqual(result["status"], "settled_receipt_pending")
        self.assertNotIn("checkout_jwt", result)
        self.assertNotIn("mandate_receipt", result["order"])
        self.db.execute("""UPDATE negotiation_checkout SET acp_session=(acp_session-'order'-'ledger_seq') || '{"status":"settling"}'::jsonb WHERE trade_id='acp'""")
        self.assertEqual(recover_confirmed_sessions(self.db, self.scope), 1)
        self.assertEqual(recover_confirmed_sessions(self.db, self.scope), 0)
        self.assertEqual(complete().status_code, 202)
        remote.call.assert_called_once()
        post = httpx.post
        def due(order):
            self.db.execute("UPDATE confirmed_market_settlements SET next_attempt_at=now()-interval '1 minute' WHERE order_id=%s", (order,))
        with patch("checkout_maintenance.httpx.post", side_effect=httpx.ConnectError("Nest Offline")):
            with self.assertRaises(httpx.ConnectError):
                deliver_next(self.ctx)
        due(data["order"])
        def lose_ack(*args, **kwargs):
            self.assertEqual(post(*args, **kwargs).status_code, 200)
            raise httpx.ReadTimeout("lost Nest ACK after commit")
        with patch("checkout_maintenance.httpx.post", side_effect=lose_ack):
            with self.assertRaises(httpx.ReadTimeout):
                deliver_next(self.ctx)
        self.assertEqual(self.db.execute("SELECT count(*) FROM confirmed_market_settlements WHERE delivered_at IS NOT NULL").fetchone()[0], 0)
        due(data["order"])
        self.assertTrue(deliver_next(self.ctx))
        due(conflict["order"])
        def mismatch(url, json, timeout):
            return post(url, json=dict(json, amount=json["amount"]+1), timeout=timeout)
        with patch("checkout_maintenance.httpx.post", side_effect=mismatch):
            self.assertTrue(deliver_next(self.ctx))

        self.assertTrue(deliver_next(self.ctx))
        self.assertFalse(deliver_next(self.ctx))
        due(conflict["order"])
        self.assertFalse(deliver_next(self.ctx), "409 must remain isolated after the retry deadline")
        states = self.db.execute("""SELECT trade_id,attempts,delivered_at IS NOT NULL,delivery_conflict
            FROM confirmed_market_settlements ORDER BY trade_id""").fetchall()
        self.assertEqual(states, [("acp", 3, True, None), ("conflict", 1, False, "nest_409"), ("direct", 1, True, None)])

    def test_two_buyers_one_unit(self):
        buyers = {"race-"+i:market.maroo.Wallet.generate().address.lower() for i in ("a", "b")}
        offers = [self.grant(name, "last", buyer=buyer) for name, buyer in buyers.items()]
        barrier = Barrier(2)
        def issue(offer):
            with psycopg.connect(DSN, autocommit=True, row_factory=dict_row) as db:
                service = CheckoutService(db, "ctx", self.kit)
                unit = dict(unit="last", sku="last", cost=1000, grade="A", expires_at=None)
                with patch.object(service, "check_market_unit", return_value=(unit, None)):
                    barrier.wait(5)
                    return service.issue(offer, buyers[offer["taskId"]], "msg", "jwt")
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(bool(x) for x in pool.map(issue, offers)), 1)
        self.assertEqual(self.db.execute("SELECT stock FROM inventory WHERE sku='last'").fetchone()[0], 0)
        self.db.execute("UPDATE negotiation_grant SET expires_at=1 WHERE sku='last'")
        expire_reservations(self.db)
        self.assertEqual(self.db.execute("SELECT stock FROM inventory WHERE sku='last'").fetchone()[0], 0)

    def test_signed_bid_rotates_version(self):
        buyer = self.buyer.address.lower()
        old = self.grant("bid")
        self.db.execute("UPDATE inventory SET unit_cost=90000,ask_unit_price=108000 WHERE sku='bid'")
        self.db.execute("UPDATE negotiation_grant SET unit_price=108000,offer_unit_cost=90000 WHERE trade_id='bid'")
        old["price"] = 108000
        self.db.execute("INSERT INTO market_inventory_units(unit,sku,name,grade,cost,expires_at,ask,category) VALUES ('bid','bid','test','A',90000,NULL,108000,NULL)")
        action = dict(protocol="r4-offer/1", intent="bid", item="bid", buyer=buyer, seller=self.shop.address.lower(),
                      chain=450815, market="test-market", contextId="ctx", taskId="bid", messageId="signed",
                      amount=105840, version=old["version"], proofExpiresAt=int(time.time()*1000)+60000)
        rpc = {"params": {"message": {k: action[k] for k in ("contextId","taskId","messageId")}}}
        cmd = {"action": action, "signature": signature(self.buyer, action)}
        ctx = dict(self.ctx, market=PUBLIC, shop_url=PUBLIC)
        with patch("market_offer.sync_inventory"):
            tampered = dict(cmd, action=dict(action, amount=105841))
            self.assertEqual(quote_response(rpc, tampered, ctx)["error"]["code"], -32001)
            response = quote_response(rpc, cmd, ctx)
            offer = response["result"]["task"]["artifacts"][0]["parts"][0]["data"]["offer"]
            self.assertEqual(offer["price"], 105840)
            replay = quote_response(rpc, cmd, ctx)
            self.assertEqual(replay, response)
        self.assertNotEqual(offer["version"], old["version"])
        with psycopg.connect(DSN, autocommit=True, row_factory=dict_row) as db:
            service = CheckoutService(db, "ctx", self.kit)
            self.assertIsNone(service.issue(old, buyer, "msg", "jwt"))
            unit = dict(unit="bid", sku="bid", cost=90000, grade="A", expires_at=None)
            with patch.object(service, "check_market_unit", return_value=(unit, None)):
                artifact = service.issue(offer, buyer, "msg", "jwt")
            self.assertEqual(market.jwt_payload(artifact["checkout_jwt"], self.shop.address)["price"], 105840)

    def test_private_counters_and_duplicate(self):
        task = "talk-" + uuid4().hex
        self.grant(task, buyer="talk:test")
        self.db.execute("UPDATE inventory SET unit_cost=90000,ask_unit_price=108000 WHERE sku=%s", (task,))
        self.db.execute("""UPDATE negotiation_grant SET context_id='talk:A',unit_price=108000,offer_unit_cost=90000
                         WHERE trade_id=%s""", (task,))
        self.db.execute("INSERT INTO market_inventory_units(unit,sku,name,grade,cost,expires_at,ask,category) VALUES (%s,%s,'test','A',90000,NULL,108000,NULL)", (task, task))
        def bid(mid, amount):
            msg = dict(taskId=task, messageId=mid, metadata={"from":"test"}, parts=[{"text":f"흥정 {amount}"}])
            return forum_purchase(msg, self.ctx, None, None)
        with ThreadPoolExecutor(2) as pool:
            replies = list(pool.map(lambda _: bid("one", 102000), range(2)))
        self.assertEqual(*replies)
        self.assertNotEqual(bid("one", 103000), replies[0])
        def terms():
            return self.db.execute("SELECT counter_count,unit_price,price_agreed FROM negotiation_grant WHERE trade_id=%s",
                                   (task,)).fetchone()
        self.assertEqual(terms(), (1,105000,False))
        bid("two", 102000)
        self.assertEqual(terms(), (2,103500,False))
        bid("low", 101847)
        self.assertEqual(terms(), (2,103500,False))
        bid("three", 101848)
        self.assertEqual(terms(), (2,101848,True))
        self.assertEqual(bid("one", 102000), replies[0])
        with psycopg.connect(DSN, autocommit=True, row_factory=dict_row) as db:
            row = db.execute("SELECT * FROM negotiation_grant WHERE trade_id=%s", (task,)).fetchone()
            offer = dict(taskId=task, item=task, unit=task, version=row["offer_version"], price=row["unit_price"],
                         expiresAt=row["expires_at"]*1000)
            kit = SimpleNamespace(**vars(self.kit), market=PUBLIC, token=lambda _: "fixture",
                                  sign=lambda body, _: signature(self.shop, body))
            unit = dict(unit=task, sku=task, cost=90000, grade="A", expires_at=None)
            stock = httpx.Response(200,request=httpx.Request("GET",PUBLIC),json={"units":[unit]})
            service = CheckoutService(db, "talk:A", kit)
            with patch("checkout_service.httpx.get", return_value=stock):
                self.assertIsNone(service.issue(offer, "talk:test", "confirm", "receipt", required_grade="A"))
                approved = service.customer_receipt(offer, "talk:test", "confirm", "A", service.receipt_binding(row))
                self.assertEqual(approved["receipt"]["price"], 101848)
                self.assertEqual(service.issue(offer, "talk:test", "confirm", "receipt", required_grade="A"), approved)
            session = db.execute("SELECT acp_session FROM negotiation_checkout WHERE trade_id=%s", (task,)).fetchone()
            self.assertEqual(session["acp_session"]["totals"][0]["amount"], 101848)

    def test_expiry_during_issue_and_cancel(self):
        offer = self.grant("slow-issue")
        buyer = self.buyer.address.lower()
        in_inventory, finish = Event(), Event()

        def inventory(*_):
            in_inventory.set()
            self.assertTrue(finish.wait(5))
            return dict(unit="slow-issue", sku="slow-issue", cost=1000, grade="A", expires_at=None), None

        def issue():
            with psycopg.connect(DSN, autocommit=True, row_factory=dict_row) as db:
                service = CheckoutService(db, "ctx", self.kit)
                with patch.object(service, "check_market_unit", side_effect=inventory):
                    return service.issue(offer, buyer, "m", "jwt")

        def cancel():
            with psycopg.connect(DSN, autocommit=True, row_factory=dict_row) as db:
                return CheckoutService(db, "ctx", self.kit).revoke("slow-issue", buyer, "slow-issue")

        with ThreadPoolExecutor(2) as pool:
            issued = pool.submit(issue)
            self.assertTrue(in_inventory.wait(5))
            canceled = pool.submit(cancel)
            clock = SimpleNamespace(time=lambda: offer["expiresAt"] // 1000)
            with patch("checkout_service.time", clock):
                finish.set()
                self.assertIsNone(issued.result(timeout=5))
            self.assertTrue(canceled.result(timeout=5))
        self.assertEqual(self.db.execute("SELECT stock FROM inventory WHERE sku='slow-issue'").fetchone()[0], 1)
        self.assertIsNone(self.db.execute("SELECT * FROM negotiation_checkout WHERE trade_id='slow-issue'").fetchone())

    def test_cancel_races_expiry(self):
        self.grant("expire", reserved=True, expired=True)
        barrier = Barrier(2)
        def release(cancel):
            with psycopg.connect(DSN, autocommit=True, row_factory=dict_row if cancel else None) as db:
                barrier.wait(5)
                if cancel:
                    return CheckoutService(db, "ctx", self.kit).revoke("expire", self.buyer.address.lower(), "expire")
                return expire_reservations(db)
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(release, [True, False]))
        self.assertEqual(self.db.execute("SELECT stock FROM inventory WHERE sku='expire'").fetchone()[0], 1)

    def test_cancel_races_completion(self):
        token, _ = self.checkout("parallel", True)
        remote = Mock()
        remote.call.side_effect = httpx.ReadTimeout("no response")
        acp = GrantCheckedAcpShop(self.shop, remote)
        barrier = Barrier(2)
        def run(action):
            barrier.wait(5)
            return self.acp_request(acp, token, "parallel", action).status_code
        with ThreadPoolExecutor(2) as pool:
            codes = list(pool.map(run, ["cancel", "complete"]))
        self.assertIn(codes, ([200, 409], [409, 503]))
        self.assertEqual(remote.call.call_count, int(codes[1] == 503))


if __name__ == "__main__":
    unittest.main()

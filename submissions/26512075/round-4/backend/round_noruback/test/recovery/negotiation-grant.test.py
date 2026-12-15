from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import asyncio
import base64
import hashlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import io
import os
import runpy
from pathlib import Path
import subprocess
import sys
import time
import unittest
from uuid import uuid4
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import httpx
import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src" / "negotiation"))
from checkout_service import CheckoutService, Kit, market, shop_jwt_payload
from checkout_maintenance import maintenance_pass, expire_reservations, deliver_next
from shop_agent import PROTOCOL, ROOT, ShopSigner, shop_app
from acp_shop import BASE, GrantCheckedAcpShop, request_proof
from agent_kit import Signer
from negotiation import Negotiator, canonical
from storage import PostgresStore
sys.path.insert(0, str(ROOT / "scripts"))
import buyer_checkout


class NegotiationGrantTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.units = {}
        cls.ledger = []

        class Inventory(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path.startswith("/api/ledger?after="):
                    after = int(self.path.split("=")[1])
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(json.dumps([r for r in cls.ledger if r["seq"] > after][:500]).encode())
                    return
                if self.path != "/api/inventory" or self.headers.get("Authorization") != "Bearer test-shop-token":
                    self.send_error(403)
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"round": 4, "wallet": cls.wallet.address, "units": list(cls.units.values())}).encode())

            def log_message(self, *args):
                pass

        api = ThreadingHTTPServer(("127.0.0.1", 0), Inventory)
        Thread(target=api.serve_forever, daemon=True).start()
        cls.addClassCleanup(api.server_close)
        cls.addClassCleanup(api.shutdown)
        cls.market_url = f"http://127.0.0.1:{api.server_port}"
        # Lifespan tests must never deliver their fixtures to the running shop's Nest.
        delivery_env = patch.dict(os.environ, R4_NEST_SETTLEMENT_URL=cls.market_url + "/test-delivery")
        delivery_env.start()
        cls.addClassCleanup(delivery_env.stop)
        cls.wallet = market.maroo.Wallet.generate()
        os.environ["R4_SELLER_ADDRESS"] = cls.wallet.address
        cls.signer = Signer({"shop": cls.wallet}, None)
        cls.addClassCleanup(cls.signer.http.server_close)
        cls.addClassCleanup(cls.signer.http.shutdown)

    def setUp(self):
        self.units.clear()
        self.key = uuid4().hex
        self.buyer_key = market.maroo.Wallet.generate()
        self.buyer = self.buyer_key.address.lower()
        self.expiry = int(time.time()) + 120
        self.offer = dict(taskId=self.key, item=self.key, unit=self.key, price=5000, version=self.key, expiresAt=self.expiry*1000)
        self.units[self.key] = dict(unit=self.key, sku=self.key, cost=1000, grade="A", expires_at=None, cert={}, supplied_at=1)
        self.kit_args = dict(market=self.market_url, tokens={"shop":"test-shop-token"}, name="test-shop", shop_url="http://test-shop.invalid", addresses={"shop": self.wallet.address},
                             signer=self.signer.url, cap=self.signer.grant("checkout", {"wallet": ["sign", "sign_jwt"],
                                                                                      "identity": ["shop"]}, 120))
        self.addCleanup(self.signer.revoke, self.kit_args["cap"])
        self.db = psycopg.connect(os.environ["R4_PG_DSN"], autocommit=True, row_factory=dict_row)
        self.addCleanup(self.db.close)
        self.db.execute("INSERT INTO inventory VALUES (%s, 1000, 1, 5000)", (self.key,))
        self.db.execute("""INSERT INTO negotiation_grant
            (trade_id,buyer,context_id,task_id,sku,quantity,unit_price,expires_at,inventory_unit)
            VALUES (%s,%s,%s,%s,%s,1,5000,%s,%s)""",
            (self.key, self.buyer, self.key, self.key, self.key, self.expiry, self.key))

    @contextmanager
    def service(self, context=None):
        with psycopg.connect(os.environ["R4_PG_DSN"], autocommit=True, row_factory=dict_row) as db:
            yield CheckoutService(db, context or self.key, Kit(self.kit_args, {}, False))

    def stock(self):
        return self.db.execute("SELECT stock FROM inventory WHERE sku=%s", (self.key,)).fetchone()["stock"]

    def test_duplicate_confirmations_and_revoke(self):
        def confirm(_):
            with self.service() as service:
                return service.issue(self.offer, self.buyer, "message", "jwt")
        with ThreadPoolExecutor(max_workers=10) as threads:
            replies = list(threads.map(confirm, range(20)))
        self.assertIn("checkout_jwt", replies[0])
        self.assertEqual(replies, [replies[0]] * 20)
        self.assertEqual(self.stock(), 0)
        with self.service() as service, self.service("other-context") as other:
            self.assertTrue(service.verify(replies[0], self.offer, self.buyer))
            self.assertFalse(other.verify(replies[0], self.offer, self.buyer))
            self.assertFalse(service.verify({"checkout_jwt": "invalid"}, self.offer, self.buyer))
            self.assertIsNone(service.issue(self.offer, self.buyer, "message", "receipt"))
            other.revoke(self.key, self.buyer, self.offer["version"])
            self.assertTrue(service.verify(replies[0], self.offer, self.buyer))
            service.revoke(self.key, self.buyer, self.offer["version"])
            self.assertFalse(service.verify(replies[0], self.offer, self.buyer))
            self.assertIsNone(service.issue(self.offer, self.buyer, "message", "jwt"))
        self.assertEqual(self.stock(), 0)

    def test_revised_offer_and_competing_grants_for_last_stock(self):
        revised = {**self.offer, "version": "revision-2"}
        self.db.execute("UPDATE negotiation_grant SET offer_version=%s WHERE trade_id=%s", (revised["version"], self.key))
        other = uuid4().hex
        self.db.execute("""INSERT INTO negotiation_grant
            (trade_id,buyer,context_id,task_id,sku,quantity,unit_price,expires_at,inventory_unit)
            VALUES (%s,%s,%s,%s,%s,1,5000,%s,%s)""", (other, self.buyer, other, other, self.key, self.expiry, other))
        with self.service() as service:
            self.assertIsNone(service.issue(self.offer, self.buyer, "m", "jwt"))
            service.revoke(self.key, self.buyer, self.offer["version"])
        self.units[other] = {**self.units[self.key], "unit": other}
        competing = {**self.offer, "version": other, "taskId": other, "unit": other}

        def issue(offer):
            with self.service(offer["taskId"]) as service:
                return service.issue(offer, self.buyer, "m", "jwt")

        with ThreadPoolExecutor(max_workers=2) as threads:
            replies = list(threads.map(issue, [revised, competing]))
        self.assertEqual(sum(result is not None for result in replies), 1)
        self.assertEqual(self.stock(), 0)

    def test_expiry_blocks_replay_and_released_reservation_is_not_reused(self):
        with self.service() as service:
            row = service.grant(self.offer, self.buyer)
            self.db.execute("UPDATE inventory SET stock=0 WHERE sku=%s", (self.key,))
            self.db.execute("UPDATE negotiation_grant SET fingerprint=%s WHERE trade_id=%s",
                            (service.fingerprint(row), self.key))
            service.revoke(self.key, self.buyer, self.offer["version"])
            service.revoke(self.key, self.buyer, self.offer["version"])
            self.assertEqual(self.stock(), 1)
            self.assertIsNone(self.db.execute("SELECT fingerprint FROM negotiation_grant WHERE trade_id=%s",
                                              (self.key,)).fetchone()["fingerprint"])
            expired = int(time.time()) - 1
            self.db.execute("UPDATE negotiation_grant SET revoked_at=NULL,expires_at=%s WHERE trade_id=%s",
                            (expired, self.key))
            self.assertIsNone(service.issue({**self.offer, "expiresAt": expired*1000}, self.buyer, "m", "jwt"))

    def test_market_unit_before_sign_and_replay(self):
        original = self.units.pop(self.key)
        with self.service() as service:
            self.assertIsNone(service.issue(self.offer, self.buyer, "m", "jwt"))
            for changes in ({"sku": "changed"}, {"grade": "expired"}, {"expires_at": time.time()-1}, {"cost": 8000}):
                self.units[self.key] = {**original, **changes}
                self.assertIsNone(service.issue(self.offer, self.buyer, "m", "jwt"))
            self.assertEqual(self.stock(), 1)
            self.units[self.key] = original
            self.assertIsNone(service.issue({**self.offer, "unit": "different"}, self.buyer, "m", "jwt"))
            jwt = service.issue(self.offer, self.buyer, "m", "jwt")
            self.assertIn("checkout_jwt", jwt)
            del self.units[self.key]
            self.assertIsNone(service.issue(self.offer, self.buyer, "m", "jwt"))
            self.assertEqual(self.stock(), 0)
            service.revoke(self.key, self.buyer, self.offer["version"])
            self.assertFalse(service.verify(jwt, self.offer, self.buyer))
            # Local revocation cannot erase the shop signature from a delivered JWT.
            payload = market.jwt_payload(jwt["checkout_jwt"], self.wallet.address)
            self.assertEqual((payload["task"], payload["unit"], payload["price"]), (self.key, self.key, 5000))

    def test_offer_inventory_and_signer_guards(self):
        with self.service() as service:
            for changes in ({"version":"older"}, {"price":4999}, {"item":"other"}, {"expiresAt":100}):
                self.assertIsNone(service.issue({**self.offer, **changes}, self.buyer, "m", "jwt"))
            self.assertIsNone(service.issue(self.offer, "unverified-name", "m", "jwt"))
            for cost, stock, ask in [(5500, 1, 5000), (1000, 0, 5000), (1000, 1, 6000)]:
                self.db.execute("UPDATE inventory SET unit_cost=%s,stock=%s,ask_unit_price=%s WHERE sku=%s",
                                (cost, stock, ask, self.key))
                self.assertIsNone(service.issue(self.offer, self.buyer, "m", "jwt"))
            self.db.execute("UPDATE inventory SET ask_unit_price=5000 WHERE sku=%s", (self.key,))
            self.signer.revoke(self.kit_args["cap"])
            with self.assertRaises(PermissionError):
                service.issue(self.offer, self.buyer, "m", "jwt")
            self.assertEqual(self.stock(), 1)
            self.assertIsNone(self.db.execute("SELECT * FROM negotiation_checkout WHERE trade_id=%s",(self.key,)).fetchone())

    def test_existing_buyer_signature_reservation_and_receipt(self):
        from market_inventory import read_snapshot, sync_inventory
        sync_inventory(self.kit_args)
        payload = dict(protocol="r4-negotiation/1", action="reserve", round=4, market=os.environ["R4_MARKET_ID"],
                       chain_id=int(os.environ["R4_CHAIN_ID"]), seller=self.wallet.address.lower(), buyer=self.buyer,
                       expires_at=self.expiry, trade_id=self.key, task_id=self.key, context_id=self.key,
                       sku=self.key, quantity=1, unit_price=5000)
        args = dict(task_id=self.key, context_id=self.key, data={**payload, "signature":
                    base64.b64encode(self.buyer_key.sign(canonical(payload))).decode()})
        with ConnectionPool(os.environ["R4_PG_DSN"], min_size=1, max_size=2) as pool, self.service() as service:
            negotiator = Negotiator(PostgresStore(pool), payload["market"], payload["chain_id"], payload["seller"])
            self.assertEqual(negotiator.handle(args)["reply"], "reserved")
            sync_inventory(self.kit_args)
            self.assertEqual(self.stock(), 0)
            self.assertFalse(read_snapshot(self.kit_args)[1][self.key]["available"])
            receipt = service.issue(self.offer, self.buyer, "m", "receipt")
            self.assertTrue(service.verify(receipt, self.offer, self.buyer))
            self.assertEqual(self.stock(), 0)
            terms = {k: receipt["receipt"][k] for k in market.RECEIPT_KEYS}
            session = dict(terms, id="cs_test", unit=self.key, currency="credits", shop_url=self.kit_args["shop_url"])
            token = {"checkout_jwt": market.jwt_sign(self.wallet, session)}
            self.assertFalse(service.verify(token, self.offer, self.buyer, "cs_test"))
            self.assertFalse(service.verify(token, self.offer, self.buyer, "different"))
            service.revoke(self.key, self.buyer, self.offer["version"])
            self.assertFalse(service.verify(receipt, self.offer, self.buyer))
            self.assertFalse(service.verify(token, self.offer, self.buyer, "cs_test"))
            self.assertEqual(negotiator.handle(args)["reply"], "revoked_authorization")

    def acp_fixture(self):
        with self.service() as service:
            receipt = service.issue(self.offer, self.buyer, "msg", "receipt")["receipt"]
        remote = Mock()
        inventory = dict(round=4, units=[{**self.units[self.key], "cert": {}, "supplied_at": 1}])
        remote.call.return_value = SimpleNamespace(status_code=200, json=lambda: inventory)
        return remote, dict(receipt=receipt, line_items=[dict(id=self.key, quantity=1)])

    def acp_request(self, shop, method, path, data=None, *, wallet=None, unsigned=False, expired=False):
        body = json.dumps(data).encode() if data is not None else b""
        key = wallet or self.buyer_key
        expires = int(time.time()) + (-1 if expired else 90)
        proof = request_proof(method, path, body, self.wallet.address, key.address.lower(), expires)
        headers = {} if unsigned else {"x-r4-buyer": key.address.lower(), "x-r4-expires": str(expires),
                   "x-r4-signature": base64.b64encode(key.sign(canonical(proof))).decode()}
        req = SimpleNamespace(method=method, headers=headers)
        return shop.handle(req, path, body, self.kit_args["shop_url"])

    def test_acp_owner_concurrency_restart_and_cancel(self):
        remote, form = self.acp_fixture()
        def proxy():
            return GrantCheckedAcpShop(self.wallet, remote)
        async def exercise():
            other = market.maroo.Wallet.generate()
            for options in ({"unsigned": True}, {"expired": True}, {"wallet": other}):
                denied = await self.acp_request(proxy(), "POST", BASE, form, **options)
                self.assertIn(denied.status_code, (401, 409))
            remote.call.assert_not_called()
            replies = await asyncio.gather(*(self.acp_request(proxy(), "POST", BASE, form) for _ in range(20)))
            self.assertEqual(sorted(r.status_code for r in replies), [200]*19 + [201])
            sessions = [json.loads(r.body) for r in replies]
            self.assertEqual(sessions, [sessions[0]]*20)
            remote.call.assert_called_once()
            session = sessions[0]
            path = BASE + "/" + session["id"]
            token = {"checkout_jwt": session["checkout_jwt"]}
            with self.service() as service:
                self.assertTrue(service.verify(token, self.offer, self.buyer, session["id"]))
                self.assertFalse(service.verify(token, self.offer, self.buyer, "other"))
                self.assertFalse(service.verify(token, self.offer, other.address.lower(), session["id"]))
            for method, target in (("GET", path), ("POST", path+"/cancel"), ("POST", path+"/complete")):
                self.assertEqual((await self.acp_request(proxy(), method, target, unsigned=True)).status_code, 401)
                self.assertEqual((await self.acp_request(proxy(), method, target, wallet=other)).status_code, 409)
            self.assertEqual(json.loads((await self.acp_request(proxy(), "GET", path)).body), session)
            for _ in range(2):
                canceled = await self.acp_request(proxy(), "POST", path+"/cancel")
                self.assertEqual(canceled.status_code, 200)
                self.assertNotIn("checkout_jwt", json.loads(canceled.body))
            self.assertEqual(json.loads((await self.acp_request(proxy(), "GET", path)).body)["status"], "canceled")
            with self.service() as service:
                self.assertFalse(service.verify(token, self.offer, self.buyer, session["id"]))
            self.assertEqual((await self.acp_request(proxy(), "POST", path+"/complete")).status_code, 409)
            self.assertEqual((await self.acp_request(proxy(), "POST", BASE, form)).status_code, 409)
        asyncio.run(exercise())

    def test_acp_served_by_shop_launcher(self):
        _, form = self.acp_fixture()
        ctx = {**self.kit_args, "signer": self.signer}
        app = shop_app(ROOT, ctx["name"], SimpleNamespace(roles=["shop"]),
                       SimpleNamespace(ctx=ctx, handler=lambda _: None), [ctx["shop_url"]])
        async def exercise():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ctx["shop_url"]) as client:
                self.assertEqual((await client.get("/.well-known/acp.json")).json()["authentication"]["protocol"], "r4-acp/1")
                path, body = "/" + BASE, canonical(form)
                expires = int(time.time()) + 60
                proof = request_proof("POST", BASE, body, self.wallet.address, self.buyer, expires)
                headers = {"X-R4-Buyer": self.buyer, "X-R4-Expires": str(expires),
                           "X-R4-Signature": base64.b64encode(self.buyer_key.sign(canonical(proof))).decode()}
                self.assertEqual((await client.post(path, content=body)).status_code, 401)
                self.assertEqual((await client.post(path, headers=headers, content=body+b" ")).status_code, 401)
                created = await client.post(path, headers=headers, content=body)
                self.assertEqual(created.status_code, 201)
                self.assertEqual(created.json()["unit"], self.key)
        asyncio.run(exercise())

    def test_acp_schema_upgrade_preserves_existing_checkouts(self):
        schema = (ROOT / "backend/db/schema.sql").read_text()
        # A dedicated schema in the disposable test DB simulates upgrading an older checkout table.
        namespace = "upgrade_" + self.key
        ddl = schema.replace("public.", namespace + ".")
        self.db.execute("CREATE SCHEMA " + namespace)
        self.db.execute(ddl)
        table = namespace + ".negotiation_checkout"
        # The pre-ACP schema predates the status view and receipt columns.
        self.db.execute("DROP VIEW " + namespace + ".forum_offer_status")
        self.db.execute("ALTER TABLE " + namespace + ".negotiation_grant DROP COLUMN customer_receipt, DROP COLUMN receipt_message_id")
        self.db.execute("ALTER TABLE " + table + " DROP COLUMN acp_session")
        self.db.execute(f"INSERT INTO {namespace}.inventory VALUES ('a',1,2,2)")
        for trade in ("old", "new"):
            self.db.execute(f"""INSERT INTO {namespace}.negotiation_grant
                (trade_id,buyer,context_id,task_id,sku,quantity,unit_price,expires_at)
                VALUES (%s,'buyer','ctx',%s,'a',1,2,100)""", (trade, trade))
        def insert(trade):
            self.db.execute(f"""INSERT INTO {table}
                (trade_id,buyer,context_id,task_id,message_id,inventory_unit,offer_version,expires_at,route,artifact)
                VALUES (%s,'buyer','ctx',%s,'msg',%s,'1',100,'receipt',to_jsonb(%s::text))""", (trade,)*4)
        insert("old")
        self.db.execute(ddl)
        insert("new")
        self.db.execute(ddl)
        rows = self.db.execute(f"SELECT trade_id,acp_session FROM {table} ORDER BY trade_id").fetchall()
        self.assertEqual(rows, [dict(trade_id="new", acp_session=None),
                                dict(trade_id="old", acp_session={"status": "legacy_unverified"})])

    def acp_payment(self, session):
        order = "order-" + self.key
        def signed(mandate):
            return dict(mandate=mandate, sig=base64.b64encode(self.buyer_key.sign(canonical(mandate))).decode())
        return {"payment_data": dict(order=order, checkout_mandate=signed(dict(order=order, checkout_jwt=session["checkout_jwt"])),
                                     payment_mandate=signed(dict(order=order)))}

    def test_acp_complete_and_uncertain_market_response(self):
        remote, form = self.acp_fixture()
        shop = GrantCheckedAcpShop(self.wallet, remote)
        session = json.loads(asyncio.run(self.acp_request(shop, "POST", BASE, form)).body)
        path = BASE + "/" + session["id"]
        def complete(data):
            return asyncio.run(self.acp_request(shop, "POST", path+"/complete", data))
        remote.call.reset_mock()
        self.assertEqual(complete({}).status_code, 403)
        remote.call.assert_not_called()
        pay = self.acp_payment(session)
        remote.call.return_value = SimpleNamespace(status_code=400)
        self.assertEqual(complete(pay).status_code, 402)
        remote.call.side_effect = httpx.ReadTimeout("market reply unavailable")
        self.assertEqual(complete(pay).status_code, 503)
        self.assertEqual(complete(pay).status_code, 409)
        self.assertEqual(remote.call.call_count, 2)
        restored = GrantCheckedAcpShop(self.wallet, remote)
        state = json.loads(asyncio.run(self.acp_request(restored, "GET", path)).body)
        self.assertEqual((state["status"], state["settlement_order"]), ("settling", pay["payment_data"]["order"]))
        self.assertNotIn("checkout_jwt", state)

    def test_acp_completed_session_and_grant_revocation(self):
        remote, form = self.acp_fixture()
        shop = GrantCheckedAcpShop(self.wallet, remote)
        session = json.loads(asyncio.run(self.acp_request(shop, "POST", BASE, form)).body)
        path = BASE + "/" + session["id"]
        pay = self.acp_payment(session)
        remote.call.reset_mock()
        remote.call.return_value = SimpleNamespace(status_code=200, json=lambda: {"mandate_receipt": {"unit": self.key}})
        for _ in range(2):
            response = asyncio.run(self.acp_request(shop, "POST", path+"/complete", pay))
            self.assertEqual(json.loads(response.body)["status"], "completed")
        remote.call.assert_called_once()
        with self.service() as service:
            token = {"checkout_jwt": session["checkout_jwt"]}
            self.assertFalse(service.verify(token, self.offer, self.buyer, session["id"]))
            service.revoke(self.key, self.buyer, self.offer["version"])
        for method, target, data in (("POST", BASE, form), ("GET", path, None), ("POST", path+"/complete", pay)):
            self.assertEqual(asyncio.run(self.acp_request(shop, method, target, data)).status_code, 409)

    def test_direct_jwt_unit_expiry_and_legacy_inventory(self):
        from unittest.mock import patch
        unit_expiry = self.expiry - 30
        self.units[self.key]["expires_at"] = unit_expiry
        with self.service() as service:
            token = service.issue(self.offer, self.buyer, "m", "jwt")
            payload = market.jwt_payload(token["checkout_jwt"], self.wallet.address)
            self.assertEqual(payload["exp"], unit_expiry)
            with patch("checkout_service.time.time", return_value=unit_expiry):
                self.assertFalse(service.verify(token, self.offer, self.buyer))
                self.assertIsNone(service.issue(self.offer, self.buyer, "m", "jwt"))
            # A token from before expiry capping also needs a current inventory unit.
            from psycopg.types.json import Jsonb
            legacy = {"checkout_jwt": market.jwt_sign(self.wallet, dict(payload, exp=self.expiry))}
            self.db.execute("UPDATE negotiation_checkout SET artifact=%s WHERE trade_id=%s", (Jsonb(legacy), self.key))
            self.units[self.key]["expires_at"] = time.time() - 1
            self.assertFalse(service.verify(legacy, self.offer, self.buyer))

    def test_market_settlement_consumes_only_matching_jwt(self):
        with self.service() as service:
            token = service.issue(self.offer, self.buyer, "m", "jwt")
            self.assertTrue(service.verify(token, self.offer, self.buyer))
            digest = market.b64url(hashlib.sha256(token["checkout_jwt"].encode()).digest())
            entry = dict(order=self.key, shop=self.kit_args["shop_url"], amount=5000, item=self.key,
                         unit=self.key, checkout_hash=digest)
            for wrong in ({"checkout_hash": "different"}, {"amount": 4999}, {"shop": "different"}):
                self.ledger.append(dict(seq=len(self.ledger)+1, kind="settle", data={**entry, **wrong}))
            maintenance_pass(self.kit_args)
            self.assertTrue(service.verify(token, self.offer, self.buyer))
            self.ledger.append(dict(seq=len(self.ledger)+1, kind="settle", data=entry))
            # Simulate a checkout confirmed before the delivery schema was installed.
            self.db.execute("UPDATE negotiation_checkout SET direct_settled_order=%s,direct_settled_seq=%s WHERE trade_id=%s",
                            (self.key, len(self.ledger), self.key))
            self.db.execute("UPDATE checkout_ledger_cursor SET seq=%s,settlement_delivery_seq=0", (len(self.ledger),))
            maintenance_pass(self.kit_args)
            maintenance_pass(self.kit_args)
            self.assertFalse(service.verify(token, self.offer, self.buyer))
            self.assertIsNone(service.issue(self.offer, self.buyer, "m", "jwt"))
            row = self.db.execute("SELECT direct_settled_seq,direct_settled_order FROM negotiation_checkout WHERE trade_id=%s",
                                  (self.key,)).fetchone()
            self.assertEqual(row, dict(direct_settled_seq=len(self.ledger), direct_settled_order=self.key))
            self.assertEqual(self.db.execute("SELECT shop_fee,buyer_fee,amount FROM confirmed_market_settlements WHERE trade_id=%s",
                                             (self.key,)).fetchone(), dict(shop_fee=0,buyer_fee=0,amount=5000))
            self.assertEqual(self.stock(), 0)

    @unittest.skipUnless(os.getenv("R4_TEST_MARKET_DELIVERY"), "run npm run test:settlement against disposable databases")
    def test_market_delivery(self):
        sku = "G2d703bf8"
        self.db.execute("INSERT INTO inventory VALUES (%s,1000,1,5000)", (sku,))
        self.db.execute("UPDATE negotiation_grant SET sku=%s WHERE trade_id=%s", (sku, self.key))
        self.units[self.key]["sku"] = self.offer["item"] = sku
        with self.service() as service:
            token = service.issue(self.offer, self.buyer, "m", "jwt")["checkout_jwt"]
        digest = market.b64url(hashlib.sha256(token.encode()).digest())
        data = dict(order="order-" + self.key, shop=self.kit_args["shop_url"], amount=5000,
                    item=sku, unit=self.key, checkout_hash=digest, shop_fee=11, buyer_fee=12)
        self.ledger.append(dict(seq=1, kind="settle", data={**data, "item": "wrong-sku"}))
        maintenance_pass(self.kit_args)
        def pending():
            return self.db.execute("SELECT * FROM confirmed_market_settlements WHERE order_id=%s", (data["order"],)).fetchone()
        self.assertIsNone(pending())
        self.ledger.append(dict(seq=2, kind="settle", data=data))
        maintenance_pass(self.kit_args)
        self.assertIsNone(pending()["delivered_at"])
        with patch.dict(os.environ, R4_NEST_SETTLEMENT_URL="http://127.0.0.1:1/unavailable"):
            with self.assertRaises(httpx.ConnectError):
                deliver_next(self.kit_args)
        self.assertEqual(pending()["attempts"], 1)
        group = "market-delivery-" + self.key
        with TemporaryDirectory() as tmp, psycopg.connect(os.environ["PAYMENT_DATABASE_URL"], autocommit=True) as db:
            ready = Path(tmp) / "ready"
            app = subprocess.Popen(["node", "test/recovery/market-delivery-app.mjs", str(ready)],
                env={**os.environ, "PAYMENT_KAFKA_TOPIC": group, "PAYMENT_KAFKA_GROUP": group})
            try:
                deadline = time.monotonic() + 60
                while not ready.exists() or not ready.read_text():
                    self.assertIsNone(app.poll(), "test Nest instance stopped during startup")
                    self.assertLess(time.monotonic(), deadline, "test Nest startup timed out")
                    time.sleep(0.1)
                url = ready.read_text() + "/payment/market-settlements"
                with httpx.Client(timeout=15) as http:
                    [record] = http.get(url).json()
                    self.assertNotIn("checkout_jwt", record)
                    body = {k: record[k] for k in ("market","chain","order_id","sku","inventory_unit","checkout_hash",
                                                   "quantity","amount","shop_fee","buyer_fee")}
                    self.assertEqual(http.post(url, json={**body,"sku":"wrong"}).status_code, 409)
                    self.assertEqual(http.post(url, json={**body,"order_id":"unknown"}).status_code, 404)
                    db.execute("ALTER TABLE outbox_events ADD CONSTRAINT fail_test_delivery CHECK(false) NOT VALID")
                    self.assertEqual(http.post(url, json=body).status_code, 500)
                    for table in ("payment_trades","payment_trade_items","payment_market_orders","transaction_events","ledger_entries"):
                        self.assertEqual(db.execute("SELECT count(*) FROM " + table).fetchone()[0], 0)
                    db.execute("ALTER TABLE outbox_events DROP CONSTRAINT fail_test_delivery")
                    with ThreadPoolExecutor(max_workers=20) as pool:
                        replies = list(pool.map(lambda _: http.post(url, json=body).raise_for_status().json(), range(20)))
                    self.assertEqual(replies, [replies[0]] * 20)
                    # Nest committed. The shop has not received an acknowledgement.
                    self.assertIsNone(pending()["delivered_at"])
                    ctx = {**self.kit_args, "signer": self.signer}
                    shop = shop_app(ROOT, ctx["name"], SimpleNamespace(roles=["shop"]),
                                    SimpleNamespace(ctx=ctx, handler=lambda _: None), [ctx["shop_url"]])

                    async def restart_shop():
                        async with shop.router.lifespan_context(shop):
                            deadline = time.monotonic() + 15
                            while pending()["delivered_at"] is None:
                                self.assertLess(time.monotonic(), deadline, "shop worker did not retry automatically")
                                await asyncio.sleep(0.1)

                    with patch.dict(os.environ, R4_NEST_SETTLEMENT_URL=url):
                        asyncio.run(restart_shop())
                    self.assertEqual(pending()["attempts"], 2)
                    self.assertIsNotNone(http.get(url).json()[0]["delivered_at"])
                self.assertEqual(db.execute("""SELECT o.order_id,t.contract_hash,i.sku,i.inventory_unit,i.quantity,t.amount,t.status
                    FROM payment_market_orders o JOIN payment_trade_items i USING(txn_id) JOIN payment_trades t USING(txn_id)
                    """).fetchall(), [(data["order"],digest,sku,self.key,1,5000,"settled")])
                self.assertEqual(dict(db.execute("SELECT account,delta FROM ledger_entries").fetchall()),
                                 dict(user=-5012,seller=4989,platform=23))
                self.assertEqual(db.execute("SELECT count(*) FROM outbox_events JOIN transaction_events USING(event_id)").fetchone(), (1,))
                if os.environ.get("KAFKA_BROKERS"):
                    deadline = time.monotonic() + 30
                    while not db.execute("SELECT 1 FROM processed_events WHERE consumer_name=%s", (group,)).fetchone():
                        self.assertLess(time.monotonic(), deadline, "Kafka consumer did not apply the settlement")
                        time.sleep(0.1)
                    self.assertEqual(db.execute("SELECT settled_count,settled_amount,settled_fee FROM payment_event_aggregates WHERE consumer_name=%s",
                                                (group,)).fetchone(), (1,5000,23))
                if os.getenv("R4_CUSTOMER_PY"):
                    # Run the official customer's ACP purchase through this same isolated Nest instance.
                    self.key = uuid4().hex
                    self.units.clear()
                    self.units[self.key] = dict(unit=self.key, sku=self.key, cost=1000, cert={}, supplied_at=1)
                    order = self.official_purchase()
                    with patch.dict(os.environ, R4_NEST_SETTLEMENT_URL=url):
                        self.assertTrue(deliver_next(self.kit_args))
                        self.assertFalse(deliver_next(self.kit_args))
                    self.assertEqual(db.execute("""SELECT i.inventory_unit,t.amount FROM payment_market_orders o
                        JOIN payment_trade_items i USING(txn_id) JOIN payment_trades t USING(txn_id)
                        WHERE o.order_id=%s""", (order,)).fetchall(), [(self.key,1345)])
                    if os.environ.get("KAFKA_BROKERS"):
                        deadline = time.monotonic()+30
                        while db.execute("""SELECT settled_count,settled_amount FROM payment_event_aggregates
                                            WHERE consumer_name=%s""", (group,)).fetchone() != (2,6345):
                            self.assertLess(time.monotonic(), deadline, "ACP settlement did not reach Kafka consumer")
                            time.sleep(0.1)
            finally:
                app.terminate()
                try:
                    app.wait(20)
                except subprocess.TimeoutExpired:
                    app.kill()
                    app.wait()

    def test_expired_unissued_stock_released_once(self):
        self.db.execute("UPDATE inventory SET stock=0 WHERE sku=%s", (self.key,))
        self.db.execute("UPDATE negotiation_grant SET expires_at=0,fingerprint='reserved' WHERE trade_id=%s", (self.key,))
        def sweep(_):
            with psycopg.connect(os.environ["R4_PG_DSN"], autocommit=True) as conn:
                return expire_reservations(conn)
        with ThreadPoolExecutor(max_workers=4) as threads:
            counts = list(threads.map(sweep, range(8)))
        self.assertEqual(sum(counts), 1)
        self.assertEqual(self.stock(), 1)
        self.assertEqual(sweep(None), 0)
        with self.service() as service:
            self.assertIsNone(service.issue(self.offer, self.buyer, "m", "jwt"))

    def test_inventory_worker_waits_for_market_registration(self):
        from threading import Event
        ctx = {**self.kit_args, "tokens": {}, "signer": self.signer}
        app = shop_app(ROOT, ctx["name"], SimpleNamespace(roles=["shop"]),
                       SimpleNamespace(ctx=ctx, handler=lambda _: None), [ctx["shop_url"]])
        started, synced = Event(), Event()

        async def exercise():
            with patch("checkout_maintenance.maintenance_pass", side_effect=lambda _: started.set()), \
                 patch("checkout_maintenance.deliver_next", return_value=False), \
                 patch("checkout_maintenance.sync_inventory", side_effect=lambda _: synced.set()) as sync:
                async with app.router.lifespan_context(app):
                    self.assertTrue(await asyncio.to_thread(started.wait, 2))
                    sync.assert_not_called()
                    ctx["tokens"]["shop"] = "test-shop-token"
                    self.assertTrue(await asyncio.to_thread(synced.wait, 3))
                    sync.assert_called_once_with(ctx)
        asyncio.run(exercise())

    def test_shop_lifespan_expires_only_unissued_reservations(self):
        other = self.key + "-second"
        self.units[other] = {**self.units[self.key], "unit": other}
        self.db.execute("UPDATE inventory SET stock=2 WHERE sku=%s", (self.key,))
        with self.service() as service:
            self.assertIn("checkout_jwt", service.issue(self.offer, self.buyer, "m", "jwt"))
        self.db.execute("UPDATE negotiation_grant SET expires_at=0 WHERE trade_id=%s", (self.key,))
        self.db.execute("UPDATE inventory SET stock=stock-1 WHERE sku=%s", (self.key,))
        pending = self.key + "-pending"
        self.db.execute("""INSERT INTO negotiation_grant
            (trade_id,buyer,context_id,task_id,sku,quantity,unit_price,expires_at,fingerprint)
            VALUES (%s,%s,%s,%s,%s,1,5000,0,'reserved')""", (pending, self.buyer, pending, pending, self.key))
        ctx = {**self.kit_args, "signer": self.signer}
        app = shop_app(ROOT, ctx["name"], SimpleNamespace(roles=["shop"]),
                       SimpleNamespace(ctx=ctx, handler=lambda _: None), [ctx["shop_url"]])
        async def exercise():
            async with app.router.lifespan_context(app):
                for _ in range(100):
                    if self.stock() == 1:
                        return
                    await asyncio.sleep(0.05)
                self.fail("shop startup did not release the pending reservation")
        asyncio.run(exercise())
        issued = self.db.execute("SELECT revoked_at,fingerprint FROM negotiation_grant WHERE trade_id=%s",
                                 (self.key,)).fetchone()
        self.assertIsNone(issued["revoked_at"])
        self.assertIsNotNone(issued["fingerprint"])
        self.assertEqual(self.stock(), 1)

    def test_checkout_jwt_verifier(self):
        for payload in ({"price": True}, {"price": 10, "exp": self.expiry - 200}):
            self.assertIsNone(shop_jwt_payload(market.jwt_sign(self.wallet, payload), self.wallet.address))
        token = market.jwt_sign(self.wallet, {"price": 10, "exp": self.expiry})
        self.assertEqual(shop_jwt_payload(token, self.wallet.address)["price"], 10)
        self.assertIsNone(shop_jwt_payload(token, self.buyer))
        self.assertIsNone(shop_jwt_payload("unexpected." + token.split(".", 1)[1], self.wallet.address))

    def seller_endpoint(self, public_url=None, review=None):
        signer = ShopSigner({"shop": self.wallet}, None)
        self.addCleanup(signer.http.server_close)
        self.addCleanup(signer.http.shutdown)
        events = []
        def deliver(event):
            events.append(event)
            # An untrusted fallback result must never become the customer's checkout.
            event.answer = {"reply": "상품을 확인했습니다.", "data": {"receipt": {"item": "sample"}}}
            if event.frm.startswith(("authenticated buyer", "customer receipt review")):
                if review:
                    return review(event)
                event.answer["data"] = {"intent": "confirm"}
            event.done.set()
            return event

        ctx = {**self.kit_args, "signer": signer}
        if public_url:
            ctx["shop_url"] = public_url
        temp_shop = TemporaryDirectory()
        self.addCleanup(temp_shop.cleanup)
        shop_root = Path(temp_shop.name)
        (shop_root / "logs").mkdir()
        app = shop_app(shop_root, ctx["name"], SimpleNamespace(roles=["shop"], deliver=deliver),
                       SimpleNamespace(ctx=ctx, handler=lambda _: None), [ctx["shop_url"]])
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://shop"), signer, events

    def signed(self, intent, mid, offer, wallet, *, route="jwt", buyer=None, proof_ttl=60000):
        task = offer["taskId"]
        action = dict(protocol=PROTOCOL, market=os.environ["R4_MARKET_ID"], chain=int(os.environ["R4_CHAIN_ID"]),
                      buyer=buyer or self.buyer, seller=self.wallet.address.lower(), intent=intent, route=route,
                      offer=offer, taskId=task, contextId=task, messageId=mid)
        if route == "jwt" and intent == "confirm" and proof_ttl is not None:
            action.update(nonce=uuid4().hex, proofExpiresAt=int(time.time()*1000) + proof_ttl)
        signature = base64.b64encode(wallet.sign(canonical(action))).decode()
        return dict(role="ROLE_USER", messageId=mid, taskId=task, contextId=task,
                    parts=[{"data": dict(protocol=PROTOCOL, action=action, signature=signature)}])

    async def send(self, client, message):
        res = await client.post("/", headers={"A2A-Version": "1.0"}, json={
            "jsonrpc": "2.0", "id": 1, "method": "SendMessage", "params": {"message": message}})
        res.raise_for_status()
        return res.json()

    @staticmethod
    def artifacts(response):
        result = response["result"]
        return [p["data"] for a in result.get("task", result).get("artifacts", []) for p in a["parts"]]

    def test_forum_offer_last_stage(self):
        decisions = iter(("timeout", "unavailable", "hold", "confirm", "confirm"))
        def review(event):
            decision = next(decisions)
            if decision != "timeout":
                event.model_unavailable = decision == "unavailable"
                event.answer = {"data": {"intent": decision}}
                event.done.set()
            return event

        client, _, _ = self.seller_endpoint(review=review)
        self.addCleanup(lambda: asyncio.run(client.aclose()))
        def send(text, task=None):
            msg = dict(role="ROLE_USER", messageId=uuid4().hex, metadata={"from": "buyer"}, parts=[{"text": text}])
            if task:
                msg["taskId"] = task
            return asyncio.run(self.send(client, msg))["result"]["task"]

        quote = send(f"구매제안 {self.key} A등급 1개")
        task = quote["id"]
        def status():
            return self.db.execute("SELECT * FROM public.forum_offer_status WHERE task_id=%s", (task,)).fetchone()
        self.assertEqual(status()["stage"], "awaiting_confirmation")
        self.assertNotIn("포럼", quote["status"]["message"]["parts"][0]["text"])
        send("포럼 확인", task)
        self.assertEqual(status()["stage"], "awaiting_confirmation")
        with patch("shop_agent.agent_kit.A2A_WAIT", 0.01):
            send("구매 확정", task)
        self.assertEqual(status()["stage"], "model_timeout")
        send("구매 확정", task)
        self.assertEqual(status()["stage"], "model_unavailable")
        send("구매 확정", task)
        self.assertEqual(status()["stage"], "approval_held")
        self.units[self.key]["grade"] = "C"
        send("구매 확정", task)
        self.assertEqual(status()["stage"], "stock_changed")
        self.units[self.key]["grade"] = "A"
        first = send("구매 확정", task)
        self.assertEqual(status()["stage"], "receipt_ready")
        self.assertEqual(self.stock(), 1)
        self.assertEqual(send("구매 확정", task)["artifacts"][0]["parts"], first["artifacts"][0]["parts"])

    def test_official_talk_indicative_prices_before_authentication(self):
        unit = self.units[self.key]
        unit.update(list_price=2000, grade="B", name="쌀 5kg")
        expired = {**unit, "unit": uuid4().hex, "grade": "A", "expires_at": time.time()-1}
        cheaper = {**unit, "unit": uuid4().hex, "grade": "C", "cost": 900}
        for other in (expired, cheaper):
            self.units[other["unit"]] = other
            self.addCleanup(self.units.pop, other["unit"])

        async def inquire():
            client, _, events = self.seller_endpoint()
            async with client:
                msg = dict(role="ROLE_USER", messageId=uuid4().hex,
                           parts=[{"text": "가격표 주세요"}], metadata={"from": "household"})
                result = await self.send(client, msg)
                task = result["result"]["task"]
                reply = task["status"]["message"]["parts"][0]["text"]
                self.assertIn(f"({self.key}) B등급 · 1개 1,345 credits", reply)
                self.assertIn(f"({self.key}) C등급 · 1개 1,233 credits", reply)
                self.assertNotIn(f"({self.key}) A등급", reply)
                self.assertEqual(self.artifacts(result), [])
                self.assertEqual(events, [])
                named = {**msg, "messageId": uuid4().hex, "parts": [{"text": "쌀 B등급 1포 얼마인가요?"}]}
                response = await self.send(client, named)
                self.assertEqual(len(events), 1)
                event = events[0]
                self.assertIn(named["parts"][0]["text"], event.text)
                self.assertIn({"shop_reference_prices": reply}, event.history)
                self.assertEqual(response["result"]["task"]["status"]["message"]["parts"][0]["text"], event.answer["reply"])
                self.assertEqual(self.artifacts(response), [])
                self.assertEqual(self.stock(), 2)
        asyncio.run(inquire())

    def test_detergent_exclusions_and_mixed_price_recheck(self):
        unit = self.units[self.key]
        unit.update(name="유한젠 과탄산소다 표백제 2kg", grade="C")
        for key, fields in [("bleach2", {}), ("bag", dict(sku="bag", name="샤르르 세탁망", cost=3802))]:
            self.units[key] = {**unit, **fields, "unit": key}
            self.addCleanup(self.units.pop, key)
        client, _, events = self.seller_endpoint()
        self.addCleanup(lambda: asyncio.run(client.aclose()))
        task = {}
        previous = None
        for text in ("세탁 세제 있나요?", "과탄산소다는 베이킹소다랑 다른 거라 그건 말고요. 재고 있어요?",
                     "표백제는 보류할게요. 승합차 소모품도 있나요? 샤르르 세탁망은 C등급 1개 4,563원으로 맞는지 확인 부탁드려요."):
            msg = dict(role="ROLE_USER", messageId=uuid4().hex, metadata={"from": "household"},
                       parts=[{"text": text}], **task)
            result = asyncio.run(self.send(client, msg))
            self.assertEqual(self.artifacts(result), [])
            reply = result["result"]["task"]
            task = dict(taskId=reply["id"], contextId=reply["contextId"])
            event = events[-1]
            if "4,563원" in text:
                direct = reply["status"]["message"]["parts"][0]["text"]
                self.assertIn("C등급 1개, 4,563크레딧", direct)
                self.assertIn("승합차 소모품", event.text)
                self.assertNotIn("4,563원", event.text)
                self.assertIn(event.answer["reply"], direct)
            else:
                self.assertIn(text, event.text)
            if previous:
                self.assertIn({"them":previous}, event.history)
            prices = event.history[-1]["shop_reference_prices"]
            self.assertIn("유한젠 과탄산소다 표백제 2kg", prices)
            self.assertIn("1,345 credits · 판매 가능 2개", prices)
            self.assertIn("샤르르 세탁망 (bag) C등급 · 1개 4,563 credits · 판매 가능 1개", prices)
            previous = text
        self.assertEqual(len(events), 3)
        saved = self.db.execute("SELECT sku,grade,ceiling FROM stock_suggestions WHERE task_id=%s",
                                (task["taskId"],)).fetchone()
        self.assertEqual(saved, dict(sku="bag", grade="C", ceiling=4563))

    def test_single_unit_price_recheck_through_purchase(self):
        unit = self.units[self.key]
        unit.update(name="샤르르 세탁망", grade="C", cost=3802)
        client, _, events = self.seller_endpoint()
        self.addCleanup(lambda: asyncio.run(client.aclose()))

        def ask(text, previous=None):
            msg = dict(role="ROLE_USER", metadata={"from":"household"}, messageId=uuid4().hex,
                       parts=[{"text":text}])
            if previous:
                msg.update(taskId=previous["id"], contextId=previous["contextId"])
            task = asyncio.run(self.send(client, msg))["result"]["task"]
            return task, task["status"]["message"]["parts"][0]["text"]

        question = "샤르르 세탁망 C등급 1개, 4,563원 맞나요?"
        with patch("talk_prices.price_reply", side_effect=AssertionError("no reference price lookup")):
            initial, text = ask(question)
            self.assertNotIn("artifacts", initial)
            self.assertIn("C등급 1개, 4,563크레딧", text)
            self.assertIn(f"{self.key} C등급 하나요", text)
            with patch("market_inventory.market_rows", side_effect=httpx.ConnectError("offline")):
                _, cached = ask(question)
                self.assertIn("마지막 로컬 기록", cached)
                self.assertIn("KST", cached)
                self.assertIn("4,563크레딧", cached)
            with patch("talk_prices.inquiry_snapshot", return_value=(False, None, {})):
                _, unknown = ask(question)
                self.assertIn("확인할 수 없습니다", unknown)
                self.assertNotIn("4,563", unknown)
            _, wrong_grade = ask("샤르르 세탁망 B등급 1개 가격이 4563원 맞을까요?")
            self.assertIn("B등급은 판매 가능한 재고가 확인되지 않습니다", wrong_grade)
            other = uuid4().hex
            self.units[other] = {**unit, "unit":other, "sku":other, "name":"다른 세탁망"}
            _, choices = ask("세탁망 C등급 1개, 4563원인가요?")
            self.assertIn(self.key, choices)
            self.assertIn(other, choices)
            self.assertNotIn("크레딧입니다", choices)
            self.units.pop(other)
            unit["cost"] = 5000
            _, refused = ask(f"{self.key} C등급 하나요", initial)
            self.assertNotIn("제안 ID", refused)
            updated, text = ask(f"{self.key} C등급 1개 4563크레딧 맞죠?")
            self.assertIn("C등급 1개, 6,000크레딧", text)
            proposal, text = ask(f"{self.key} C등급 하나요", updated)
            self.assertIn("제안 ID", text)
            self.assertIn("6,000 credits", text)
            self.assertEqual(proposal["artifacts"][0]["parts"][0]["data"], {"kind": "no_checkout"})
            unit["expires_at"] = time.time()-1
            _, sold_out = ask(question)
            self.assertIn("판매 가능한 재고가 확인되지 않습니다", sold_out)
            self.assertNotIn("하나요", sold_out)
        self.assertFalse(events)

    def test_rice_expiry_question_lists_sellable_units_without_opening_offer(self):
        from datetime import datetime
        from purchase_conditions import KST
        end = int(time.time()) + 86400
        self.units[self.key].update(name="새청무 쌀 5kg", grade="C", expires_at=end)
        for key, expiry in [("rice2", end+86400), ("unknown", None), ("expired", end-86401)]:
            self.units[key] = {**self.units[self.key], "unit": key, "expires_at": expiry}
            self.addCleanup(self.units.pop, key)
        client, _, events = self.seller_endpoint()
        self.addCleanup(lambda: asyncio.run(client.aclose()))
        msg = dict(role="ROLE_USER", messageId=uuid4().hex, metadata={"from":"household"},
                   parts=[{"text":"쌀의 유통기한이 언제까지인가요?"}])
        result = asyncio.run(self.send(client, msg))
        self.assertEqual(self.artifacts(result), [])
        reply = result["result"]["task"]["status"]["message"]["parts"][0]["text"]
        self.assertIn("판매 가능 3개", reply)
        for stamp in (end, end+86400):
            self.assertIn(datetime.fromtimestamp(stamp, KST).strftime("%Y-%m-%d %H:%M"), reply)
        self.assertIn("남은 기한", reply)
        self.assertIn("시장에 기한이 등록되지 않음", reply)
        self.assertEqual(events, [])
        self.assertFalse(self.db.execute("SELECT 1 FROM negotiation_grant WHERE sku=%s AND buyer LIKE 'talk:%%'",
                                         (self.key,)).fetchone())

    def test_offer_with_grade_question_uses_named_product(self):
        self.units[self.key].update(list_price=2000, grade="B", name="독도사랑 새청무 쌀 5kg")
        other = uuid4().hex
        self.units[other] = dict(self.units[self.key], sku=other, unit=other, name="세탁 세제")
        self.addCleanup(self.units.pop, other)

        async def inquire():
            client, _, events = self.seller_endpoint()
            async with client:
                msg = {"role": "ROLE_USER", "messageId": uuid4().hex, "metadata": {"from": "household"},
                       "parts": [{"text": "쌀 B등급 1포 구매할게요. 결제서에도 B등급이 표시되나요?"}]}
                response = await self.send(client, msg)
                task = response["result"]["task"]
                reply = task["status"]["message"]["parts"][0]["text"]
                self.assertIn(f"{self.key} B등급 1개", reply)
                self.assertIn("결제서에 B등급을 표시", reply)
                self.assertEqual(self.artifacts(response), [{"kind": "no_checkout"}])
                self.assertEqual(events, [])
                self.assertEqual(self.stock(), 1)
        asyncio.run(inquire())

    def test_stock_inquiry_to_price_capped_proposal(self):
        self.units[self.key].update(name="유한젠 과탄산소다 2kg")
        expensive = "other-" + self.key
        self.units[expensive] = {**self.units[self.key], "unit": expensive, "cost": 3000}
        client, _, _ = self.seller_endpoint()
        self.addCleanup(lambda: asyncio.run(client.aclose()))
        def talk(text, task=None, author="household", context=None):
            msg = dict(role="ROLE_USER", messageId=uuid4().hex, metadata={"from": author}, parts=[{"text": text}])
            if task:
                msg["taskId"] = task
            if context:
                msg["contextId"] = context
            return asyncio.run(self.send(client, msg))["result"]["task"]
        question = "유한젠 과탄산소다 2kg A등급이 지금 실제 재고 있는지, 최종 가격과 제품 상태·보증을 알려주이소."
        inquiry = talk(question)
        answer = inquiry["status"]["message"]["parts"][0]["text"]
        self.assertIn("판매 가능 2개", answer)
        self.assertIn("보증 조건은 확인할 정보가 없습니다", answer)
        self.assertIn("1,345 credits 이하", answer)
        self.assertNotIn("artifacts", inquiry)
        other = talk("네", inquiry["id"], author="another", context=inquiry["contextId"])
        self.assertFalse(other["id"].startswith("talk-"))
        # A new launcher has no in-memory A2A task store or price cache.
        asyncio.run(client.aclose())
        client, _, _ = self.seller_endpoint()
        proposal = talk("네", inquiry["id"])
        self.assertIn("제안 ID", proposal["status"]["message"]["parts"][0]["text"])
        self.assertEqual(proposal["artifacts"][0]["parts"][0]["data"], {"kind": "no_checkout"})
        self.assertEqual(talk("네", inquiry["id"])["id"], proposal["id"])
        grant = self.db.execute("SELECT inventory_unit,unit_price FROM negotiation_grant WHERE task_id=%s",
                                (proposal["id"],)).fetchone()
        self.assertEqual((grant["inventory_unit"], grant["unit_price"]), (self.key, 1345))
        fresh = talk(question)
        del self.units[self.key]
        refused = talk("네", fresh["id"])
        self.assertIn("재고가 없습니다", refused["status"]["message"]["parts"][0]["text"])

    def test_one_unit_selection_and_conditional_followup_without_yes(self):
        rice = self.units[self.key]
        rice.update(name="새청무 쌀 5kg", expires_at=int(time.time()) + 3 * 86400)
        bag = "bag-" + self.key
        self.units[bag] = {**rice, "sku": bag, "unit": bag, "name": "침구 세탁망"}
        self.addCleanup(self.units.pop, bag)
        client, _, events = self.seller_endpoint()
        self.addCleanup(lambda: asyncio.run(client.aclose()))

        def ask(text, task=None):
            msg = dict(role="ROLE_USER", messageId=uuid4().hex, metadata={"from": "household"}, parts=[{"text": text}])
            if task:
                msg.update(taskId=task["id"], contextId=task["contextId"])
            return asyncio.run(self.send(client, msg))["result"]["task"]

        def reply(task):
            return task["status"]["message"]["parts"][0]["text"]

        def proposal(text, sku, task=None):
            result = ask(text, task)
            self.assertIn("제안 ID", reply(result))
            self.assertIn(sku, reply(result))
            self.assertEqual(result["artifacts"][0]["parts"][0]["data"], {"kind": "no_checkout"})
            return result

        proposal("쌀 5kg 한 포 사려고요. 얼마예요?", self.key)
        catalog = ask("전체 재고 있나요?")
        self.assertNotIn("artifacts", catalog)
        self.assertIn("1,345 credits", reply(catalog))
        proposal("세탁망 하나요", bag, catalog)
        proposal("쌀 한 포요", self.key, catalog)
        stock = ask("쌀 재고 있나요?")
        followup = "기한이 이틀 이상 남았으면 한 포 살게요"
        result = proposal(followup, self.key, stock)
        self.assertIn("남은 기한 최소 2일", reply(result))
        self.assertIn("1,345 credits 이하", reply(result))
        rice["expires_at"] = int(time.time()) + 86400
        self.assertNotIn("제안 ID", reply(ask(followup, stock)))
        self.assertNotIn("제안 ID", reply(ask("쌀 10kg 한 포요")))
        self.assertFalse(events)

    def test_suggestion_expiry_replacement_and_cancellation(self):
        from talk_prices import TalkPriceHandler
        handler = TalkPriceHandler(SimpleNamespace(ctx=self.kit_args))
        task, author = self.key, "test-buyer"
        yes = {"role":"ROLE_USER", "metadata":{"from":author}, "taskId":task, "parts":[{"text":"네"}]}
        handler.remember(task, author, ("sku1","A",7000))
        handler.remember(task, author, ("sku2","C",3000))
        self.assertEqual(handler.continuation(yes)[0], ("sku2","C",3000))
        self.assertIsNone(handler.continuation({**yes,"parts":[{"text":"취소"}]}))
        self.assertIsNone(handler.continuation(yes))
        handler.remember(task, author, ("sku1","A",7000))
        self.db.execute("UPDATE stock_suggestions SET expires_at=now() WHERE task_id=%s",(task,))
        self.assertIsNone(handler.continuation(yes))

    def test_compound_inquiry_and_served_card_follow_available_units(self):
        self.units[self.key].update(name="독도사랑 새청무 쌀 5kg / 26년산 햅쌀", grade="C")
        for sku, name, category in [("bleach", "유한젠 표백제", "청소/생활잡화"),
                                    ("bag", "침구 세탁망", "가구/침구")]:
            self.units[sku] = {**self.units[self.key], "unit":sku, "sku":sku, "name":name, "category":category}
        client, _, _ = self.seller_endpoint()
        self.addCleanup(lambda: asyncio.run(client.aclose()))
        msg = dict(role="ROLE_USER", messageId=uuid4().hex, metadata={"from":"household"},
                   parts=[{"text":"독도사랑 새청무 쌀 5kg 재고가 지금도 있습니까? 등급별 수량과 최종 가격, 햅쌀이면 수확 연도도 알려주이소. 일반 세탁·청소용품이나 치약·칫솔 재고도 있으면 상품명, 가격, 등급을 같이 부탁합니다."}])
        task = asyncio.run(self.send(client,msg))["result"]["task"]
        reply = task["status"]["message"]["parts"][0]["text"]
        for word in ("26년산", "유한젠 표백제", "침구 세탁망", "판매 가능 재고 없음: 치약, 칫솔", self.key+" C등급 1개를"):
            self.assertIn(word,reply)
        def card():
            return asyncio.run(client.get("/.well-known/agent-card.json")).json()["description"]
        self.assertIn("침구 세탁망 (bag) C등급 1개", card())
        self.units.pop("bag")
        from market_inventory import sync_inventory
        sync_inventory(self.kit_args)
        self.assertNotIn("침구 세탁망",card())
        self.db.execute("UPDATE market_inventory_sync SET checked_at=now()-interval '1 hour'")
        self.assertNotIn("credits",card())

    def test_miniapp_trade_status_with_prior_forum_history(self):
        import miniapp
        from agent_kit import Event
        from stock_inquiry import trade_status_reply
        self.units[self.key].update(name="테스트 쌀", grade="B")
        async def scenario(root):
            (root / ".kit").mkdir()
            (root / ".kit/chat.jsonl").write_text(json.dumps({"who":"agent","text":"포럼 게시글 #98709","conversation":"guest"})+"\n")
            mind = Mock(app_tools={})
            web = miniapp.app(root, mind, Mock(tools={}), Event,
                              shop_status_reply=lambda text: trade_status_reply(self.kit_args, text))
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=web), base_url="http://test") as client:
                response = await client.post("/api/chat", json={"text":"안뇽 거래 있나용","user":"guest"})
                reply = response.json()["reply"]
                self.assertIn("확인된 시장 정산", reply)
                self.assertIn("테스트 쌀", reply)
                self.assertIn("B등급 1개", reply)
                self.assertNotIn("98709", reply)
                mind.deliver.assert_not_called()
                with patch("stock_inquiry.recent_settlements", return_value=None):
                    reply = (await client.post("/api/chat", json={"text":"거래 있나요?"})).json()["reply"]
                self.assertIn("조회할 수 없습니다", reply)
                self.assertNotIn("정산은 0건", reply)
        with TemporaryDirectory() as tmp:
            asyncio.run(scenario(Path(tmp)))

    def test_stock_inquiry_market_fallback_and_checkout_sync(self):
        from market_inventory import read_snapshot, sync_inventory
        self.units[self.key]["name"] = "새청무 쌀"
        other = "other-" + self.key
        self.units[other] = {**self.units[self.key], "unit": other}
        ctx = self.kit_args
        client, _, events = self.seller_endpoint()
        self.addCleanup(lambda: asyncio.run(client.aclose()))
        def inquire(text):
            response = asyncio.run(self.send(client, dict(role="ROLE_USER", messageId=uuid4().hex,
                    metadata={"from":"household"}, parts=[{"text":text}])))
            return response["result"]["task"]["status"]["message"]["parts"][0]["text"]

        self.assertIn("판매 가능 2개", inquire("쌀 몇 개 남았어요?"))
        self.assertEqual(self.stock(), 2)
        # Commit issuance while the refresh already has an older market response in flight.
        from market_inventory import market_rows
        from threading import Event
        fetched, resume = Event(), Event()
        def slow_read(*args):
            units = market_rows(*args)
            fetched.set()
            if not resume.wait(10):
                raise TimeoutError("test did not release market response")
            return units
        with patch("market_inventory.market_rows", side_effect=slow_read), ThreadPoolExecutor(1) as pool:
            refresh = pool.submit(sync_inventory, ctx)
            try:
                self.assertTrue(fetched.wait(5))
                with self.service() as service:
                    self.assertIsNotNone(service.issue(self.offer, self.buyer, "confirmed", "jwt"))
            finally:
                resume.set()
            refresh.result()
        with patch("market_inventory.market_rows", side_effect=httpx.ConnectError("offline")):
            cached = inquire("재고 있어요?")
            self.assertIn("마지막 로컬 기록", cached)
            self.assertIn("판매 가능 1개", cached)
        sync_inventory(ctx)
        self.assertEqual(self.stock(), 1)
        self.units[other]["grade"] = "invalid"
        rejected = inquire("쌀 재고 있어요?")
        self.assertIn("마지막 로컬 기록", rejected)
        self.assertIn("판매 가능 1개", rejected)
        del self.units[self.key]
        del self.units[other]
        self.assertIn("보유 재고가 0개", inquire("재고 있어요?"))
        self.assertEqual(self.stock(),0)
        with patch("market_inventory.market_rows", side_effect=httpx.ConnectError("offline")):
            self.assertIn("보유 재고가 0개", inquire("몇 개 남았어요?"))
        self.assertEqual(read_snapshot(ctx)[1], {})
        self.assertEqual(events, [])

    def test_conditional_offers_use_matching_stock_across_products(self):
        unit = self.units[self.key]
        unit.update(name="유한젠 과탄산소다 표백제 2kg", grade="A")
        fresh = "fresh-" + self.key
        self.units[fresh] = {**unit, "unit": fresh, "expires_at": int(time.time()) + 86400 * 5}
        self.addCleanup(self.units.pop, fresh)
        other = "another-" + self.key
        self.units[other] = {**unit, "sku": other, "unit": other, "name": "다른 표백제 5kg"}
        self.addCleanup(self.units.pop, other)

        async def inquire():
            client, _, events = self.seller_endpoint()
            async with client:
                async def ask(text, task=None):
                    msg = {"role": "ROLE_USER", "metadata": {"from": "household"}, "messageId": uuid4().hex,
                           "parts": [{"text": text}]}
                    if task:
                        msg["taskId"] = task
                    response = await self.send(client, msg)
                    self.assertEqual(self.artifacts(response), [{"kind": "no_checkout"}])
                    result = response["result"]["task"]
                    return result["id"], result["status"]["message"]["parts"][0]["text"]

                for text, reason in (
                    ("표백제 재고 있으면 결제서 주세요", "어느 상품"),
                    ("표백제 2kg 1,345원 미만이면 구매할게요", "판매 재고가 없습니다"),
                    ("표백제 2kg B등급이면 구매할게요", "판매 재고가 없습니다"),
                    ("표백제 2kg 6일 이상 남았으면 결제서 주세요", "판매 재고가 없습니다"),
                    ("표백제 2kg A등급이고 내일 배송되면 결제서 주세요", "확인할 수 없습니다"),
                    ("표백제 2kg A등급이고 향이 없으면 구매할게요", "대조할 수 없습니다"),
                    ("표백제 2kg 재고 2개 있으면 결제서 주세요", "1개 단위"),
                ):
                    with self.subTest(text=text):
                        _, reply = await ask(text)
                        self.assertIn(reason, reply)
                        self.assertNotIn("제안 ID", reply)
                _, reply = await ask("표백제 5kg 재고가 있으면 결제서 주세요")
                self.assertIn(other, reply)
                self.assertIn("등록된 만료 시각이 없습니다", reply)
                task, reply = await ask("표백제 2kg A등급 재고가 1,345원 이하이고 3일 이상 남으면 결제서 주세요")
                self.assertIn(self.key, reply)
                self.assertIn("남은 기한 최소 3일", reply)
                grant = self.db.execute("SELECT * FROM negotiation_grant WHERE task_id=%s", (task,)).fetchone()
                self.assertEqual(grant["inventory_unit"], fresh)
                self.assertEqual(grant["offer_conditions"]["max_price"], 1345)
                self.assertEqual(self.stock(), 2)
                self.assertFalse(events)
        asyncio.run(inquire())

    def test_forum_offer_retry_and_expiry(self):
        self.units[self.key].update(list_price=2000, grade="B")

        async def retry():
            client, _, events = self.seller_endpoint()
            async with client:
                msg = {"role": "ROLE_USER", "messageId": uuid4().hex, "metadata": {"from": "household"},
                       "parts": [{"text": f"구매제안 {self.key} B등급 1개"}]}
                original = (await self.send(client, msg))["result"]["task"]
                statement = original["status"]["message"]["parts"][0]["text"].splitlines()[-1]
                self.assertNotIn("포럼", statement)
                repeated = (await self.send(client, msg))["result"]["task"]
                self.assertEqual(original["id"], repeated["id"])
                self.assertEqual(repeated["status"]["message"]["parts"][0]["text"].splitlines()[-1], statement)
                rows = self.db.execute("UPDATE negotiation_grant SET expires_at=0 WHERE task_id=%s",
                                       (original["id"],)).rowcount
                self.assertEqual(rows, 1)
                confirm = {**msg, "taskId": original["id"], "messageId": uuid4().hex,
                           "parts": [{"text": "구매 확정"}]}
                result = await self.send(client, confirm)
                self.assertEqual(self.artifacts(result), [{"kind": "no_checkout"}])
                self.assertEqual(events, [])
                self.assertEqual(self.stock(), 1)
        asyncio.run(retry())

    def test_customer_receipt_expiry_cancel_and_racing_sessions(self):
        client, _, events = self.seller_endpoint()
        self.addCleanup(lambda: asyncio.run(client.aclose()))
        sku = self.key
        self.units[sku].update(name="쌀", grade="C")
        def talk(text, task=None, author="test-customer"):
            message = dict(role="ROLE_USER", messageId=uuid4().hex, metadata={"from": author}, parts=[{"text": text}])
            if task:
                message["taskId"] = task
            return asyncio.run(self.send(client, message))["result"]["task"]
        def form(name):
            quote = talk(f"구매제안 {sku} C등급 1개", author=name)
            task = quote["id"]
            self.assertEqual(self.artifacts({"result": talk("구매 확정", task, "other")}), [{"kind": "no_checkout"}])
            self.assertFalse(self.artifacts({"result": talk("살까요?", task, name)}))
            answer = talk("구매 확정", task, name)
            receipt = answer["artifacts"][0]["parts"][0]["data"]["receipt"]
            return dict(receipt=receipt, acceptable=[sku], line_items=[{"id":sku, "quantity":1}])
        def stage(task):
            return self.db.execute("SELECT stage FROM forum_offer_status WHERE task_id=%s", (task,)).fetchone()["stage"]
        def create(data):
            return asyncio.run(client.post("/"+BASE, json=data))

        expired = form("expires")
        task = expired["receipt"]["task"]
        self.db.execute("UPDATE negotiation_grant SET expires_at=0 WHERE task_id=%s", (task,))
        maintenance_pass(self.kit_args)
        self.assertEqual(stage(task), "receipt_expired")
        self.assertEqual(create(expired).status_code, 409)
        cancelled = form("cancel")
        task = cancelled["receipt"]["task"]
        self.assertEqual(self.artifacts({"result": talk("취소", task, "cancel")}), [{"kind": "no_checkout"}])
        self.assertEqual(stage(task), "cancelled")
        self.assertEqual(create(cancelled).status_code, 409)

        changed = form("changed")
        task = changed["receipt"]["task"]
        self.db.execute("UPDATE negotiation_grant SET offer_version=%s WHERE task_id=%s", (uuid4().hex, task))
        self.assertEqual(create(changed).status_code, 409)
        self.assertEqual(stage(task), "offer_changed")
        self.assertEqual(self.stock(), 1)

        first, other = form("one"), form("two")
        duplicate = talk(f"구매제안 {sku} C등급 1개", author="one")
        talk("구매 확정", duplicate["id"], "one")
        self.assertEqual(stage(duplicate["id"]), "receipt_limit")
        self.assertEqual(create({**first, "receipt":{**first["receipt"], "price":1}}).status_code, 409)
        self.assertEqual(create({**first, "acceptable":["other"]}).status_code, 409)
        self.units[sku]["grade"] = "B"
        self.assertEqual(create(first).status_code, 409)
        self.units[sku]["grade"] = "C"
        self.units[sku]["cost"] = 2000
        self.assertEqual(create(first).status_code, 409)
        self.units[sku]["cost"] = 1000
        self.assertEqual(self.stock(), 1)

        async def race():
            return await asyncio.gather(*(client.post("/"+BASE, json=data) for data in (first, other)))
        responses = asyncio.run(race())
        self.assertEqual(sorted(r.status_code for r in responses), [201,409])
        winner = next(r.json() for r in responses if r.status_code == 201)
        form_used = first if winner["task"] == first["receipt"]["task"] else other
        repeated = create(form_used)
        self.assertEqual(repeated.status_code, 200)
        self.assertEqual(repeated.json(), winner)
        self.assertEqual(stage(winner["task"]), "jwt_issued")
        self.assertEqual(self.stock(), 0)
        path = "/" + BASE + "/" + winner["id"]
        self.assertEqual(asyncio.run(client.get(path)).status_code, 401)
        self.assertEqual(asyncio.run(client.post(path+"/complete", json={"payment_data":{}})).status_code, 403)
        self.db.execute("UPDATE negotiation_grant SET expires_at=0 WHERE task_id=%s", (winner["task"],))
        maintenance_pass(self.kit_args)
        self.assertEqual(stage(winner["task"]), "jwt_expired")
        self.assertEqual(create(form_used).status_code, 409)
        self.assertEqual(self.stock(), 0)

    @unittest.skipUnless(os.getenv("R4_CUSTOMER_PY"), "set R4_CUSTOMER_PY for the official shopping tools")
    def test_official_talk_receipt_acp_and_buy(self):
        self.official_purchase()

    def official_purchase(self):
        client, _, events = self.seller_endpoint()
        self.addCleanup(lambda: asyncio.run(client.aclose()))
        unit = self.units[self.key]
        expiry = int(time.time()) + 4 * 86400
        unit.update(name="독도사랑 새청무 쌀 5kg", list_price=2000, grade="B", expires_at=expiry)
        visit = self.official_visit()
        visit.me, visit.base = {"name": "household", "token": "fixture"}, self.market_url
        visit.mind, visit.life, visit.key = Mock(), None, self.buyer_key
        visit.tasks, visit.done = {}, {"heard": 0, "bought": []}
        agent = self.kit_args["name"]
        shop = {"name": agent, "url": self.kit_args["shop_url"], "pubkey": self.wallet.address}
        visit.card, visit.beside = lambda _: {"url": shop["url"]}, lambda _: []
        visit.short_of = lambda _: None  # Credits-only test market.

        order_id = "order-" + self.key
        def settle(method, path, role, *, json):
            self.assertEqual((method, path, role), ("POST", "/api/settle", "shop"))
            for key in ("checkout_mandate", "payment_mandate"):
                envelope = json[key]
                self.assertTrue(market.maroo.verify(self.buyer_key.address, envelope["sig"], market.canon(envelope["mandate"])))
            token = json["checkout_jwt"]
            co = shop_jwt_payload(token, self.wallet.address)
            self.assertEqual((co["unit"], co["claim"], co["price"]), (self.key, "B", 1345))
            self.assertEqual(json["payment_mandate"]["mandate"]["payee"], shop["url"])
            self.assertEqual(json["checkout_mandate"]["mandate"]["checkout_jwt"], token)
            entry = dict(order=order_id, shop=shop["url"], amount=1345, item=self.key, sku=self.key, unit=self.key,
                         grade="B", checkout_hash=market.b64url(hashlib.sha256(token.encode()).digest()))
            self.ledger.append(dict(seq=len(self.ledger)+1, kind="settle", data=entry))
            return httpx.Response(200, json={"settled": True, "mandate_receipt": {**entry, "ledger":len(self.ledger)}})

        def market_api(request):
            path = request.url.path
            data = json.loads(request.content) if request.content else {}
            if request.url.host == "test-shop.invalid":
                if path == "/":
                    return httpx.Response(200, json=asyncio.run(self.send(client, data["params"]["message"])))
                if path.endswith("/complete"):
                    tampered = json.loads(request.content)
                    tampered["payment_data"]["payment_mandate"]["mandate"]["amount"] += 1
                    self.assertEqual(asyncio.run(client.post(path, json=tampered)).status_code, 403)
                    mixed = json.loads(request.content)
                    envelope = mixed["payment_data"]["payment_mandate"]
                    envelope["sig"] = base64.b64encode(self.wallet.sign(market.canon(envelope["mandate"]))).decode()
                    self.assertEqual(asyncio.run(client.post(path, json=mixed)).status_code, 403)
                response = asyncio.run(client.request(request.method, path, content=request.content))
                if path.endswith("/complete"):
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(asyncio.run(client.post(path, json=data)).json(), response.json())
                if path == "/acp/checkout_sessions":
                    self.assertEqual(response.status_code, 201, response.text)
                    self.assertEqual(self.stock(), 0)
                return httpx.Response(response.status_code, json=response.json())
            if path == "/api/shops":
                return httpx.Response(200, json={"shops": [shop]})
            self.assertEqual(path, "/api/orders")
            self.assertEqual(self.stock(), 1)
            self.assertEqual(data, {"sku": self.key, "budget": 1345})
            return httpx.Response(200, json={"order": order_id, "acceptable": [self.key], "mandates": {
                k: {"mandate": {"order": order_id, "kind": k}} for k in ("checkout", "payment")}})

        with TemporaryDirectory() as directory, httpx.Client(transport=httpx.MockTransport(market_api)) as visit.c:
            visit.d = Path(directory)
            def talk(text):
                return visit.talk({"agent": agent, "text": text})
            quote = talk(f"세탁세제는 없고 표백제만 있는 거 확인했심더. 독도사랑 새청무 쌀 5kg B등급은 "
                         f"남은 기한이 얼마나 됩니꺼? 기한 괜찮으면 ‘구매제안 {self.key} B등급 1개’로 결제서 부탁합니더.")
            self.assertIn("선택한 재고의 남은 기한", quote["agent_says"])
            self.assertIn("상품 만료", quote["agent_says"])
            quote = talk("기한이 3일 이상이고 가격이 1,400원 이하이면 결제서 주세요.")
            self.assertIn("남은 기한 최소 3일", quote["agent_says"])
            self.assertIn("상품가 1,400 credits 이하", quote["agent_says"])
            self.assertEqual(quote["data"], [{"kind": "no_checkout"}])
            first = talk("그 조건이면 결제서 주세요")["data"]
            self.assertIn("sig_seller", first[0]["receipt"])
            self.assertNotIn("checkout_jwt", first[0])
            self.assertEqual(talk("구매 확정")["data"], first)
            self.assertEqual(len(events), 1)
            self.assertEqual(self.stock(), 1)
            with patch.object(market.Market, "call", side_effect=settle) as api:
                self.assertEqual(visit.buy({"agent": agent})["paid"], 1345)
                api.assert_called_once()
            maintenance_pass(self.kit_args)
            maintenance_pass(self.kit_args)
            self.assertEqual(self.db.execute("SELECT count(*) AS n FROM confirmed_market_settlements WHERE order_id=%s",
                                             (order_id,)).fetchone()["n"], 1)
            self.assertEqual(self.db.execute("SELECT stage FROM forum_offer_status WHERE task_id=%s",
                                             (visit.tasks[agent],)).fetchone()["stage"], "settled")
            return order_id

    def test_market_offer_to_external_buyer_checkout_and_ledger(self):
        sku = "market-" + self.key
        unit = "unit-" + self.key
        self.units[unit] = dict(sku=sku, unit=unit, cost=1000, grade="A", expires_at=None)
        self.addCleanup(self.units.pop, unit)
        registry = dict(buyer=self.buyer, seller=self.wallet.address.lower(), market=os.environ["R4_MARKET_ID"],
                        chain=int(os.environ["R4_CHAIN_ID"]))
        def message(**kwargs):
            return buyer_checkout.make_message(lambda a: base64.b64encode(self.buyer_key.sign(canonical(a))).decode(),
                self.buyer, registry["seller"], registry["market"], registry["chain"], sku, **kwargs)

        async def purchase():
            client, _, _ = self.seller_endpoint()
            async with client:
                inquiry = message()
                unsigned = {**inquiry, "parts": [{"data": {**inquiry["parts"][0]["data"], "signature": ""}}]}
                self.assertEqual((await self.send(client, unsigned))["error"]["code"], -32001)
                reply = await self.send(client, inquiry)
                offer = self.artifacts(reply)[0]["offer"]
                self.assertEqual((offer["item"], offer["unit"], offer["price"]), (sku, unit, 1345))
                self.assertEqual(self.artifacts(await self.send(client, inquiry))[0]["offer"], offer)
                quote = dict(**registry, contextId=inquiry["contextId"], offer=offer)
                with self.assertRaises(ValueError):
                    message(quote=quote, max_price=1344)
                token = self.artifacts(await self.send(client, message(quote=quote, max_price=1345)))[0]["checkout_jwt"]
                self.assertEqual(self.artifacts(await self.send(client, message(quote=quote, max_price=1345)))[0]["checkout_jwt"], token)
                self.assertIn("error", await self.send(client, message()))
                return token

        token = asyncio.run(purchase())
        self.assertEqual(self.db.execute("SELECT stock,unit_cost FROM inventory WHERE sku=%s", (sku,)).fetchone(),
                         dict(stock=0,unit_cost=1000))
        digest = market.b64url(hashlib.sha256(token.encode()).digest())
        order = "order-" + self.key
        self.ledger.append(dict(seq=len(self.ledger)+1, kind="settle", data=dict(order=order, shop=self.kit_args["shop_url"],
                                amount=1345, item=sku, unit=unit, checkout_hash=digest)))
        maintenance_pass(self.kit_args)
        self.assertEqual(self.db.execute("SELECT direct_settled_order FROM negotiation_checkout WHERE inventory_unit=%s",
                                         (unit,)).fetchone()["direct_settled_order"], order)

    def test_buyer_cli_uses_registered_shop_and_validates_checkout(self):
        sku = "cli-" + self.key
        unit = "cli-unit-" + self.key
        self.units[unit] = dict(sku=sku, unit=unit, cost=1000, list_price=2000, grade="A", expires_at=None)
        self.addCleanup(self.units.pop, unit)
        seller_url = "https://shop.example"
        client, _, _ = self.seller_endpoint(seller_url)
        self.addCleanup(lambda: asyncio.run(client.aclose()))

        def transport(request):
            if str(request.url) == "https://market.example/api/shops":
                return httpx.Response(200, json={"shops": [{"pubkey": self.wallet.address, "url": seller_url}]})
            self.assertEqual(str(request.url), seller_url + "/")
            rpc = json.loads(request.content)
            return httpx.Response(200, json=asyncio.run(client.post("/", json=rpc)).json())

        with TemporaryDirectory() as directory:
            keyfile = Path(directory) / "buyer_wallet.key"
            keyfile.write_text(self.buyer_key.key_hex())
            args = SimpleNamespace(seller=self.wallet.address, market_id=os.environ["R4_MARKET_ID"], wallet=keyfile,
                                   chain=int(os.environ["R4_CHAIN_ID"]), item=sku, command="quote",
                                   max_price=None, market_url="https://market.example")
            net = SimpleNamespace(Client=lambda **kw: httpx.Client(transport=httpx.MockTransport(transport), **kw))
            with patch.object(buyer_checkout, "httpx", net):
                quote = buyer_checkout.run(args)
                args.command, args.max_price = "confirm", 1345
                with patch.object(sys, "stdin", io.StringIO(json.dumps(quote))):
                    jwt = buyer_checkout.run(args)["checkout_jwt"]
                self.assertEqual(shop_jwt_payload(jwt, self.wallet.address)["unit"], unit)

    def test_seller_endpoint_authorization(self):
        client, signer, events = self.seller_endpoint()
        tool_cap = signer.grant("tool", {"wallet": ["sign", "sign_jwt"], "identity": ["shop"]}, 30)
        for operation in (dict(op="sign_jwt", payload={}), dict(op="sign", obj=dict.fromkeys(market.RECEIPT_KEYS))):
            with self.assertRaises(PermissionError):
                signer.do(dict(operation, role="shop", cap=tool_cap))

        async def replay():
            async with client:
                anonymous = await self.send(client, dict(role="ROLE_USER", messageId="q", metadata={"from": self.buyer},
                                            parts=[{"text": "구매할게요"}]))
                self.assertEqual(self.artifacts(anonymous), [])
                self.assertIn("error", await self.send(client, self.signed("confirm", "m", self.offer, self.wallet)))
                confirmation = self.signed("confirm", "m", self.offer, self.buyer_key)
                self.assertIn("error", await self.send(client, {**confirmation, "messageId": "different"}))
                self.assertEqual(self.stock(), 1)
                first = self.artifacts(await self.send(client, confirmation))
                self.assertIn("checkout_jwt", first[0])
                self.assertIn("error", await self.send(client, confirmation))
                for ttl in (None, -1, 300000):
                    self.assertIn("error", await self.send(client, self.signed("confirm", "m", self.offer, self.buyer_key, proof_ttl=ttl)))
                self.assertEqual(self.artifacts(await self.send(client, self.signed("confirm", "m", self.offer, self.buyer_key))), first)
                self.assertEqual(len(events), 2)
                self.assertEqual(self.stock(), 0)
                old = self.signed("cancel", "old", {**self.offer, "version": "old"}, self.buyer_key)
                self.assertEqual(self.artifacts(await self.send(client, old)), [])
                with self.service() as service:
                    self.assertTrue(service.verify(first[0], self.offer, self.buyer))
                cancel = self.signed("cancel", "cancel", self.offer, self.buyer_key)
                for _ in range(2):
                    self.assertEqual(self.artifacts(await self.send(client, cancel)), [{"kind": "no_checkout"}])
                with self.service() as service:
                    self.assertFalse(service.verify(first[0], self.offer, self.buyer))
                self.assertEqual(self.artifacts(await self.send(client, confirmation)), [{"kind": "no_checkout"}])
        asyncio.run(replay())

    async def checkout_conversation(self, route, closing_intent):
        client, signer, _ = self.seller_endpoint()
        async with client:
            def command(intent, mid, offer=None):
                return self.signed(intent, mid, offer or self.offer, self.buyer_key, route=route)
            stale = await self.send(client, command("confirm", "old", {**self.offer, "version": "old"}))
            self.assertEqual(self.artifacts(stale), [{"kind": "no_checkout"}])
            denied = await self.send(client, self.signed("confirm", "bad", self.offer, self.wallet, route=route))
            self.assertIn("error", denied)
            with patch.object(signer, "do", wraps=signer.do) as sign:
                confirmations = await asyncio.gather(*(self.send(client, command("confirm", "purchase")) for _ in range(2)))
            self.assertEqual(sign.call_count, 1)
            first = confirmations[0]
            artifact, = self.artifacts(first)
            self.assertEqual(self.artifacts(confirmations[1]), [artifact])
            with self.service() as service:
                self.assertTrue(service.verify(artifact, self.offer, self.buyer))
            self.assertEqual(self.stock(), 0)
            replies = [first]
            for part in ({"text": "가격을 알려 주세요"}, {"text": "할인되나요?"}, {"data": {"intent": "bargain"}}):
                message = dict(role="ROLE_USER", messageId=uuid4().hex, parts=[part], metadata={"from": self.buyer})
                answer = await self.send(client, message)
                self.assertEqual(self.artifacts(answer), [])
                replies.append(answer)
            closed = await self.send(client, command(closing_intent, "close"))
            self.assertEqual(self.artifacts(closed), [{"kind": "no_checkout"}])
            with self.service() as service:
                self.assertFalse(service.verify(artifact, self.offer, self.buyer))
            self.assertEqual(self.artifacts(await self.send(client, command("confirm", "purchase"))), [{"kind": "no_checkout"}])
            return replies + [closed]

    def test_signed_receipt_and_product_change(self):
        replies = asyncio.run(self.checkout_conversation("receipt", "change_item"))
        self.assertIn("sig_seller", self.artifacts(replies[0])[0]["receipt"])

    def test_signed_jwt_and_cancellation(self):
        replies = asyncio.run(self.checkout_conversation("jwt", "cancel"))
        self.assertIn("checkout_jwt", self.artifacts(replies[0])[0])

    def test_two_buyers_confirm_last_unit_via_send_message(self):
        other = market.maroo.Wallet.generate()
        task = uuid4().hex
        offer = {**self.offer, "taskId": task, "version": task}
        self.db.execute("""INSERT INTO negotiation_grant
            (trade_id,buyer,context_id,task_id,sku,quantity,unit_price,expires_at,inventory_unit)
            VALUES (%s,%s,%s,%s,%s,1,5000,%s,%s)""",
            (task, other.address.lower(), task, task, self.key, self.expiry, self.key))
        client, signer, _ = self.seller_endpoint()
        async def compete():
            async with client:
                return await asyncio.gather(
                    self.send(client, self.signed("confirm", "first", self.offer, self.buyer_key)),
                    self.send(client, self.signed("confirm", "second", offer, other, buyer=other.address.lower())))
        with patch.object(signer, "do", wraps=signer.do) as sign:
            results = asyncio.run(compete())
        self.assertEqual(sign.call_count, 1)
        outcomes = [self.artifacts(result) for result in results]
        self.assertEqual(sum(len(a) == 1 and "checkout_jwt" in a[0] for a in outcomes), 1)
        self.assertIn([{"kind": "no_checkout"}], outcomes)
        self.assertEqual(self.stock(), 0)
        self.assertEqual(self.db.execute("SELECT count(*) AS n FROM negotiation_checkout WHERE inventory_unit=%s",
                                         (self.key,)).fetchone()["n"], 1)

    def official_visit(self):
        source = Path(os.environ["R4_CUSTOMER_PY"])
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),
                         "d67382842d034b17364521de0f8057ab4db2f82aa962568499a06738e3c196ad")
        with patch.dict(sys.modules, {k: Mock() for k in ("persona_mind", "persona_world", "react")}), patch.object(sys, "path", sys.path.copy()):
            return object.__new__(runpy.run_path(str(source))["Visit"])

    def check_official_customer_cache(self, route, intent):
        responses = asyncio.run(self.checkout_conversation(route, intent))
        agent = "test-shop"
        visit = self.official_visit()
        visit.me, visit.tasks, visit.done = {"name": "customer", "token": "test"}, {}, {"heard": 0}
        visit.base, visit.mind = "http://market.invalid", Mock()
        visit.card, visit.beside = lambda _: {"url": "http://shop.invalid"}, lambda _: []
        visit.c = Mock()
        visit.c.post.side_effect = [httpx.Response(200, json=reply) for reply in responses]
        visit.c.get.return_value = httpx.Response(200, json={"shops": [{"name": agent}]})
        visit.settle = Mock(side_effect=AssertionError("obsolete checkout reached settlement"))
        with TemporaryDirectory() as directory:
            visit.d = Path(directory)
            for index, reply in enumerate(responses):
                visit.talk({"agent": agent, "text": "대화"})
                expected = responses[0] if index < len(responses)-1 else reply
                self.assertEqual(visit.last_data, (agent, self.artifacts(expected)))
            self.assertIn("buy needs", visit.buy({"agent": agent}))
            visit.c.get.assert_called_once()
            visit.settle.assert_not_called()

    @unittest.skipUnless(os.getenv("R4_CUSTOMER_PY"), "set R4_CUSTOMER_PY to the pinned official customer.py")
    def test_official_cached_jwt_after_cancel(self):
        self.check_official_customer_cache("jwt", "cancel")

    @unittest.skipUnless(os.getenv("R4_CUSTOMER_PY"), "set R4_CUSTOMER_PY to the pinned official customer.py")
    def test_official_cached_receipt_after_change(self):
        self.check_official_customer_cache("receipt", "change_item")

    def test_send_message_and_ledger_boundaries(self):
        subprocess.run(["node", "test/recovery/negotiation-ledger.mjs"], check=True, text=True,
            input=json.dumps(dict(offer=self.offer, buyer=self.buyer, kit=self.kit_args)))


if __name__ == "__main__":
    unittest.main()

"""Private stdin bridge between the seller and its PostgreSQL grant / kit wallet."""
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from uuid import uuid4

from psycopg.types.json import Jsonb

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT.parents[2] / "scripts" / "round4")]

import httpx
import market_kit as market
from forge_runner import Kit
from checkout_policy import sign_checkout, validate_checkout
from market_inventory import opening_price, release_stock, unit_terms
from purchase_conditions import expiry_limit, matches_unit
from negotiation import Product, canonical, decision


def shop_jwt_payload(token, seller):
    """Require the official kit header and verify with the configured shop wallet."""
    if not isinstance(token, str):
        return None
    header, separator, _ = token.partition(".")
    if not separator or header != market.b64url(market.canon({"alg": "EIP191", "typ": "JWT"})):
        return None
    payload = market.jwt_payload(token, seller)
    if not isinstance(payload, dict) or type(payload.get("price")) is not int:
        return None
    if "exp" in payload and (type(payload["exp"]) is not int or payload["exp"] <= time.time()):
        return None
    return payload


def session_matches(session, receipt, seller, public, unit):
    payload = shop_jwt_payload(session.get("checkout_jwt"), seller)
    expected = dict(id=session["id"], unit=unit, currency="credits", shop_url=public,
                    **{k: receipt[k] for k in market.RECEIPT_KEYS})
    return bool(payload and all(payload.get(k) == v for k, v in expected.items()))


class CheckoutService:
    def __init__(self, conn, context, kit):
        self.conn, self.context, self.kit = conn, context, kit
        self.seller = market.maroo.normalize_address(os.environ["R4_SELLER_ADDRESS"])
        if not self.seller or self.seller != market.maroo.normalize_address(kit.address("shop")):
            raise ValueError("Shop identity does not match the inventory database")

    def grant(self, offer, buyer, *, lock=False):
        row = self.conn.execute("""
            SELECT *, COALESCE(offer_version,trade_id) AS version FROM public.negotiation_grant
            WHERE COALESCE(offer_version,trade_id)=%s AND context_id=%s AND task_id=%s AND buyer=%s AND revoked_at IS NULL
        """ + (" FOR UPDATE" if lock else ""), (offer["version"], self.context, offer["taskId"], buyer)).fetchone()
        if (row and row["quantity"] == 1 and row["sku"] == offer["item"] and row["unit_price"] == offer["price"]
                and row["expires_at"] * 1000 == offer["expiresAt"] and row["expires_at"] > time.time()
                and row["inventory_unit"] and row["inventory_unit"] == offer.get("unit")):
            return row
        return None

    def market_unit(self, grant, required_grade=None):
        return self.check_market_unit(grant, required_grade)[0]

    def check_market_unit(self, grant, required_grade=None):
        """Read only the registered shop's stock, using its host-supplied market credentials."""
        if not isinstance(self.kit.market, str) or not self.kit.market:
            return None, "stock_unavailable"
        try:
            response = httpx.get(self.kit.market.rstrip("/") + "/api/inventory",
                                 headers={"Authorization": "Bearer " + self.kit.token("shop")}, timeout=3)
            response.raise_for_status()
            inventory = response.json()
            if "wallet" in inventory and market.maroo.normalize_address(inventory["wallet"]) != self.seller:
                return None, "stock_unavailable"
            units = inventory["units"]
        except (httpx.HTTPError, ValueError, KeyError, TypeError, PermissionError):
            return None, "stock_unavailable"
        if not isinstance(units, list):
            return None, "stock_unavailable"
        for unit in units:
            if not isinstance(unit, dict) or unit.get("unit") != grant["inventory_unit"]:
                continue
            if (unit.get("sku") == grant["sku"] and unit.get("grade") in ("A", "B", "C")
                    and (required_grade is None or (
                        unit["grade"] == required_grade and unit_terms(unit, grant["sku"], time.time())
                        and (opening_price(unit) == grant["unit_price"] or grant["counter_count"] or grant["price_agreed"])))
                    and type(unit.get("cost")) is int and unit["cost"] >= 0 and self.unit_available(unit)
                    and matches_unit(unit, grant["unit_price"], grant.get("offer_conditions"), time.time())):
                return unit, None
        return None, "stock_changed"

    @staticmethod
    def unit_available(unit):
        expiry = unit.get("expires_at")
        return "expires_at" in unit and (expiry is None or (type(expiry) in (int, float) and expiry > time.time()))

    def fingerprint(self, row):
        # Same authorization payload and digest as Negotiator.handle / PostgresStore.reserve.
        data = {k: row[k] for k in ("buyer", "expires_at", "trade_id", "task_id", "context_id", "sku", "quantity", "unit_price")}
        data.update(protocol="r4-negotiation/1", action="reserve", round=4, market=os.environ["R4_MARKET_ID"],
                    chain_id=int(os.environ["R4_CHAIN_ID"]), seller=self.seller.lower())
        return hashlib.sha256(canonical(data)).hexdigest()

    def valid_signature(self, artifact, grant, route):
        terms = dict(shop=self.kit.name, item=grant["sku"], price=grant["unit_price"], task=grant["task_id"])
        if route == "receipt":
            receipt = artifact.get("receipt")
            return (isinstance(receipt, dict) and all(receipt.get(k) == v for k, v in terms.items())
                    and market.verify_seller(self.seller, receipt))
        payload = shop_jwt_payload(artifact.get("checkout_jwt"), self.seller)
        terms.update(currency="credits", unit=grant["inventory_unit"], shop_url=self.kit.shop_url,
                     buyer=grant["buyer"], grant=grant["trade_id"], version=grant["version"])
        return (isinstance(payload, dict) and type(payload.get("exp")) is int and payload["exp"] <= grant["expires_at"]
                and all(payload.get(k) == v for k, v in terms.items()))

    @staticmethod
    def same_grant(saved, grant):
        return (saved["offer_version"] == grant["version"]
                and all(saved[k] == grant[k] for k in ("task_id", "context_id", "buyer", "inventory_unit", "expires_at")))

    def receipt_binding(self, grant):
        # The official Receipt only signs shop, task, item and price. Pin all other approved terms locally.
        terms = {k: grant[k] for k in ("trade_id", "task_id", "buyer", "context_id", "offer_version",
                 "inventory_unit", "sku", "quantity", "unit_price", "offer_unit_cost", "expires_at", "offer_conditions")}
        terms.update(seller=self.seller, market=os.environ["R4_MARKET_ID"], chain=int(os.environ["R4_CHAIN_ID"]))
        return hashlib.sha256(canonical(terms)).hexdigest()

    def customer_receipt(self, offer, buyer, message_id, grade, approved_binding):
        """Store approved terms. Only ACP creation may claim a market unit."""
        self.issue_failure = "offer_inactive"
        with self.conn.transaction():
            self.conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 2))", (buyer,))
            grant = self.grant(offer, buyer, lock=True)
            if not grant or not buyer.startswith("talk:") or grant["context_id"] != f"talk:{grade}":
                return None
            if (self.receipt_binding(grant) != approved_binding
                    or grant["customer_receipt"] and grant["receipt_binding"] != approved_binding):
                self.issue_failure = "offer_changed"
                return None
            if self.conn.execute("SELECT 1 FROM negotiation_checkout WHERE trade_id=%s", (grant["trade_id"],)).fetchone():
                return None
            if not grant["customer_receipt"]:
                active = self.conn.execute("""SELECT count(*) AS total, bool_or(g.inventory_unit=%s) AS duplicate
                    FROM negotiation_grant g WHERE g.buyer=%s AND g.revoked_at IS NULL
                    AND g.customer_receipt IS NOT NULL AND g.expires_at > extract(epoch FROM clock_timestamp())
                    AND NOT EXISTS (SELECT 1 FROM confirmed_market_settlements s WHERE s.trade_id=g.trade_id)""",
                    (grant["inventory_unit"], buyer)).fetchone()
                if active["duplicate"] or active["total"] >= 3:
                    self.issue_failure = "receipt_limit"
                    return None
            unit, failure = self.check_market_unit(grant, grade)
            if (failure or unit["cost"] != grant["offer_unit_cost"] or not self.conn.execute(
                    "SELECT 1 FROM available_market_units WHERE unit=%s AND sku=%s",
                    (grant["inventory_unit"], grant["sku"])).fetchone()):
                self.issue_failure = failure or "stock_changed"
                return None
            try:
                validate_checkout(dict(unit=unit["unit"], item=grant["sku"], currency="credits", price=grant["unit_price"]),
                                  unit, "agent", market.maroo.MARKET_FEE_BPS, market.maroo.NETWORK_FEE_CREDITS // 2)
            except ValueError:
                self.issue_failure = "stock_changed"
                return None
            receipt = grant["customer_receipt"]
            if not receipt:
                terms = dict(shop=self.kit.name, item=grant["sku"], price=grant["unit_price"], task=grant["task_id"])
                receipt = dict(terms, sig_seller=self.kit.sign(terms, "shop"))
            artifact = {"receipt": receipt}
            if time.time() >= grant["expires_at"] or not self.valid_signature(artifact, grant, "receipt"):
                return None
            if not grant["customer_receipt"]:
                self.conn.execute("""UPDATE negotiation_grant SET customer_receipt=%s,receipt_message_id=%s,receipt_binding=%s,
                    forum_stage='receipt_ready',forum_stage_at=clock_timestamp() WHERE trade_id=%s""",
                    (Jsonb(receipt), message_id, approved_binding, grant["trade_id"]))
            return artifact

    def customer_session(self, grant, unit, payload, fees):
        receipt = grant["customer_receipt"]
        payload.update(id="cs_" + uuid4().hex, claim=grant["context_id"].split(":")[1])
        token = sign_checkout(self.kit, payload, unit, "agent", *fees)
        session = dict(id=payload["id"], status="ready_for_payment", task=grant["task_id"],
                       unit=unit["unit"], line_items=[dict(id=grant["sku"], quantity=1)],
                       totals=[dict(type="total", amount=grant["unit_price"])],
                       capabilities={"payment_methods": ["ap2-mandate"]},
                       fulfillment=dict(unit=unit["unit"], claim=payload["claim"]), checkout_jwt=token)
        if (not session_matches(session, receipt, self.seller, self.kit.shop_url, unit["unit"])
                or shop_jwt_payload(token, self.seller) != payload):
            raise ValueError("invalid signed checkout")
        return session

    def issue(self, offer, buyer, message_id, route, *, required_grade=None):
        from psycopg.errors import UniqueViolation

        self.issue_failure = "issue_failed"
        if not message_id.strip() or route not in ("jwt", "receipt"):
            return None
        try:
            with self.conn.transaction():
                grant = self.grant(offer, buyer, lock=True)
                if not grant:
                    self.issue_failure = "offer_inactive"
                    return None
                customer = buyer.startswith("talk:")
                if customer and (route != "receipt" or not grant["customer_receipt"]
                                 or grant["context_id"] != f"talk:{required_grade}"
                                 or grant["receipt_binding"] != self.receipt_binding(grant)
                                 or message_id != grant["receipt_message_id"]):
                    self.issue_failure = "offer_changed"
                    return None
                saved = self.conn.execute("SELECT * FROM public.negotiation_checkout WHERE trade_id=%s FOR UPDATE",
                                          (grant["trade_id"],)).fetchone()
                if saved:
                    if (saved["direct_settled_seq"] is None and self.same_grant(saved, grant) and saved["message_id"] == message_id and saved["route"] == route
                            and self.valid_signature(saved["artifact"], grant, route) and self.market_unit(grant, required_grade)
                            and time.time() < grant["expires_at"]):
                        return saved["artifact"]
                    return None
                product = self.conn.execute("""SELECT unit_cost, stock, ask_unit_price, market_stock FROM public.inventory
                    WHERE sku=%s FOR UPDATE""", (grant["sku"],)).fetchone()
                digest = self.fingerprint(grant)
                reserved = grant["fingerprint"] is not None
                if not product:
                    self.issue_failure = "stock_changed"
                    return None
                if reserved and grant["fingerprint"] != digest:
                    return None
                if not reserved and product["market_stock"] is not None and not self.conn.execute(
                        "SELECT 1 FROM public.available_market_units WHERE unit=%s AND sku=%s",
                        (grant["inventory_unit"], grant["sku"])).fetchone():
                    self.issue_failure = "stock_changed"
                    return None
                # A previously reserved unit is available to its own grant only.
                stock = Product(product["unit_cost"], product["stock"] + int(reserved), product["ask_unit_price"])
                # Negotiated quotes use the exact unit cost and fee rounding checked below.
                negotiated = grant["counter_count"] or grant["price_agreed"]
                if stock.stock < 1 or (not negotiated and decision(stock, 1, grant["unit_price"], "agent")["data"]["code"] != "review"):
                    self.issue_failure = "stock_changed"
                    return None
                unit, failure = self.check_market_unit(grant, required_grade)
                if failure:
                    self.issue_failure = failure
                    return None
                if time.time() >= grant["expires_at"]:
                    self.issue_failure = "offer_inactive"
                    return None
                if grant["offer_unit_cost"] is not None and unit["cost"] != grant["offer_unit_cost"]:
                    self.issue_failure = "stock_changed"
                    return None
                terms = dict(shop=self.kit.name, item=unit["sku"], price=grant["unit_price"], task=grant["task_id"])
                expires = grant["expires_at"]
                if unit["expires_at"] is not None:
                    expires = int(min(expires, expiry_limit(unit["expires_at"], grant.get("offer_conditions"))))
                payload = dict(terms, unit=unit["unit"], currency="credits", buyer=buyer, grant=grant["trade_id"],
                               version=grant["version"], exp=expires, shop_url=self.kit.shop_url, id=grant["trade_id"], iat=int(time.time()))
                if required_grade is not None:
                    payload["claim"] = required_grade
                fees = (market.maroo.MARKET_FEE_BPS, market.maroo.NETWORK_FEE_CREDITS // 2)
                try:
                    validate_checkout(payload, unit, "agent", *fees)
                except ValueError:
                    return None
                session = None
                if customer:
                    artifact = {"receipt": grant["customer_receipt"]}
                    session = self.customer_session(grant, unit, payload, fees)
                elif route == "jwt":
                    artifact = {"checkout_jwt": sign_checkout(self.kit, payload, unit, "agent", *fees)}
                else:
                    artifact = {"receipt": dict(terms, sig_seller=self.kit.sign(terms, "shop"))}
                if not self.valid_signature(artifact, grant, route):
                    return None
                if not self.unit_available(unit):
                    self.issue_failure = "stock_changed"
                    return None
                if time.time() >= grant["expires_at"]:
                    self.issue_failure = "offer_inactive"
                    return None
                self.conn.execute("""INSERT INTO public.negotiation_checkout
                    (trade_id, buyer, context_id, task_id, message_id, inventory_unit, offer_version, expires_at, route, artifact, acp_session)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (grant["trade_id"], buyer, self.context, grant["task_id"], message_id, unit["unit"], grant["version"],
                     grant["expires_at"], route, Jsonb(artifact), Jsonb(session) if session else None))
                if customer:
                    self.conn.execute("""UPDATE public.negotiation_grant SET forum_stage='jwt_issued',
                        forum_stage_at=clock_timestamp() WHERE trade_id=%s""", (grant["trade_id"],))
                if not reserved:
                    self.conn.execute("UPDATE public.inventory SET stock=stock-1 WHERE sku=%s", (unit["sku"],))
                    self.conn.execute("UPDATE public.negotiation_grant SET fingerprint=%s WHERE trade_id=%s",
                                      (digest, grant["trade_id"]))
                return artifact
        except UniqueViolation:
            return None

    def verify(self, artifact, offer, buyer, session_id=None):
        with self.conn.transaction():
            grant = self.grant(offer, buyer, lock=True)
            if not grant:
                return False
            saved = self.conn.execute("SELECT * FROM public.negotiation_checkout WHERE trade_id=%s FOR UPDATE",
                                      (grant["trade_id"],)).fetchone()
            if not saved or saved["direct_settled_seq"] is not None or not self.same_grant(saved, grant):
                return False
            if not self.valid_signature(saved["artifact"], grant, saved["route"]):
                return False
            if session_id is None:
                if saved["artifact"] != artifact:
                    return False
                # Existing JWTs may have a later exp than the physical unit. Also fail closed
                # when the market no longer lists a sold unit, before the ledger poll catches up.
                return saved["route"] != "jwt" or self.market_unit(grant) is not None
            session = saved["acp_session"]
            if (saved["route"] != "receipt" or not session or session.get("id") != session_id
                    or session["status"] != "ready_for_payment" or session["checkout_jwt"] != artifact.get("checkout_jwt")):
                return False
            receipt = saved["artifact"]["receipt"]
            return session_matches(session, receipt, self.seller, self.kit.shop_url, grant["inventory_unit"])

    def revoke(self, task, buyer, version, *, replacement=False):
        if not isinstance(version, str) or not version.strip():
            return False
        with self.conn.transaction():
            grant = self.conn.execute("""UPDATE public.negotiation_grant SET revoked_at=clock_timestamp()
                WHERE context_id=%s AND task_id=%s AND buyer=%s AND revoked_at IS NULL
                AND COALESCE(offer_version,trade_id)=%s
                RETURNING trade_id, fingerprint, sku, quantity""", (self.context, task, buyer, version)).fetchone()
            if grant and buyer.startswith(("forum:", "talk:")):
                self.conn.execute("""UPDATE public.negotiation_grant g SET forum_stage=%s, forum_stage_at=clock_timestamp()
                    WHERE trade_id=%s AND NOT EXISTS (SELECT 1 FROM public.negotiation_checkout c WHERE c.trade_id=g.trade_id)""",
                                  ("offer_changed" if replacement else "cancelled", grant["trade_id"]))
            if grant and grant["fingerprint"] and not self.conn.execute(
                    "SELECT 1 FROM public.negotiation_checkout WHERE trade_id=%s", (grant["trade_id"],)).fetchone():
                self.conn.execute("UPDATE public.negotiation_grant SET fingerprint=NULL WHERE trade_id=%s", (grant["trade_id"],))
                release_stock(self.conn, grant["sku"], grant["quantity"])
            # A retry of a committed cancellation must still clear that checkout's cache.
            return bool(grant or self.conn.execute("""SELECT 1 FROM public.negotiation_grant
                WHERE context_id=%s AND task_id=%s AND buyer=%s AND COALESCE(offer_version,trade_id)=%s
                AND revoked_at IS NOT NULL""", (self.context, task, buyer, version)).fetchone())


def main():
    import psycopg
    from psycopg.rows import dict_row
    req = json.load(sys.stdin)
    kit = Kit(req["kit"], {}, False)
    with psycopg.connect(os.environ["R4_PG_DSN"], row_factory=dict_row, autocommit=True) as conn:
        service = CheckoutService(conn, req["contextId"], kit)
        methods = {"issue": service.issue, "verify": service.verify, "revoke": service.revoke}
        result = methods[req["method"]](*req["args"])
    json.dump(result, sys.stdout)


if __name__ == "__main__":
    main()

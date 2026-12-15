"""ACP for signed agents and official customers holding a shop-issued receipt."""
import asyncio
import hashlib
import json
import os
import time

import httpx
import psycopg
from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from starlette.responses import JSONResponse

from checkout_service import CheckoutService, Kit, market, session_matches
from negotiation import ADDRESS, recovered_signer, verified

KitAcpShop = market.AcpShop
BASE = "acp/checkout_sessions"


def request_proof(method, path, body, seller, buyer, expires):
    return dict(protocol="r4-acp/1", market=os.environ["R4_MARKET_ID"], chain=int(os.environ["R4_CHAIN_ID"]),
                seller=seller.lower(), buyer=buyer, method=method, path="/" + path,
                body_sha256=hashlib.sha256(body).hexdigest(), expires=expires)


def authorized_buyer(req, path, body, seller):
    buyer = req.headers.get("x-r4-buyer", "")
    expiry = req.headers.get("x-r4-expires", "")
    if not ADDRESS.fullmatch(buyer) or not (expiry.isascii() and expiry.isdigit() and len(expiry) <= 12):
        return None
    now = time.time()
    expires = int(expiry)
    if not now < expires <= now + 120:
        return None
    proof = request_proof(req.method, path, body, seller, buyer, expires)
    return buyer if verified(proof, req.headers.get("x-r4-signature"), buyer) else None


def conflict():
    return JSONResponse({"error": "checkout unavailable"}, status_code=409)


def session_response(session, status=200):
    result = dict(session)
    result.pop("mandate_digest", None)
    if result["status"] != "ready_for_payment":
        result.pop("checkout_jwt", None)
    return JSONResponse(result, status_code=status)


async def save(conn, trade, session):
    await conn.execute("UPDATE public.negotiation_checkout SET acp_session=%s WHERE trade_id=%s",
                       (Jsonb(session), trade))


async def lock_checkout(conn, buyer, receipt, sid):
    selector = "c.artifact = %s" if sid is None else "c.acp_session->>'id' = %s"
    value = Jsonb({"receipt": receipt}) if sid is None else sid
    cursor = await conn.execute("""
        SELECT c.trade_id, c.buyer, c.artifact, c.inventory_unit, c.acp_session, g.expires_at
        FROM public.negotiation_checkout c JOIN public.negotiation_grant g USING (trade_id)
        WHERE c.buyer=%s AND c.route='receipt' AND g.revoked_at IS NULL AND g.quantity=1
          AND NOT EXISTS (SELECT 1 FROM confirmed_market_settlements s WHERE s.trade_id=c.trade_id
                          AND c.acp_session->>'status' NOT IN ('completed','settled_receipt_pending'))
          AND c.offer_version=COALESCE(g.offer_version,g.trade_id)
          AND (c.task_id,c.buyer,c.context_id,c.inventory_unit,c.expires_at)
            = (g.task_id,g.buyer,g.context_id,g.inventory_unit,g.expires_at)
          AND c.artifact->'receipt'->>'item'=g.sku
          AND c.artifact->'receipt'->'price'=to_jsonb(g.unit_price)
          AND """ + selector + " FOR UPDATE OF g,c", (buyer, value))
    row = await cursor.fetchone()
    return row if row and row["expires_at"] > time.time() else None


def valid_payment(pay, buyer, token):
    if not isinstance(pay, dict) or not isinstance(pay.get("order"), str) or not pay["order"]:
        return False
    for name in ("checkout_mandate", "payment_mandate"):
        envelope = pay.get(name)
        mandate = envelope.get("mandate") if isinstance(envelope, dict) else None
        if (not isinstance(mandate, dict) or mandate.get("order") != pay["order"]
                or not verified(mandate, envelope.get("sig"), buyer)):
            return False
    return pay["checkout_mandate"]["mandate"].get("checkout_jwt") == token


def mandate_digest(pay):
    mandates = {k: pay[k] for k in ("checkout_mandate", "payment_mandate")}
    return hashlib.sha256(market.canon(mandates)).hexdigest()


def customer_payment(pay, session, public):
    """Verify both mandates against this JWT. The market authenticates the order owner."""
    if not isinstance(pay, dict):
        return False
    for key in ("checkout_mandate", "payment_mandate"):
        envelope = pay.get(key)
        if not isinstance(envelope, dict) or not isinstance(envelope.get("mandate"), dict):
            return False
    checkout = pay["checkout_mandate"]["mandate"]
    payment = pay["payment_mandate"]["mandate"]
    token = session["checkout_jwt"]
    digest = market.b64url(hashlib.sha256(token.encode()).digest())
    if (checkout.get("vct") != "mandate.checkout.1" or payment.get("vct") != "mandate.payment.1"
            or checkout.get("checkout_hash") != digest or payment.get("checkout_hash") != digest
            or payment.get("payee") != public or payment.get("currency") != "credits"
            or type(payment.get("amount")) is not int or payment["amount"] != session["totals"][0]["amount"]
            or not checkout.get("open_mandate") or not payment.get("open_mandate")):
        return False
    signer = recovered_signer(checkout, pay["checkout_mandate"].get("sig"))
    return bool(signer and valid_payment(pay, signer, token))


def redeem_receipt(ctx, receipt):
    """Lock the approved grant through JWT creation, stock decrement and session commit."""
    signer = ctx["signer"]
    with psycopg.connect(os.environ["R4_PG_DSN"], row_factory=dict_row) as db:
        grant = db.execute("""SELECT * FROM negotiation_grant WHERE task_id=%s AND buyer LIKE 'talk:%%'
            AND customer_receipt=%s AND revoked_at IS NULL AND expires_at>extract(epoch FROM clock_timestamp())
            FOR UPDATE""", (receipt["task"], Jsonb(receipt))).fetchone()
        if not grant:
            return conflict()
        existing = db.execute("SELECT acp_session FROM negotiation_checkout WHERE trade_id=%s",
                              (grant["trade_id"],)).fetchone()
        offer = dict(taskId=grant["task_id"], version=grant["offer_version"], item=grant["sku"],
                     price=grant["unit_price"], unit=grant["inventory_unit"], expiresAt=grant["expires_at"]*1000)
        grade = grant["context_id"].split(":")[1]
        cap = signer.checkout_grant()
        try:
            kit = Kit({**ctx, "signer": signer.url, "cap": cap}, {}, False)
            service = CheckoutService(db, grant["context_id"], kit)
            result = service.issue(offer, grant["buyer"], grant["receipt_message_id"], "receipt", required_grade=grade)
        finally:
            signer.revoke(cap)
        if not result:
            if not existing:
                db.execute("""UPDATE negotiation_grant SET forum_stage=%s,forum_stage_at=clock_timestamp()
                    WHERE trade_id=%s""", (service.issue_failure, grant["trade_id"]))
            return conflict()
        session = (existing or db.execute("SELECT acp_session FROM negotiation_checkout WHERE trade_id=%s",
                                         (grant["trade_id"],)).fetchone())["acp_session"]
        if (not session or session["status"] != "ready_for_payment"
                or not session_matches(session, receipt, service.seller, kit.shop_url, grant["inventory_unit"])):
            return conflict()
        return session_response(session, 200 if existing else 201)


class GrantCheckedAcpShop(KitAcpShop):
    def __init__(self, key, market, md=None, *, customer_ctx=None):
        super().__init__(key, market, md)
        self.customer_ctx = customer_ctx

    def card(self, public):
        card = super().card(public)
        card["authentication"] = {"protocol": "r4-acp/1", "headers": ["X-R4-Buyer", "X-R4-Expires", "X-R4-Signature"]}
        if self.customer_ctx:
            card["authentication"]["customer"] = "signed shop receipt for creation, AP2 mandates for completion"
        return card

    async def handle(self, req, path, body, public):
        if path == ".well-known/acp.json":
            return await super().handle(req, path, body, public)
        parts = path.split("/")
        if (parts[:2] != BASE.split("/") or len(parts) not in (2, 3, 4)
                or len(parts) == 4 and parts[3] not in ("complete", "cancel")):
            return JSONResponse({"error": "unknown ACP path"}, status_code=404)
        if req.method != ("GET" if len(parts) == 3 else "POST"):
            return JSONResponse({"error": "method not allowed"}, status_code=405)
        buyer = authorized_buyer(req, path, body, self.pub)
        customer = buyer is None
        if customer and (not self.customer_ctx or len(parts) == 3 or len(parts) == 4 and parts[3] != "complete"
                         or any(name in req.headers for name in ("x-r4-buyer", "x-r4-expires", "x-r4-signature"))):
            return JSONResponse({"error": "buyer signature required"}, status_code=401)
        try:
            data = json.loads(body or b"{}")
        except (ValueError, UnicodeError):
            data = None
        if not isinstance(data, dict):
            return JSONResponse({"error": "expected a JSON object"}, status_code=400)
        sid = parts[2] if len(parts) >= 3 else None
        receipt = data.get("receipt")
        if customer and sid is None:
            if not isinstance(receipt, dict) or not str(receipt.get("task", "")).startswith("talk-"):
                return JSONResponse({"error": "buyer signature required"}, status_code=401)
            if (not isinstance(receipt.get("task"), str) or type(receipt.get("price")) is not int
                    or not market.verify_seller(self.pub, receipt)
                    or data.get("line_items") != [{"id": receipt.get("item"), "quantity": 1}]
                    or type(data["line_items"][0]["quantity"]) is not int
                    or data.get("acceptable") != [receipt.get("item")]):
                return conflict()
            try:
                return await asyncio.to_thread(redeem_receipt, self.customer_ctx, receipt)
            except (psycopg.Error, OSError, ValueError, httpx.HTTPError):
                return JSONResponse({"error": "checkout temporarily unavailable"}, status_code=503)
        if sid is None and (not isinstance(receipt, dict) or not market.verify_seller(self.pub, receipt)):
            return conflict()

        async with await AsyncConnection.connect(os.environ["R4_PG_DSN"], row_factory=dict_row,
                                                 autocommit=True) as conn:
            async with conn.transaction():
                if customer:
                    cursor = await conn.execute("""SELECT buyer FROM negotiation_checkout
                        WHERE acp_session->>'id'=%s AND buyer LIKE 'talk:%%'""", (sid,))
                    owner = await cursor.fetchone()
                    if not owner:
                        return conflict()
                    buyer = owner["buyer"]
                row = await lock_checkout(conn, buyer, receipt, sid)
                if not row or not market.verify_seller(self.pub, row["artifact"]["receipt"]):
                    return conflict()
                session = row["acp_session"]
                if session and session.get("id") and not session_matches(
                        session, row["artifact"]["receipt"], self.pub, public, row["inventory_unit"]):
                    return conflict()
                if sid is None:
                    return await self.create_session(conn, row, data, public)
                if len(parts) == 3:
                    return session_response(session)
                if parts[3] == "cancel":
                    if session["status"] not in ("ready_for_payment", "canceled"):
                        return conflict()
                    session["status"] = "canceled"
                    await save(conn, row["trade_id"], session)
                    return session_response(session)
                pay = data.get("payment_data")
                if customer and not customer_payment(pay, session, public):
                    return JSONResponse({"error": "invalid buyer mandates"}, status_code=403)
                if session["status"] == "settled_receipt_pending":
                    if (not customer and not valid_payment(pay, buyer, session["checkout_jwt"])
                            or pay["order"] != session.get("settlement_order")
                            or customer and session.get("mandate_digest") != mandate_digest(pay)):
                        return conflict()
                    return session_response(session, 202)
                if session["status"] == "completed":
                    if customer and (session.get("settlement_order") != pay["order"]
                                     or session.get("mandate_digest") != mandate_digest(pay)):
                        return conflict()
                    return session_response(session)
                if session["status"] != "ready_for_payment":
                    return conflict()
                if not customer and not valid_payment(pay, buyer, session["checkout_jwt"]):
                    return JSONResponse({"error": "invalid buyer mandates"}, status_code=403)
                # Commit the order before contacting the market. A lost reply must not trigger another settlement.
                session.update(status="settling", settlement_order=pay["order"])
                if customer:
                    session["mandate_digest"] = mandate_digest(pay)
                await save(conn, row["trade_id"], session)
            async with conn.transaction():
                row = await lock_checkout(conn, buyer, None, sid)
                if not row or row["acp_session"]["status"] != "settling":
                    return conflict()
                response = await self.settle_session(conn, row, pay)
            if response.status_code == 200 and self.md:
                await asyncio.to_thread(market.refresh_inventory, self.market, self.md)
            return response

    async def create_session(self, conn, row, data, public):
        receipt = row["artifact"]["receipt"]
        if data.get("line_items") != [{"id": receipt["item"], "quantity": 1}]:
            return conflict()
        existing = row["acp_session"]
        if existing and existing["status"] == "legacy_unverified":
            return JSONResponse({"error": "legacy checkout requires reconciliation"}, status_code=409)
        if existing:
            return session_response(existing) if existing["status"] == "ready_for_payment" else conflict()
        # The kit builds the official JWT; its transient dictionaries are private to this call.
        kit = KitAcpShop(self.key, self.market, self.md)
        kit.terms[receipt["task"]] = {**self.terms.get(receipt["task"], {}), "unit": row["inventory_unit"]}
        response = await kit.create(data, public)
        if response.status_code != 201:
            return response
        session = json.loads(response.body)
        if (not session_matches(session, receipt, self.pub, public, row["inventory_unit"])
                or row["expires_at"] <= time.time()):
            return conflict()
        await save(conn, row["trade_id"], session)
        return session_response(session, 201)

    async def settle_session(self, conn, row, pay):
        session = row["acp_session"]
        request = {k: pay[k] for k in ("order", "checkout_mandate", "payment_mandate")}
        request["checkout_jwt"] = session["checkout_jwt"]
        try:
            response = await asyncio.to_thread(self.market.call, "POST", "/api/settle", "shop", json=request)
            if response.status_code in (400, 401, 403, 422):
                session.update(status="ready_for_payment")
                session.pop("settlement_order")
                session.pop("mandate_digest", None)
                await save(conn, row["trade_id"], session)
                return JSONResponse({"error": "market refused settlement"}, status_code=402)
            result = response.json() if response.status_code == 200 else {}
        except (httpx.HTTPError, OSError, ValueError):
            result = {}
        if not isinstance(result, dict) or not isinstance(result.get("mandate_receipt"), dict):
            return JSONResponse({"error": "settlement result pending reconciliation"}, status_code=503)
        if row["buyer"].startswith("talk:"):
            proof = result["mandate_receipt"]
            digest = market.b64url(hashlib.sha256(session["checkout_jwt"].encode()).digest())
            if (result.get("settled") is not True or proof.get("order") != pay["order"]
                    or proof.get("checkout_hash") != digest or proof.get("unit") != row["inventory_unit"]
                    or proof.get("sku") != row["artifact"]["receipt"]["item"]
                    or proof.get("shop") != pay["payment_mandate"]["mandate"]["payee"].rstrip("/")
                    or type(proof.get("amount")) is not int
                    or proof.get("amount") != row["artifact"]["receipt"]["price"]):
                return JSONResponse({"error": "settlement result pending reconciliation"}, status_code=503)
        session.update(status="completed", order={"status": "confirmed", "mandate_receipt": result["mandate_receipt"]})
        await save(conn, row["trade_id"], session)
        return session_response(session)


if __name__ == "__main__":
    market.AcpShop = GrantCheckedAcpShop
    market.main()

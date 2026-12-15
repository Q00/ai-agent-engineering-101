"""Build one-unit seller offers from the registered shop's official market inventory."""
import os
import time
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from purchase_conditions import expiry_limit, matches_unit

from negotiation import ADDRESS, MAX_PRICE, identifier, integer, verified
from market_inventory import opening_price, sync_inventory
from checkout_policy import validate_checkout
import market_kit as market

QUOTE_PROTOCOL = "r4-offer/1"


def authenticated_quote(command, message, ctx):
    action = command.get("action")
    if not isinstance(action, dict):
        return False
    ids = {k: message.get(k) for k in ("contextId", "taskId", "messageId")}
    buyer = action.get("buyer")
    if (not all(identifier(v) for v in ids.values()) or not identifier(action.get("item"))
            or not isinstance(buyer, str) or not ADDRESS.fullmatch(buyer)):
        return False
    expected = dict(protocol=QUOTE_PROTOCOL, intent="quote", buyer=buyer, item=action["item"],
                    seller=ctx["addresses"]["shop"].lower(), market=os.environ["R4_MARKET_ID"],
                    chain=int(os.environ["R4_CHAIN_ID"]), proofExpiresAt=action.get("proofExpiresAt"), **ids)
    if action.get("intent") == "bid":
        if not identifier(action.get("version")) or not integer(action.get("amount"), 1, MAX_PRICE):
            return False
        expected.update(intent="bid", version=action["version"], amount=action["amount"])
    now = int(time.time() * 1000)
    return (action == expected and type(action["chain"]) is int
            and integer(action["proofExpiresAt"], now + 1, now + 120_000)
            and verified(action, command.get("signature"), buyer))


def negotiate_bid(db, grant, message_id, amount, *, version=None, render=None):
    """Called with the grant locked. A bid updates terms only, never reserves or issues."""
    if (not grant or grant["revoked_at"] or grant["expires_at"] <= time.time()
            or not integer(amount, 1, MAX_PRICE) or not grant["offer_version"]):
        return None
    saved = db.execute("""SELECT * FROM negotiation_bids WHERE trade_id=%s AND message_id=%s""",
                       (grant["trade_id"], message_id)).fetchone()
    if saved:
        if amount == saved["amount"] and version in (None, saved["source_version"]):
            return saved["response"]
        return None
    if (version not in (None, grant["offer_version"]) or grant["quantity"] != 1 or grant["price_agreed"]
            or grant["fingerprint"] or grant["customer_receipt"] or grant["forum_stage"] == "awaiting_model"):
        return None
    unit = db.execute("SELECT * FROM available_market_units WHERE sku=%s AND unit=%s",
                      (grant["sku"], grant["inventory_unit"])).fetchone()
    if (not unit or unit["cost"] != grant["offer_unit_cost"]
            or grant["buyer"].startswith("talk:") and grant["context_id"] != "talk:" + unit["grade"]):
        return None
    rate, network = market.maroo.MARKET_FEE_BPS, market.maroo.NETWORK_FEE_CREDITS // 2
    if not 0 <= rate < 10000:
        return None
    # Match validate_checkout's rounded-down proportional fee and 11.8% agent margin.
    required = (unit["cost"] * 11180 + 9999) // 10000 + network
    floor = (required - 1) * 10000 // (10000 - rate) + 1
    current = grant["unit_price"]
    count = grant["counter_count"]
    if current < floor or (count >= 2 and amount < floor):
        return None
    accepted = amount >= floor and (amount * 100 >= current * 98 or count >= 2)
    price = min(amount, current) if accepted else max(floor, (current + amount + 1) // 2)
    if not matches_unit(unit, price, grant["offer_conditions"], time.time()):
        return None
    validate_checkout(dict(unit=unit["unit"], item=unit["sku"], currency="credits", price=price),
                      unit, "agent", rate, network)
    offer = dict(taskId=grant["task_id"], item=grant["sku"], unit=unit["unit"], price=price,
                 version=uuid4().hex, expiresAt=grant["expires_at"] * 1000)
    response = render(offer, accepted) if render else offer
    db.execute("""UPDATE negotiation_grant SET unit_price=%s,offer_version=%s,counter_count=%s,price_agreed=%s,
               forum_stage=CASE WHEN buyer LIKE 'talk:%%' THEN 'awaiting_confirmation' ELSE forum_stage END,
               forum_stage_at=clock_timestamp() WHERE trade_id=%s""",
               (price, offer["version"], count + int(not accepted), accepted, grant["trade_id"]))
    db.execute("""INSERT INTO negotiation_bids(trade_id,message_id,amount,source_version,response)
                  VALUES (%s,%s,%s,%s,%s)""",
               (grant["trade_id"], message_id, amount, grant["offer_version"], Jsonb(response)))
    return response


def current_offer(ctx, action, *, grade=None, ttl=120, conditions=None):
    seller = ctx["addresses"]["shop"].lower()
    if not ctx.get("shop_url") or seller != os.environ["R4_SELLER_ADDRESS"].lower():
        raise ValueError("unregistered seller")
    sku = action["item"]
    buyer, context, task = (action[k] for k in ("buyer", "contextId", "taskId"))
    sync_inventory(ctx)
    with psycopg.connect(os.environ["R4_PG_DSN"], row_factory=dict_row) as db:
        # Serialize quote writers for this SKU. Checkout and release take the grant
        # lock before the SKU row, so preserve that order for an existing task.
        db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (sku,))
        previous = db.execute("""SELECT * FROM public.negotiation_grant
            WHERE buyer=%s AND task_id=%s AND (context_id=%s OR %s) FOR UPDATE""",
            (buyer, task, context, buyer.startswith("talk:") and (grade is not None or conditions is not None))).fetchone()
        if previous and (previous["sku"] != sku or previous["revoked_at"] or previous["expires_at"] <= time.time()):
            return None
        db.execute("SELECT sku FROM public.inventory WHERE sku=%s FOR UPDATE", (sku,))
        if action.get("intent") == "bid":
            if action["proofExpiresAt"] <= time.time() * 1000:
                return None
            return negotiate_bid(db, previous, action["messageId"], action["amount"], version=action["version"])
        available = db.execute("SELECT * FROM public.available_market_units WHERE sku=%s", (sku,)).fetchall()
        now = time.time()
        bounds = previous["offer_conditions"] if previous else conditions
        candidates = [u for u in available if (grade is None or u["grade"] == grade)
                      and matches_unit(u, opening_price(u), bounds, now)]
        if not candidates:
            return None
        if previous:
            unit = next((u for u in candidates if u["unit"] == previous["inventory_unit"]), None)
            if (unit not in candidates or (previous["unit_price"] < opening_price(unit) and not (previous["counter_count"] or previous["price_agreed"]))
                    or previous["offer_unit_cost"] not in (None, unit["cost"])):
                return None
            price, expiry = previous["unit_price"], previous["expires_at"]
            version = previous["offer_version"] or previous["trade_id"]
        else:
            # Prefer a unit without an outstanding quote. Quotes themselves do not reserve stock.
            offered = db.execute("""SELECT DISTINCT inventory_unit FROM public.negotiation_grant
                WHERE sku=%s AND revoked_at IS NULL AND expires_at > extract(epoch FROM now())""", (sku,)).fetchall()
            pending = {r["inventory_unit"] for r in offered}
            unit = min(candidates, key=lambda u: (u["unit"] in pending, opening_price(u) if conditions else 0, u["expires_at"] or float("inf"), u["unit"]))
            price = opening_price(unit)
            if not integer(price, 1, MAX_PRICE):
                return None
            version, expiry = uuid4().hex, int(min(time.time() + ttl, expiry_limit(unit["expires_at"], bounds) or float("inf")))
        validate_checkout(dict(unit=unit["unit"], item=sku, currency="credits", price=price), unit, "agent",
                          market.maroo.MARKET_FEE_BPS, market.maroo.NETWORK_FEE_CREDITS // 2)
        if expiry <= time.time() or action["proofExpiresAt"] <= time.time() * 1000 or not version:
            return None
        if not previous:
            if conditions is not None:
                bounds = {**conditions, "unit_expires_at": unit["expires_at"]}
                context = f"talk:{unit['grade']}"
            inserted = db.execute("""INSERT INTO public.negotiation_grant
                (trade_id,buyer,context_id,task_id,sku,quantity,unit_price,expires_at,inventory_unit,offer_version,offer_unit_cost,offer_conditions,
                 forum_stage,forum_stage_at)
                VALUES (%s,%s,%s,%s,%s,1,%s,%s,%s,%s,%s,%s,%s,CASE WHEN %s THEN clock_timestamp() END)
                ON CONFLICT (buyer,context_id,task_id) DO NOTHING RETURNING trade_id""",
                (uuid4().hex,buyer,context,task,sku,price,expiry,unit["unit"],version,unit["cost"],Jsonb(bounds) if bounds else None,
                 "awaiting_confirmation" if buyer.startswith("talk:") else None, buyer.startswith("talk:"))).fetchone()
            if not inserted:
                return None
        offer = dict(taskId=task, item=sku, price=price, unit=unit["unit"], version=version, expiresAt=expiry*1000)
        if conditions is not None:
            offer.update(grade=unit["grade"], conditions=bounds)
        return offer


def quote_response(rpc, command, ctx):
    msg = rpc["params"]["message"]
    envelope = dict(jsonrpc="2.0", id=rpc.get("id"))
    if not authenticated_quote(command, msg, ctx):
        return {**envelope, "error": {"code": -32001, "message": "Signed buyer quote request required"}}
    offer = current_offer(ctx, command["action"])
    if not offer:
        return {**envelope, "error": {"code": -32004, "message": "No current offer available for this task and SKU"}}
    task = dict(id=msg["taskId"], contextId=msg["contextId"], status={"state": "TASK_STATE_INPUT_REQUIRED"},
                artifacts=[dict(artifactId=offer["version"], parts=[{"data": {"kind": "offer", "offer": offer}}])])
    return {**envelope, "result": {"task": task}}

"""Issue one persisted stock offer and sign only after matching buyer acceptance."""

from hashlib import sha256
import re
import sqlite3

from .campaign import campaign_terms
from .store import Conflict, busy_error, json_text


OFFER_SECONDS = 90
ACCEPTANCE = re.compile(r"(?:네[, ]+)?(?:이 조건으로 )?(?:구매하겠습니다|구매할게요|살게요|주문하겠습니다|수락합니다)[.! ]*")


def accepted_offer_id(data, text, prior_offer_id):
    if isinstance(data, dict) and data.get("type") == "accept_offer":
        if isinstance(text, str) and re.search(r"안\s*(?:사|살)|취소|아직|이면|이하|말고|나중", text):
            return None
        ident = data.get("offer_id")
        return ident if isinstance(ident, str) and re.fullmatch(r"[0-9a-f]{24}", ident) else None
    if isinstance(text, str) and ACCEPTANCE.fullmatch(text.strip()):
        return prior_offer_id
    return None


def _inventory(inventory, observed_at, now, sku):
    if (not isinstance(inventory, dict) or inventory.get("round") != 4
            or not isinstance(inventory.get("units"), list) or type(observed_at) is not int
            or not 0 <= now - observed_at <= 15):
        return ()
    rows = {}
    for row in inventory["units"]:
        if not isinstance(row, dict) or row.get("sku") != sku or row.get("grade") not in {"A", "B", "C"}:
            continue
        unit, expiry, cost, price = (row.get(key) for key in ("unit", "expires_at", "cost", "list_price"))
        if (not isinstance(unit, str) or not unit or type(cost) is not int or type(price) is not int
                or min(cost, price) <= 0 or expiry is not None and (type(expiry) not in (int, float) or not expiry > now)):
            continue
        rows[unit] = row
    return tuple(sorted(rows.values(), key=lambda row: (row.get("expires_at") is None, row.get("expires_at") or 0, row["unit"])))


def _price(row, campaign):
    if campaign and row["unit"] in campaign.get("unit_ids", ()):
        return campaign["price"], campaign.get("event_ref")
    return row["list_price"], None


def prepare_offer(store, market, *, inventory, observed_at, now, session, sku, grade=None, budget=None):
    if (not market.current(now) or not isinstance(session, str) or not 1 <= len(session) <= 240
            or not isinstance(sku, str) or not sku.isalnum() or grade not in {None, "A", "B", "C"}):
        return None
    store.expire_unsigned(now)
    rows = _inventory(inventory, observed_at, now, sku)
    reserved = set(store.reserved_units(tuple(row["unit"] for row in rows)))
    campaign = campaign_terms(store, market.epoch, [sku], now).get(sku)
    candidates = []
    for row in rows:
        price, promotion = _price(row, campaign)
        if (row["unit"] not in reserved and grade in {None, row["grade"]} and market.net_sale(price) > row["cost"]
                and (budget is None or type(budget) is int and price <= budget)):
            candidates.append((price, row, promotion))
    if not candidates:
        return None
    price, first, promotion = min(candidates, key=lambda candidate: candidate[0])
    deadline = min(now + OFFER_SECONDS, market.closes_at, campaign["valid_until"] if promotion else market.closes_at)
    expiry = first.get("expires_at")
    if expiry is not None:
        deadline = min(deadline, int(expiry))
    if deadline <= now:
        return None
    offer = {"session": session, "sku": sku, "price": price, "grade": first["grade"], "valid_until": deadline,
             "expires_at": expiry, "promotion": promotion}
    key = sha256(json_text((market.epoch, now, offer)).encode("utf-8")).hexdigest()[:24]
    store.observe(market.epoch, "direct_offer", key, now, now, offer)
    return {"type": "shop_offer", "offer_id": key, "sku": sku, "price": price, "currency": "credits", "quantity": 1,
            "grade": first["grade"], "valid_until": deadline, "expires_at": expiry}


def process_accepted_offer(store, market, *, inventory, observed_at, now, session, offer_id, shop, shop_url, sign, build_claims):
    """Reserve, sign and persist exactly once in the original A2A conversation."""
    offer = store.observation(market.epoch, "direct_offer", offer_id, now)
    if not offer or offer["session"] != session:
        return {"action": "confirm_offer"}
    op_id = "direct:" + sha256(json_text((market.epoch, session, offer_id)).encode("utf-8")).hexdigest()
    jwt = store.checkout_delivery(op_id)
    if jwt:
        if now >= offer["valid_until"]:
            return {"action": "reconcile", "operation_id": op_id}
        return {"action": "checkout_ready", "checkout_jwt": jwt, "operation_id": op_id}
    if not market.current(now) or now >= offer["valid_until"]:
        return {"action": "refresh_offer"}
    rows = _inventory(inventory, observed_at, now, offer["sku"])
    period = campaign_terms(store, market.epoch, [offer["sku"]], now).get(offer["sku"])
    matching = {}
    for row in rows:
        price, promotion = _price(row, period)
        expiry = row.get("expires_at")
        if (row["grade"] == offer["grade"] and (price, promotion) == (offer["price"], offer["promotion"])
                and market.net_sale(price) > row["cost"] and (offer["expires_at"] is None or
                    expiry is not None and expiry >= offer["expires_at"])):
            matching[row["unit"]] = row
    try:
        state, unit, deadline = store.reserve_first_unit(op_id, market.epoch, session, offer_id,
                                                        tuple(matching), min(offer["valid_until"], now + 30), now)
        if state == "pending":
            jwt = store.checkout_delivery(op_id)
            return {"action": "checkout_ready", "checkout_jwt": jwt, "operation_id": op_id} if jwt else {"action": "reconcile"}
        if state == "in_progress":
            return {"action": "reconcile"}
        if state != "reserved" or unit not in matching or now >= deadline:
            return {"action": state if state in {"sold_out", "settled"} else "refresh_offer"}
        if not store.pending(op_id, now):
            jwt = store.checkout_delivery(op_id)
            return {"action": "checkout_ready", "checkout_jwt": jwt, "operation_id": op_id} if jwt else {"action": "reconcile"}
    except sqlite3.OperationalError as error:
        if busy_error(error):
            return {"action": "refresh_offer"}
        raise
    except Conflict:
        return {"action": "refresh_offer"}
    decision = {"action": "reserve_then_checkout", "operation_id": op_id, "request_ref": op_id.removeprefix("direct:"),
                "offer": {"sku": offer["sku"], "expires_at": deadline}, "checkout": {"unit": unit, "price": offer["price"]}}
    try:
        claims = build_claims(decision, matching[unit], shop=shop, shop_url=shop_url, now=now)
        jwt = sign(claims)
        store.save_checkout_delivery(op_id, jwt)
    except (OSError, RuntimeError, ValueError, sqlite3.OperationalError):
        return {"action": "reconcile", "operation_id": op_id}
    return {"action": "checkout_ready", "checkout_jwt": jwt, "operation_id": op_id}

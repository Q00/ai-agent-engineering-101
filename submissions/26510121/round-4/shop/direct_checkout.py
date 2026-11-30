"""Issue one persisted stock offer and sign only after matching buyer acceptance."""

from hashlib import sha256
import re
import sqlite3
from unicodedata import normalize

from .campaign import campaign_terms
from .competition import current_retail_prices
from .store import Conflict, busy_error, json_text


OFFER_SECONDS = 180
ACCEPTANCE = re.compile(
    r"(?:(?:네|좋아요|좋습니다)[, ]+)?(?:이 (?:조건으로|가격에|상품을?) )?"
    r"(?:구매하겠습니다|구매할게요?|살게요?|주문하겠습니다|주문할게요?|"
    r"수락합니다|제안을 수락합니다|결제(?:를? 진행)?하겠습니다|결제할게요)[.! ]*"
)
ENGLISH_ACCEPTANCE = re.compile(
    r"(?:(?:yes|okay|ok)[, ]+)?i(?: accept(?: the offer)?|(?: will|'ll) (?:buy|take) (?:it|one))[.! ]*",
    re.IGNORECASE,
)
CHECKOUT_REQUEST = re.compile(
    r"[.!, ]+(?:(?:checkout(?:_jwt| link)?|체크아웃(?: 토큰| 링크)?|결제 링크)(?:를|을)?\s*"
    r"(?:보내\s*주세요|주세요|부탁드려요|부탁드립니다)|(?:please\s+)?send(?: me)? (?:the )?"
    r"(?:checkout(?:_jwt| link)?|payment link))[.! ]*$",
    re.IGNORECASE,
)
AGREED_PRICE = re.compile(
    r"(?:(?<!\w)(?:at|for) )?(?<![\w,])(\d{1,3}(?:,\d{3})+|\d{1,9})\s*(?:크레딧|credits?)(?:으로|에|로)?",
    re.IGNORECASE,
)
AGREED_GRADE = re.compile(r"(?<![A-Za-z0-9])([ABCabc])\s*등급(?:을|으로)?")
ONE_UNIT = re.compile(r"(?<!\w)(?:한|1)\s*(?:묶음|개|팩)(?:을|를)?(?![\w])")
MULTI_ITEM = re.compile(
    r"(?:[2-9]|[1-9][0-9]+)\s*(?:개|묶음|팩|units?\b)|[두세네]\s*(?:개|묶음|팩)",
    re.IGNORECASE,
)
PRODUCT_ALIASES = ("스파게티",)


def accepted_offer_id(data, text, prior_offer_id, offer=None):
    if isinstance(data, dict) and data.get("type") == "accept_offer":
        if any(key in data and (type(data[key]) is not int or data[key] != 1) for key in ("qty", "quantity")):
            return None
        if offer and any(key in data and data[key] != offer.get(key) for key in ("sku", "price", "grade", "currency")):
            return None
        if isinstance(text, str) and text.strip() and not _explicit_acceptance(text, offer):
            return None
        ident = data.get("offer_id")
        if isinstance(ident, str) and re.fullmatch(r"[0-9a-f]{24}", ident) and prior_offer_id in {None, ident}:
            return ident
        return None
    if isinstance(text, str) and _explicit_acceptance(text, offer):
        return prior_offer_id
    return None


def _explicit_acceptance(text, offer, *, require_price=False):
    text = " ".join(normalize("NFKC", text).replace("’", "'").split())
    text = CHECKOUT_REQUEST.sub("", text)
    prices = AGREED_PRICE.findall(text)
    if prices and (not offer or len(prices) != 1 or int(prices[0].replace(",", "")) != offer.get("price")):
        return False
    if require_price and not prices:
        return False
    grades = AGREED_GRADE.findall(text)
    if grades and (not offer or len(grades) != 1 or grades[0].upper() != offer.get("grade")):
        return False
    text = ONE_UNIT.sub("", AGREED_GRADE.sub("", AGREED_PRICE.sub("", text)))
    if offer:
        name, sku = offer.get("name"), offer.get("sku")
        names = [name, sku, *(alias for alias in PRODUCT_ALIASES if isinstance(name, str) and alias in name)]
        for label in filter(None, names):
            text = re.sub(rf"(?<!\w){re.escape(label)}(?:을|를)?(?!\w)", "", text, flags=re.IGNORECASE)
    text = " ".join(text.split()).strip()
    return ACCEPTANCE.fullmatch(text) is not None or ENGLISH_ACCEPTANCE.fullmatch(text) is not None


def explicitly_buys_at_price(text, offer):
    return isinstance(text, str) and _explicit_acceptance(text, offer, require_price=True)


def prior_shop_offer(history):
    """Use a seller reply in the official kit's current task history."""
    for turn in reversed(history if isinstance(history, list) else []):
        if not isinstance(turn, dict) or "you" not in turn:
            continue
        data = turn.get("data")
        if isinstance(data, dict) and data.get("type") == "shop_offer":
            ident = data.get("offer_id")
            return data if isinstance(ident, str) and re.fullmatch(r"[0-9a-f]{24}", ident) else None
        if not isinstance(data, dict) or "checkout_jwt" not in data:
            return None
    return None


def requested_stock_sku(text, data, units):
    """Find one explicitly requested in-stock SKU without assuming interest in other stock."""
    if not isinstance(text, str) or not text.strip() or MULTI_ITEM.search(text):
        return None
    data = data if isinstance(data, dict) else {}
    if any(key in data and (type(data[key]) is not int or data[key] != 1) for key in ("qty", "quantity")):
        return None
    if any(word in text for word in ("말고", "빼고", "제외", "환불", "파손", "반품")):
        return None
    sku = data.get("sku")
    available = {row["sku"]: row for row in units
                 if isinstance(row, dict) and isinstance(row.get("sku"), str)}
    if sku is not None:
        return sku if isinstance(sku, str) and sku in available else None
    matches = set()
    for code, row in available.items():
        name = row.get("name")
        if re.search(rf"(?<![A-Za-z0-9]){re.escape(code)}(?![A-Za-z0-9])", text, re.IGNORECASE):
            matches.add(code)
        form_matches = isinstance(name, str) and all(
            word not in text or word in name for word in ("소스", "건면", "완제품", "즉석")
        )
        if form_matches and name and (name in text or any(alias in text and alias in name for alias in PRODUCT_ALIASES)):
            matches.add(code)
    return next(iter(matches)) if len(matches) == 1 else None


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


def stock_price(row, campaign, retail):
    """Use a price only for the certified unit and grade to which it applies."""
    if (campaign and row["unit"] in campaign.get("unit_ids", ())
            and (not campaign.get("comparison") or row["grade"] == campaign["comparison"]["grade"])):
        cost = max(row["cost"], campaign.get("unit_costs", {}).get(row["unit"], row["cost"]))
        return campaign["price"], campaign["event_ref"], cost
    terms = retail.get(row["unit"])
    if terms and terms["sku"] == row["sku"] and terms["grade"] == row["grade"]:
        price = terms["price"]
        if price is None or 0 < price < row["list_price"]:
            return price, "retail", max(row["cost"], terms["cost"])
    return row["list_price"], None, row["cost"]


def prepare_offer(store, market, *, inventory, observed_at, now, session, sku, grade=None, budget=None):
    if (not market.current(now) or not isinstance(session, str) or not 1 <= len(session) <= 240
            or not isinstance(sku, str) or not sku.isalnum() or grade not in {None, "A", "B", "C"}):
        return None
    store.expire_unsigned(now)
    rows = _inventory(inventory, observed_at, now, sku)
    reserved = set(store.reserved_units(tuple(row["unit"] for row in rows)))
    campaign = campaign_terms(store, market.epoch, [sku], now).get(sku)
    retail = current_retail_prices(store, market.epoch, now, market=market, rows=rows)
    candidates = []
    for row in rows:
        price, promotion, cost = stock_price(row, campaign, retail)
        if (price is not None and row["unit"] not in reserved and grade in {None, row["grade"]}
                and market.net_sale(price) > cost
                and (budget is None or type(budget) is int and price <= budget)):
            candidates.append((price, row, promotion, cost))
    if not candidates:
        return None
    price, first, promotion, _ = min(candidates, key=lambda candidate: candidate[0])
    campaign_end = campaign["valid_until"] if promotion not in (None, "retail") else market.closes_at
    deadline = min(now + OFFER_SECONDS, market.closes_at, campaign_end)
    expiry = first.get("expires_at")
    if expiry is not None:
        deadline = min(deadline, int(expiry))
    if deadline <= now:
        return None
    offer = {"session": session, "sku": sku, "name": first.get("name") or sku, "price": price,
             "grade": first["grade"], "valid_until": deadline,
             "expires_at": expiry, "promotion": promotion}
    if promotion == "retail":
        offer["retail_costs"] = {row["unit"]: cost for quoted, row, kind, cost in candidates
                                 if (quoted, kind, row["grade"]) == (price, promotion, first["grade"])}
    key = sha256(json_text((market.epoch, now, offer)).encode("utf-8")).hexdigest()[:24]
    store.observe(market.epoch, "direct_offer", key, now, now, offer)
    return {"type": "shop_offer", "offer_id": key, "sku": sku, "name": first.get("name") or sku,
            "price": price, "currency": "credits", "quantity": 1, "grade": first["grade"],
            "valid_until": deadline, "expires_at": expiry}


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
        if offer["promotion"] == "retail":
            cost_at_quote = offer.get("retail_costs", {}).get(row["unit"])
            if cost_at_quote is None:
                continue
            price, promotion, cost = offer["price"], "retail", max(row["cost"], cost_at_quote)
        else:
            price, promotion, cost = stock_price(row, period, {})
        expiry = row.get("expires_at")
        if (row["grade"] == offer["grade"] and (price, promotion) == (offer["price"], offer["promotion"])
                and market.net_sale(price) > cost and (offer["expires_at"] is None or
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

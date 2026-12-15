"""Issue one persisted stock offer and sign only after matching buyer acceptance."""

from hashlib import sha256
import json
import re
import sqlite3
from unicodedata import normalize

from .campaign import campaign_terms
from . import live
from .competition import current_retail_prices, profitable_price
from .settlement import stored_stock_claims
from .store import Conflict, busy_error, json_text


OFFER_SECONDS = 180
# Customers see the catalog list price. Leaders sell at 0.58-0.76 of it; food wholesale is about 0.51 of it.
LIST_TARGET_BPS = 7_200          # the normal asking price, in basis points of the list price
LIST_CAP_BPS = 8_000             # never ask more than this to cover costs; skip the unit instead
CLEARANCE_BPS = 6_000            # food within CLEARANCE_SECONDS of expiry: recover cash before it is a total loss
CLEARANCE_SECONDS = 8 * 3600
LOYAL_BPS = 300                  # 3% off for a customer who bought here before
GOODWILL_BPS = 500               # 5% off, with an apology, for a customer whose last feeling about us was bad
MIN_MARGIN = 200                 # credits kept after fees on a normal sale
# A checkout signed in the first answer that nobody paid frees its unit after this long. A customer's visit is
# 240 s; 30 minutes leaves room for a slow payment while stopping unpaid quotes from emptying the shelf.
# 12/3: of 287 checkouts, all 145 paid ones were paid within 78 s (median 9 s); the 142 unpaid ones held their
# unit 30 minutes for nothing. live.knob("checkout_hold_s"), 300 s by default.
STALE_CHECKOUT_SECONDS = 5 * 60
ACCEPTANCE = re.compile(
    r"(?:(?:네|좋아요|좋습니다)[, ]+)?(?:(?:이|그|같은) (?:조건으로|가격에|가격으로|상품을?) )?"
    r"(?:구매하겠습니다|구매할게요?|살게요?|주문하겠습니다|주문할게요?|"
    r"수락합니다|제안을 수락합니다|결제(?:를? 진행)?하겠습니다|결제할게요?|결제하겠어요)[.! ]*"
)
ENGLISH_ACCEPTANCE = re.compile(
    r"(?:(?:yes|okay|ok)[, ]+)?i(?: accept(?: the offer)?|(?: will|'ll) (?:buy|take) (?:it|one))[.! ]*",
    re.IGNORECASE,
)
CHECKOUT_REQUEST = re.compile(
    r"(?:^|[.!, ]+)(?:(?:checkout(?:_jwt| link)?|체크아웃(?: 토큰| 링크)?|결제 ?(?:링크|서))(?:를|을)?\s*"
    r"(?:발급해\s*주세요|보내\s*주세요|주세요|부탁드려요|부탁드립니다)|(?:please\s+)?send(?: me)? (?:the )?"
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
PRODUCT_ALIASES = ("스파게티", "계란", "달걀", "특란", "콩나물", "시금치", "취나물", "총각김치", "배추김치",
                   "두부", "고등어", "가자미", "두유", "단팥빵", "생수", "둥굴레차", "쌀", "소면",
                   "고구마스틱", "떡볶이", "비빔밥", "쌈채소", "사과", "빵")
PACK_SPEC = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)\s*(kg|ml|g|l)\s*([x×]\s*)?(\d+)\s*(개입|개|팩|구)(\s*묶음)?", re.I)
UNIT_SPEC = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)\s*(kg|ml|g|l|개입|구)(?![a-z])", re.I)
SKU_PATTERN = re.compile(r"\bG[0-9a-f]{8}\b", re.I)
FORUM_REFERENCE = re.compile(r"(?<!\w)#([1-9][0-9]{0,14})\s+(G[0-9a-f]{8})\b", re.I)
PRODUCT_BRANDS = ("폰타나", "아르벨라", "보라티알", "신라명과", "한계란", "한상궁", "몽베스트", "사토노유키")
IMMEDIATE = re.compile(r"(?<!\w)(?:바로|지금|곧바로)(?!\w)")
BUDGET_CEILING = re.compile(r"(\d{1,3}(?:,\d{3})+|\d{1,9})\s*(?:크레딧|credits?)\s*(?:이하|이내|까지)", re.I)
BUY_INTENT = re.compile(r"수락|구매할|구매하겠|주문할|주문하겠|살게|결제할|결제하겠|checkout_jwt|결제 ?(?:링크|서)"
                        r"|i accept|i(?: will|'ll) (?:buy|take)", re.I)
CHECKOUT_RETRY = re.compile(
    # 12/4 17:09: "가게 서명이 검증되는지 확인하고 싶습니다" is a question, not a failed signature
    r"서명[^.?!]{0,30}(?:맞지|실패|거부|오류|잘못|검증(?:이|에)?\s*(?:안|실패|불가|되지\s*않))"
    r"|서명[^.?!]{0,20}확인[^.?!]{0,12}안"
    r"|(?:결제\s*서|체크아웃|checkout(?:_jwt)?)[^.?!]{0,26}(?:다시\s*(?:발급|전송|보내|줘)|재발급|재전송)"
    r"|(?:resend|reissue|invalid signature|signature (?:mismatch|failed))", re.I,
)
BEFORE_PAYMENT = re.compile(
    r"서명(?:이|은)?\s*(?:(?:검증|확인)(?:이|에)?\s*)?(?:맞지\s*않|불일치|실패|거부|오류|잘못|유효하지)"
    r"|송금\s*전|입금\s*전|(?:invalid signature|signature (?:verification )?(?:mismatch|failed)|before (?:paying|payment))",
    re.I,
)
POSSIBLY_PAID = re.compile(
    r"(?:송금|입금|이체|결제)(?:가|를)?\s*(?:이미\s*)?(?:했|됐|되었|완료)"
    r"|돈(?:이)?\s*빠져|잔액(?:이)?\s*줄|tx_hash|거래\s*해시|0x[0-9a-f]{64}"
    r"|(?:already paid|money (?:left|was sent))", re.I,
)
RETRY_PRICE = re.compile(r"(?<![\w,])(\d{1,3}(?:,\d{3})+|\d{1,9})\s*(?:크레딧|credits?|원)", re.I)


def mentions_acceptance(text, data):
    return (isinstance(data, dict) and data.get("type") == "accept_offer"
            or isinstance(text, str) and BUY_INTENT.search(text) is not None)


def checkout_retry_requested(text):
    return isinstance(text, str) and CHECKOUT_RETRY.search(text) is not None


def retry_stock_checkout(store, market, *, inventory, observed_at, now, session, shop, shop_url, text, data, history):
    """Return the original signed checkout for a verified pre-payment retry."""
    if POSSIBLY_PAID.search(text):
        return {"action": "trace_payment"}
    if not isinstance(history, list):
        return {"action": "original_task_required"}
    record = store.stock_checkout_for_task(market.epoch, session)
    if record is None:
        return {"action": "original_task_required"}
    operation, state, unit, token = record
    delivered = next((i for i, turn in enumerate(history)
                      if isinstance(turn, dict) and "you" in turn
                      and isinstance(turn.get("data"), dict)
                      and turn["data"].get("checkout_jwt") == token), None)
    if delivered is None:
        return {"action": "original_task_required"}
    if state == "settled":
        return {"action": "already_settled"}
    attempts = [turn.get("them") for turn in history[delivered+1:] if isinstance(turn, dict)]
    attempts = [attempt for attempt in attempts if isinstance(attempt, str)] + [text]
    if any(POSSIBLY_PAID.search(attempt) for attempt in attempts):
        return {"action": "trace_payment"}
    if not any(BEFORE_PAYMENT.search(attempt) for attempt in attempts):
        return {"action": "confirm_payment_stage"}
    checkout = stored_stock_claims(operation, unit, token, shop)
    if (checkout is None or not isinstance(shop_url, str) or
            checkout["shop_url"].rstrip("/") != shop_url.rstrip("/") or not market.current(now)):
        return {"action": "reconcile"}
    live = next((row for row in _inventory(inventory, observed_at, now, checkout["item"])
                 if row["unit"] == unit), None)
    if (live is None or live["grade"] != checkout.get("claim")
            or checkout.get("cert") is not None and checkout["cert"] != live.get("cert")
            or market.net_sale(checkout["price"]) <= 0):
        return {"action": "reconcile"}
    if not _retry_terms_match(text, data, checkout, live):
        return {"action": "terms_changed"}
    return {"action": "checkout_reused", "checkout_jwt": token, "sku": checkout["item"], "price": checkout["price"]}


def _retry_terms_match(text, data, checkout, live):
    text = normalize("NFKC", text)
    codes = {code.casefold() for code in SKU_PATTERN.findall(text)}
    prices = {int(value.replace(",", "")) for value in RETRY_PRICE.findall(text)}
    grades = {grade.upper() for grade in AGREED_GRADE.findall(text)}
    name = live["name"] if isinstance(live.get("name"), str) else ""
    if (codes and codes != {checkout["item"].casefold()} or prices and prices != {checkout["price"]}
            or grades and grades != {checkout["claim"]} or not _pack_matches(text, name)
            or MULTI_ITEM.search(PACK_SPEC.sub("", text)) or re.search(r"말고|대신|다른\s*(?:상품|가격|등급)",text)
            or any(term in text and term not in name for term in (*PRODUCT_BRANDS,*PRODUCT_ALIASES))):
        return False
    if not isinstance(data, dict):
        return True
    terms = {"sku": checkout["item"], "price": checkout["price"], "grade": checkout["claim"], "currency": "credits"}
    return (all(key not in data or data[key] == value for key, value in terms.items())
            and all(key not in data or type(data[key]) is int and data[key] == 1 for key in ("qty", "quantity")))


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
    text = FORUM_REFERENCE.sub(r"\2", text)
    original = text
    text, asks_for_checkout = CHECKOUT_REQUEST.subn("", text)
    name = offer.get("name") if offer else None
    if not _pack_matches(text, name):
        return False
    packs = PACK_SPEC.findall(text)
    if any(not marker and unit not in ("개입", "구") and not group
           for _, _, marker, _, unit, group in packs) and not ONE_UNIT.search(PACK_SPEC.sub("", text)):
        return False
    text = UNIT_SPEC.sub("", PACK_SPEC.sub("", text))
    if MULTI_ITEM.search(text):
        return False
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
        sku = offer.get("sku")
        if any(brand in original and (not isinstance(name, str) or brand not in name) for brand in PRODUCT_BRANDS):
            return False
        names = [name, sku, *(alias for alias in PRODUCT_ALIASES if isinstance(name, str) and alias in name)]
        for label in filter(None, names):
            text = re.sub(rf"(?<!\w){re.escape(label)}(?:을|를)?(?!\w)", "", text, flags=re.IGNORECASE)
        for brand in PRODUCT_BRANDS:
            if isinstance(name, str) and brand in name:
                text = re.sub(rf"(?<!\w){brand}(?!\w)", "", text)
    text = " ".join(IMMEDIATE.sub("", text).split()).strip()
    if asks_for_checkout and offer and re.fullmatch(
        r"(?:(?:네|좋아요|좋습니다)[,.! ]*)?(?:(?:이|그|같은) (?:조건으로|가격에|가격으로))?[,.! ]*", text
    ):
        return True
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


def persisted_offer(store, session, now, units):
    """Recover the newest still-valid offer for the original SDK task."""
    with store.connection() as db:
        row = db.execute(
            """SELECT ref, body FROM observation
               WHERE epoch='4' AND source='direct_offer' AND recorded_at BETWEEN ? AND ?
                 AND json_extract(body, '$.session') = ?
               ORDER BY recorded_at DESC, rowid DESC LIMIT 1""",
            (now - OFFER_SECONDS, now, session),
        ).fetchone()
    if row is None:
        return None
    ref, raw = row
    offer = json.loads(raw)
    if now >= offer["valid_until"]:
        return None
    name = offer.get("name") or next(
        (unit.get("name") for unit in units if isinstance(unit, dict) and unit.get("sku") == offer["sku"]),
        None,
    )
    return {**offer, "name": name or offer["sku"], "type": "shop_offer", "offer_id": ref, "currency": "credits"}


def requested_stock_sku(text, data, units):
    """Find one explicitly requested in-stock SKU without assuming interest in other stock."""
    if not isinstance(text, str) or not text.strip() or MULTI_ITEM.search(PACK_SPEC.sub("", text)):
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
        return sku if isinstance(sku, str) and sku in available and _pack_matches(text, available[sku].get("name")) else None
    explicit_codes = {code.casefold() for code in SKU_PATTERN.findall(text)}
    if explicit_codes:
        matches = [code for code, row in available.items()
                   if code.casefold() in explicit_codes and _pack_matches(text, row.get("name"))]
        return matches[0] if len(matches) == len(explicit_codes) == 1 else None
    brands = {brand for brand in PRODUCT_BRANDS if brand in text}
    matches = set()
    for code, row in available.items():
        name = row.get("name")
        if not _pack_matches(text, name):
            continue
        form_matches = isinstance(name, str) and all(
            word not in text or word in name for word in ("소스", "건면", "완제품", "즉석")
        )
        if form_matches and all(brand in name for brand in brands) and (
            name in text or any(alias in text and alias in name for alias in PRODUCT_ALIASES)
        ):
            matches.add(code)
    return next(iter(matches)) if len(matches) == 1 else None


def _pack_matches(text, name):
    def specs(value):
        # A forum link such as "#12 G3314c8d9" is a thread followed by a SKU, not 12 g.
        value = SKU_PATTERN.sub("", value)
        packs = {(weight, unit.lower(), count) for weight, unit, _, count, _, _ in PACK_SPEC.findall(value)}
        units = {(amount, unit.lower()) for amount, unit in UNIT_SPEC.findall(PACK_SPEC.sub("", value))}
        return packs, units

    requested_packs, requested_units = specs(text)
    if not requested_packs and not requested_units:
        return True
    if not isinstance(name, str):
        return False
    stocked_packs, stocked_units = specs(name)
    stocked_units.update((weight, unit) for weight, unit, _ in stocked_packs)
    return requested_packs <= stocked_packs and requested_units <= stocked_units


def requested_constraints(text, data):
    """Apply the buyer's stated grade and ceiling to the offer selection."""
    data = data if isinstance(data, dict) else {}
    text = text if isinstance(text, str) else ""
    grades = {grade.upper() for grade in AGREED_GRADE.findall(text)}
    grade = next(iter(grades)) if len(grades) == 1 else "conflict" if grades else None
    if data.get("grade") in ("A", "B", "C"):
        grade = data["grade"] if grade in {None, data["grade"]} else "conflict"
    ceilings = [int(value.replace(",", "")) for value in BUDGET_CEILING.findall(text)]
    if type(data.get("budget")) is int and data["budget"] >= 0:
        ceilings.append(data["budget"])
    return grade, min(ceilings, default=None)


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
                or min(cost, price) <= 0 or expiry is not None and (
                    type(expiry) not in (int, float) or not now < expiry < 4_102_444_800)):
            continue
        rows[unit] = row
    return tuple(sorted(rows.values(), key=lambda row: (row.get("expires_at") is None, row.get("expires_at") or 0, row["unit"])))


# 12/2: list-anchored prices ignored the market: 둥굴레차 B at 3,206 where it trades at 2,617 (+22%), 총각김치 C at
# 9,280 against 6,400 (+45%), while 크리넥스 A sat 17% under the market. The price now aims 2% under the same-grade
# market median both ways (down when we are dearer, up when we are leaving money), within the list cap and above
# cost, fees and margin.
MARKET_UNDERCUT_BPS = 200
# Price kinds that are not a registered campaign. 12/2 22:13-23:00: the new "market" kind was read as a campaign
# (prepare_offer looked up a campaign end, process_accepted_offer re-priced the unit) and every checkout of a SKU
# with a market price failed. Every comparison of kinds uses this one set.
EVERYDAY_KINDS = ("list", "market", "clearance")
C_GRADE_BPS = 6_400              # C grade: food with little shelf life left
STALE_AFTER = 12 * 3600          # in stock half a day without selling: 0.62 of list (12/3: was 24 h; storage 0.5%/h)
STALE_BPS = 6_200
LIQUIDATE_AFTER = 30 * 3600      # 30 h (was 48): 0.52 of list, below cost if need be. The purchase is spent either way;
LIQUIDATE_BPS = 5_200            # storage (0.5%/h) and grade decay only make waiting cost more.
# Round 4 closes Tue 12/8, 19:00 or 24:00 KST (planned for 19:00; see assortment.NO_RESTOCK_AFTER, which stops buying at
# 11:00). Stock left at the close is lost cash, so the shelf is marked down in two steps before it.
CLOSE_MARKDOWN_AFTER = 1797231600   # Mon 12/14 16:00 KST (was Tue 12/8 11:00; close moved to 12/14 23:59): every unit at the stale price (0.62 of list, still above cost)
CLOSE_OUT_AFTER = 1797246000        # Mon 12/14 20:00 KST (was Tue 12/8 15:00, then 20:00; close moved to 12/14 23:59):
                                    # every unit at liquidation (0.52 of list, below cost if need be)


def stale_age():
    return live.knob("stale_after_h") * 3600


def liquidate_age():
    return live.knob("liquidate_after_h") * 3600


def unit_age(row, now):
    """Seconds since the market supplied this unit, from its certificate."""
    cert = row.get("cert")
    inner = cert.get("cert") if isinstance(cert, dict) and isinstance(cert.get("cert"), dict) else cert
    supplied = inner.get("supplied_at") if isinstance(inner, dict) else row.get("supplied_at")
    return now - supplied if type(supplied) in (int, float) and supplied <= now else 0


BUNDLE_BPS = 500                # second item bought in the same conversation: 5% more (12/3 cash plan)
BUNDLE_SLOW_BPS = 1_000          # ...10% when that unit has been on the shelf STALE_AFTER or longer


def list_anchor_price(row, cost, market, now, *, competitive=None, loyal=False, goodwill=False, bundle=False,
                      usual=None):
    """Price a unit from its list price: 0.72 of list normally, 0.55 near food expiry, 3% less for a regular.

    A lower competitive market price wins when it still pays. The price is raised only as far as costs, fees and a
    small margin need, and never above 0.80 of list. Returns (price, kind) or (None, None) when no price pays."""
    regular = row["list_price"]
    expiry = row.get("expires_at")
    age = unit_age(row, now)
    stale_after, liquidate_after = stale_age(), liquidate_age()
    if now >= CLOSE_OUT_AFTER:
        age = max(age, liquidate_after)               # the close: a unit is worth only what it sells for today
    elif now >= CLOSE_MARKDOWN_AFTER:
        age = max(age, stale_after)
    clearance = (expiry is not None and expiry - now < CLEARANCE_SECONDS) or age >= liquidate_after
    if age >= liquidate_after:
        bps = LIQUIDATE_BPS
    elif clearance:
        bps = live.policy("clearance_bps", CLEARANCE_BPS)
    elif age >= stale_after:
        bps = STALE_BPS
    elif row.get("grade") == "C":
        bps = min(live.policy("list_target_bps", LIST_TARGET_BPS), C_GRADE_BPS)   # less time left, lower price
    else:
        bps = live.policy("list_target_bps", LIST_TARGET_BPS)
    target = regular * bps // 10_000
    rule = "list"
    median = live.market_price(row.get("sku"), row.get("grade"))
    if type(median) is int and median > 0:
        aim = median * (10_000 - MARKET_UNDERCUT_BPS) // 10_000
        if clearance or age >= stale_after:
            if aim < target:                     # stock we must move only ever goes lower
                target, rule = aim, "market"
        elif aim != target:
            target, rule = min(aim, regular * LIST_CAP_BPS // 10_000), "market"
    if type(competitive) is int and 0 < competitive < target:
        target = competitive
    if type(usual) is int and usual > target and not clearance and age < stale_after:
        # 12/3: a household's usual shop charges this (minus our 2-4% edge); we were selling 728 credits (median)
        # under it, 76k a day. It buys at that price anyway; take it, never above list.
        target = min(usual, regular - 1)
    if loyal or goodwill:
        # A customer who left unhappy last time gets 5% instead of the 3% regular discount, never both.
        target -= target * (GOODWILL_BPS if goodwill else LOYAL_BPS) // 10_000
    if bundle:
        bundle_bps = live.knob("bundle_bps")
        target -= target * (bundle_bps * 2 if age >= stale_after else bundle_bps) // 10_000
    cap = max(target, regular * LIST_CAP_BPS // 10_000)
    floor = 0 if clearance else cost + max(MIN_MARGIN, cost // 20)
    price = profitable_price(market, floor, max(1, target), cap)
    if price is None:
        return None, None
    return price, "clearance" if clearance else rule


def stock_price(row, campaign, retail, market=None, now=None, loyal=False, goodwill=False, bundle=False, usual=None):
    """Use a price only for the certified unit and grade to which it applies."""
    if (campaign and row["unit"] in campaign.get("unit_ids", ())
            and (not campaign.get("comparison") or row["grade"] == campaign["comparison"]["grade"])):
        cost = max(row["cost"], campaign.get("unit_costs", {}).get(row["unit"], row["cost"]))
        if market is not None and type(now) is int:
            # An advertised campaign never charges more than the everyday list-anchored price.
            anchored, kind = list_anchor_price(row, cost, market, now, loyal=loyal, goodwill=goodwill, bundle=bundle)
            if anchored is not None and anchored < campaign["price"]:
                return anchored, kind, cost
        return campaign["price"], campaign["event_ref"], cost
    terms = retail.get(row["unit"])
    matched = bool(terms and terms["sku"] == row["sku"] and terms["grade"] == row["grade"])
    if market is not None and type(now) is int:
        cost = max(row["cost"], terms["cost"]) if matched else row["cost"]
        competitive = terms["price"] if matched else None
        price, kind = list_anchor_price(row, cost, market, now, competitive=competitive, loyal=loyal,
                                        goodwill=goodwill, bundle=bundle, usual=usual)
        return price, kind or "list", cost
    if matched:
        price = terms["price"]
        if price is None or 0 < price < row["list_price"]:
            return price, "retail", max(row["cost"], terms["cost"])
    return row["list_price"], None, row["cost"]


def pays(market, price, cost, promotion):
    """A clearance sale only has to beat a total loss; every other sale has to beat its cost."""
    return market.net_sale(price) > (0 if promotion == "clearance" else cost)


def sellable_prices(store, market, *, inventory, observed_at, now, sku, grade=None, budget=None, loyal=False,
                    goodwill=False, min_expires_at=None, grades=None, bundle=False, usual=None):
    if not market.current(now) or not isinstance(sku, str) or not sku.isalnum() or grade not in {None, "A", "B", "C"}:
        return [], None
    rows = _inventory(inventory, observed_at, now, sku)
    reserved = set(store.reserved_units(tuple(row["unit"] for row in rows)))
    campaign = campaign_terms(store, market.epoch, [sku], now).get(sku)
    retail = current_retail_prices(store, market.epoch, now, market=market, rows=rows)
    candidates = []
    for row in rows:
        price, promotion, cost = stock_price(row, campaign, retail, market=market, now=now, loyal=loyal,
                                             goodwill=goodwill, bundle=bundle, usual=usual)
        if price is None and promotion == "retail" and type(budget) is int:
            ceiling = retail.get(row["unit"], {}).get("at_market_ceiling")
            high = min(row["list_price"], budget)
            if type(ceiling) is int:
                price = profitable_price(market, cost, max(1, ceiling + 1), high)
        expiry = row.get("expires_at")
        if min_expires_at is not None and expiry is not None and expiry < min_expires_at:
            continue                                  # the customer asked for more time left than this unit has
        if grades is not None and row["grade"] not in grades:
            continue
        if (price is not None and row["unit"] not in reserved and grade in {None, row["grade"]}
                and pays(market, price, cost, promotion)
                and (budget is None or type(budget) is int and price <= budget)):
            candidates.append((price, row, promotion, cost))
    return candidates, campaign


def prepare_offer(store, market, *, inventory, observed_at, now, session, sku, grade=None, budget=None,
                  forum_thread=None, loyal=False, goodwill=False, min_expires_at=None, grades=None, bundle=False,
                  usual=None):
    if not isinstance(session, str) or not 1 <= len(session) <= 240:
        return None
    store.expire_unsigned(now)
    store.release_stale_sales(now, live.knob("checkout_hold_s"))
    candidates, campaign = sellable_prices(store, market, inventory=inventory, observed_at=observed_at, now=now,
                                           sku=sku, grade=grade, budget=budget, loyal=loyal, goodwill=goodwill,
                                           min_expires_at=min_expires_at, grades=tuple(grades) if grades else None,
                                           bundle=bundle, usual=usual)
    if not candidates:
        return None
    price, first, promotion, _ = min(candidates, key=lambda candidate: candidate[0])
    campaign_end = (campaign["valid_until"] if promotion not in (None, "retail", *EVERYDAY_KINDS)
                    else market.closes_at)
    deadline = min(now + OFFER_SECONDS, market.closes_at, campaign_end)
    expiry = first.get("expires_at")
    if expiry is not None:
        deadline = min(deadline, int(expiry))
    if deadline <= now:
        return None
    offer = {"session": session, "sku": sku, "name": first.get("name") or sku, "price": price,
             "grade": first["grade"], "valid_until": deadline,
             "expires_at": expiry, "promotion": promotion, "loyal": bool(loyal), "goodwill": bool(goodwill),
             "list_price": first.get("list_price"), "bundle": bool(bundle)}
    if promotion == "retail":
        offer["retail_costs"] = {row["unit"]: cost for quoted, row, kind, cost in candidates
                                 if (quoted, kind, row["grade"]) == (price, promotion, first["grade"])}
    if type(forum_thread) is int and forum_thread > 0:
        offer["forum_thread"] = forum_thread
    key = sha256(json_text((market.epoch, now, offer)).encode("utf-8")).hexdigest()[:24]
    store.observe(market.epoch, "direct_offer", key, now, now, offer)
    return {"type": "shop_offer", "offer_id": key, "sku": sku, "name": first.get("name") or sku,
            "price": price, "currency": "credits", "quantity": 1, "grade": first["grade"],
            "valid_until": deadline, "expires_at": expiry, "list_price": first.get("list_price"),
            "loyal": bool(loyal), "goodwill": bool(goodwill), "promotion": promotion, "bundle": bool(bundle)}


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
        elif offer["promotion"] in EVERYDAY_KINDS:
            price, promotion, cost = offer["price"], offer["promotion"], row["cost"]
        else:
            price, promotion, cost = stock_price(row, period, {})
        expiry = row.get("expires_at")
        if (row["grade"] == offer["grade"] and (price, promotion) == (offer["price"], offer["promotion"])
                and pays(market, price, cost, promotion) and (offer["expires_at"] is None or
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

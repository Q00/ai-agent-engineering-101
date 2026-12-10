"""Prioritize distinct household needs and check official quotes before restocking."""

from collections import Counter, defaultdict
import json
from pathlib import Path
import time

from . import live
from .demand import category_of
from .campaign import campaign_terms, record_campaign_price
from .competition import RETAIL_SNAPSHOT_SECONDS, comparable_prices, profitable_price
from .forum_outreach import open_product_requests
from .opportunity import public_opportunity_inputs
from .policy import Item, Market, normalize
from .presence import demand_hints, forum_request_status


FAMILIES = (
    ("protein", ("계란", "특란", "달걀", "두부", "고등어", "가자미")),
    ("vegetables", ("콩나물", "시금치", "취나물", "쌈채소", "부추")),
    ("side_dish", ("총각김치", "배추김치", "깍두기")),
    ("staples", ("햅쌀", "쌀", "스파게티", "소면")),
    ("ready_meal", ("컵반", "떡볶이", "즉석밥", "냉동피자")),
    ("drinks", ("생수", "두유", "둥굴레차")),
    ("snacks", ("고구마스틱", "단팥빵", "사과")),
    ("household", ("세탁세제", "주방세제", "키친타올", "화장지")),
)
OWN_REPLENISH_LOOKBACK = 8 * 3600
# Round 4 closes Tuesday 12/8, 19:00 or 24:00 KST (user, 12/6); planned for 19:00, since stock left at the close is lost
# cash and the course grades credits at the close. Cutoffs from our own units 12/2-12/6 (228 with a known outcome): a
# restock of a SKU we sold in the prior 8 h sold within 12 h 88% / 6 h 80%, a new or slow SKU within 48 h 82%; a unit
# pays when P(sold) beats cost / (cost + margin) ~ 0.82, so new SKUs stop ~48 h before and restocks ~8 h before.
# 12/8 19:04: the round now closes Mon 12/14 23:59 KST (user). The approved wind-down keeps its offsets from the close
# (new SKUs -48 h, buying -8 h, stale price -8 h, liquidation -4 h), measured from 12/15 00:00; the late window is shut.
NO_NEW_SKU_AFTER = 1797087600    # Sun 12/13 00:00 KST (was Sun 12/6 19:00): only SKUs we sold in 8 h, or twice in 24 h
# 12/6: the 8 h window drops steady sellers after a quiet night (07-09 h: 8 SKUs left of 19 sold in 24 h), and a SKU
# out of stock can never sell again to come back. Units of a SKU sold twice in 24 h but not in 8 h sold like the 8 h
# ones (10 units: 89% within 6 h, median 1.6 h, +616 a unit at 12 h left), so they stay in the wind-down too.
WIND_DOWN_SALES_24H = 2
NO_RESTOCK_AFTER = 1797231600    # Mon 12/14 16:00 KST (was Tue 12/8 11:00): buy nothing
# 12/8 17:50, user-approved: the close is most likely 24:00. After 11:00 our 24 h settles fell 77 -> 67 and two shops
# passed us; our cash (290k) has no shop within +-30k, so a few thousand lost on unsold units moves no rank. Until 21:00
# only our top sellers (3+ settles in 24 h) come back, one unit and only when none is held, each costing at most 3,000
# (스파게티, 둥굴레차, 취나물, 생수 at 1.6-2.4k): at most ~12k can be left unsold at the close.
# 12/8 19:30: the wind-down left 12 units (8 of them stock nobody buys) and 5 SKUs a window refills slowly. While the
# shelf is under REBUILD_UNITS, up to REBUILD_EXTRA more SKUs a window may come in, only ones we sold in the last 24 h,
# and only while that window has spent under REBUILD_WINDOW_CAP (the normal cap is 50k): no slow stock, no cash burst.
REBUILD_UNITS = 30
REBUILD_EXTRA = 3
REBUILD_WINDOW_CAP = 30_000
LATE_RESTOCK_UNTIL = NO_RESTOCK_AFTER   # 12/8 late window (until 21:00) shut by the new close: no window
LATE_RESTOCK_SALES_24H = 3
LATE_RESTOCK_MAX_COST = 3000
MIN_RESTOCK_SHELF_SECONDS = 6 * 3600
# Demand model v2 (shop/buyer_model.py): a SKU households keep failing to find anywhere (forum "없다네요" posts)
UNMET_MIN_H = 0.1                # unmet asks per hour (2.4 a day) that make a SKU a candidate on their own
UNMET_MIN_SALES = 3              # ...if it is a real seller somewhere (24 h market sales), not a name match only
UNMET_CAPTURE = 0.2              # share of those unserved asks we expect to win when we hold the SKU
FAST_MOVER_SALES = 4             # market-wide settlements in the last hour that make a SKU a fast mover
# Stock is judged in days of cover (stock cost / our net sales per day), not units: leaders run 20-27 units across
# 8-12 SKUs with a day or less of cover, or 50-160 units across 21-69 SKUs that turn just as fast. A unit ceiling
# both starved best sellers and let slow ones pile up.
COVER_SOFT_DAYS = 1.0            # above this, no new SKUs unless the village is asking for them
COVER_HARD_DAYS = 1.5            # above this, only SKUs we sold in the last 24 h
MIN_EXPECTED_12H = 0.3           # expected sales of ours in 12 h below this: not worth a unit unless asked for
MIN_SHARE = 0.02                 # floor on our share of the market's sales of a SKU when estimating ours
# The shop bought 2.4x what it sold on 12/1-12/2: one-offs nobody buys (0-7 market sales a day) and 24 h food it had
# never sold. A new SKU now needs real market velocity, short-lived food needs our own sales, and stock has a ceiling.
NEW_SKU_MIN_SALES = 2            # rival settlements of the SKU in the last hour (about 48 a day) before we try it
MARKET_MIN_SALES_24H = 10        # 12/9: 탈취제 (1 sold market-wide in 24 h) came in at 15.5k, 검정찰보리·두유·그릭요거트
                                 # (1-4) too, and sat; a SKU we have not sold in 24 h needs this many market sales
SHORT_SHELF_HOURS = 48           # food that lives less than this is only restocked after we sold it ourselves
STOCK_SOFT_CAP = 24              # above this many units on hand, only replenish what we sold in the last 8 h
STOCK_HARD_CAP = 40              # at or above this, buy nothing until stock sells down
LIST_FLOOR_BPS = 7_000           # a lot is worth buying if it pays when sold at 0.70 of list
LIST_CAP_BPS = 7_800             # and never if it needs more than 0.78 of list


# Cash plan (12/3): storage costs 0.5% of cost an hour, about our whole margin in a day, and a wholesale window opens
# every ~20 minutes. Hold what sells before the next windows, not 12 hours of it; never buy a unit that earns little.
# stock target = our expected sales over live.knob("stock_hold_min"); a unit must leave live.knob("min_unit_profit")
FAST_DAY = 15                    # our own sales a day that make a SKU a staple: hold live.knob("fast_hold_units")
HOLD_MAX = 6                     # most units of one SKU a staple may hold (fast_hold_units is clamped to this)
STEADY_DAY = 5                   # a steady seller (5+ a day) always keeps 2 on the shelf
SURE_BUYER = 0.25                # one household this likely to buy a slow SKU from us in 12 h brings it back
PROMISE_P = 0.05                 # what a promise adds to the forecast (0 of 88 promised customers came back for it)


def will_restock(sku):
    """Whether restock will in fact bring this SKU in: a steady seller of ours, or one the household forecast says
    will sell from us. Only then may a customer be told "다음 도매 창에서 들여놓겠습니다" (12/3)."""
    if not isinstance(sku, str) or time.time() >= NO_RESTOCK_AFTER:
        return False
    if (live.own_sold().get(sku) or 0) >= STEADY_DAY:
        return True
    if time.time() >= NO_NEW_SKU_AFTER:
        return False                                  # wind-down: only what we already sell comes back
    fc = live.sku_forecast(sku)
    return ((fc.get("expected") or 0) * 100 >= live.knob("slow_rebuy_x100")
            or (fc.get("confident") or 0) >= SURE_BUYER)
C_MIN_SHELF_SECONDS = 24 * 3600
C_LIST_BPS = 6_400
VILLAGE_NEED_MIN = 0.08         # share of current village thinking a category needs before an untried SKU qualifies
VILLAGE_NEED_GAIN = 4            # score multiplier slope per unit of need share
PAYDAY_CAP_GAIN = 1.5            # payday and market day bring more households to town: allow more stock
BAD_WEATHER_CAP = 0.75           # rain or snow keeps far-off households home


def promise_allowed():
    """Whether a "we will stock it next window" promise can be kept: restock takes no new SKU at or above the hard
    days-of-cover limit, so no promise is made then (the ask is still recorded as demand)."""
    if time.time() >= NO_NEW_SKU_AFTER:
        return False                                  # wind-down: no new SKU comes in, so none is promised
    cover = live.cover_days()
    return cover is None or cover < COVER_HARD_DAYS


def stock_caps():
    """Stock ceilings from the approved policy, raised on payday or market day and lowered in bad weather."""
    soft = live.policy("stock_soft_cap", STOCK_SOFT_CAP)
    hard = live.policy("stock_hard_cap", STOCK_HARD_CAP)
    day = live.calendar()
    gain = PAYDAY_CAP_GAIN if day.get("payday") or day.get("market_day") else 1.0
    if any(word in str(day.get("weather") or "") for word in ("비", "눈", "폭우", "태풍")):
        gain *= BAD_WEATHER_CAP
    return int(soft * gain), int(hard * gain)


def need_weights(catalog):
    """{sku: share of current village thinking for the SKU's category}, from the live needs signal."""
    needs = live.needs()
    if not needs:
        return {}
    weights = {}
    for row in catalog:
        if not isinstance(row, dict) or not isinstance(row.get("sku"), str):
            continue
        text = f"{row.get('name') or ''} {row.get('category') or ''}"
        share = max((float(need.get("weight") or 0) for need in needs.values() if isinstance(need, dict)
                     and any(word.strip() and word.strip() in text for word in need.get("words") or ())), default=0)
        if share:
            weights[row["sku"]] = share
    return weights


def list_price_comparisons(regular):
    """Stand-in benchmarks from the list price when no two shops have sold this exact SKU and grade yet."""
    if type(regular) is not int or regular <= 0:
        return {}
    return {grade: {"grade": grade, "lowest": regular * bps // 10_000, "median": regular * bps // 10_000,
                    "sample": 0, "sellers": 0, "refs": [], "source": "list_price"}
            for grade, bps in (("A", 7_400), ("B", 7_000))}
PUBLIC_TRADE_CACHE = Path(__file__).resolve().parent.parent / ".runtime" / "retail-watch-ledger.json"


def market_demand(*, catalog, shops, ledger, posts, own_shop, now):
    """Combine deduplicated product sales and current public requests."""
    items, metadata = [], {}
    for row in catalog:
        if not isinstance(row, dict):
            continue
        sku, name, regular = (row.get(key) for key in ("sku", "name", "list_price"))
        if not isinstance(sku, str) or not sku.isalnum() or not isinstance(name, str) or type(regular) is not int:
            continue
        label = normalize(name)
        labels = [(family, tuple(word for word in words if normalize(word) in label))
                  for family, words in FAMILIES
                  if (family == "household") != (row.get("kind") == "food")]
        match = next(((family, words) for family, words in labels if words), None)
        if regular > 0:
            category = row.get("category")
            department = category.split(">")[0].strip() if isinstance(category, str) else ""
            family, words = match or (department or row.get("kind") or "other", ())
            items.append(Item(sku, (name, *words), family))
            metadata[sku] = (family, name, regular)
    sales, peer_stock = public_opportunity_inputs(
        ledger=ledger, shops=shops, skus=metadata, epoch="4", own_shop=own_shop, observed_at=now, now=now,
    )
    reports = [row for row in posts if isinstance(row, dict)]
    hints = Counter(hint.sku for hint in demand_hints(reports, items, round_number=4, now=now, limit=30))
    request_terms = defaultdict(dict)
    for post in reports:
        stamp, author, text, post_id = (post.get(key) for key in ("ts", "author", "text", "id"))
        if (post.get("role") != "buyer" or post.get("round") != 4 or type(stamp) not in (int, float)
                or not 0 <= now - stamp <= 1200 or not isinstance(author, str) or not author
                or not isinstance(text, str) or type(post_id) is not int):
            continue
        query = normalize(text[:2000])
        pending = forum_request_status(query)
        if pending is None:
            continue
        for _, words in FAMILIES:
            for word in words:
                if word in query and (stamp, post_id) > request_terms[word].get(author, (0, 0, False))[:2]:
                    request_terms[word][author] = (stamp, post_id, pending)
    by_sku = defaultdict(list)
    for sale in sales:
        by_sku[sale.sku].append(sale)
    by_product = {item.sku: len({author for word in item.aliases[1:]
                                for author, (_, _, pending) in request_terms[word].items() if pending}) for item in items}
    return metadata, by_sku, peer_stock, {sku: max(hints[sku], by_product[sku]) for sku in metadata}


def recent_trade_history(ledger, shop, now):
    """Retain recent evidence beyond the public endpoint's single 500-event page."""
    try:
        cache = json.loads(PUBLIC_TRADE_CACHE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ledger
    if (not isinstance(cache, dict) or cache.get("shop") != shop or type(cache.get("observed_at")) is not int
            or not 0 <= now - cache["observed_at"] <= RETAIL_SNAPSHOT_SECONDS
            or not isinstance(cache.get("sales"), list)):
        return ledger
    rows = {row["seq"]: row for row in cache["sales"] if isinstance(row, dict) and type(row.get("seq")) is int}
    rows.update((row["seq"], row) for row in ledger if isinstance(row, dict) and type(row.get("seq")) is int)
    return list(rows.values())


def assortment_plan(*, catalog, shops, ledger, posts, own_shop, now, limit=5, inquiries=(), sellable_units=None,
                    surge=()):
    """Replenish thin fast-selling lines and add verified gaps in assortment."""
    late = NO_RESTOCK_AFTER <= now < LATE_RESTOCK_UNTIL
    if now >= NO_RESTOCK_AFTER and not late:
        return []                                     # wind-down before the round closes: sell what is on the shelf
    if isinstance(shops, dict):
        shops = shops.get("shops")
    if not all(isinstance(rows, list) for rows in (catalog, shops, ledger, posts)):
        return []
    own = next((shop for shop in shops if isinstance(shop, dict) and shop.get("name") == own_shop), {})
    own_stock = own.get("stock", {})
    if not isinstance(own_stock, dict):
        return []
    held_total = sum(value for value in own_stock.values() if type(value) is int and value > 0)
    soft_cap, hard_cap = stock_caps()
    # 12/2: the ceiling blocked every purchase for 7.5 h while slow stock filled it, and eggs and spinach (our two
    # best sellers) ran out. Ceilings now only stop new SKUs; what we sold in the last 24 h is always replenished.
    cover = live.cover_days()
    if cover is not None:
        new_blocked = cover >= COVER_HARD_DAYS or held_total >= hard_cap * 2   # unit cap is only a far backstop now
        over_soft = cover >= COVER_SOFT_DAYS
    else:
        new_blocked, over_soft = held_total >= hard_cap, held_total >= soft_cap
    share = max(MIN_SHARE, live.market_share())
    village_need = need_weights(catalog)
    lift = live.demand_lift()
    catalog_rows = {row.get("sku"): row for row in catalog if isinstance(row, dict)}
    shelf_hours = {row.get("sku"): row.get("shelf_hours") for row in catalog if isinstance(row, dict)}
    ledger = recent_trade_history(ledger, own_shop, now)
    own_aliases = {own_shop, str(own.get("url") or "").rstrip("/")}
    sold_recently = {
        row["data"].get("sku", row["data"].get("item"))
        for row in ledger
        if isinstance(row, dict) and row.get("round") == 4 and row.get("kind") == "settle"
        and type(row.get("ts")) in (int, float) and 0 <= now - row["ts"] <= OWN_REPLENISH_LOOKBACK
        and isinstance(row.get("data"), dict) and not row["data"].get("sealed")
        and isinstance(row["data"].get("shop"), str) and row["data"]["shop"]
        and row["data"]["shop"].rstrip("/") in own_aliases
    }
    # the wind-down keeps only these: sold in 8 h (ledger), or WIND_DOWN_SALES_24H times in 24 h (own_sold, by name)
    wind_down_kept = set(sold_recently) | {s for s, n in live.own_sold().items()
                                    if type(n) is int and n >= WIND_DOWN_SALES_24H}
    # Our sales under earlier tunnel URLs do not match own_aliases; the dashboard's 24 h record by name does.
    sold_recently |= set(live.own_sold())
    metadata, by_sku, peer_stock, hints = market_demand(catalog=catalog, shops=shops, ledger=ledger, posts=posts,
                                                     own_shop=own_shop, now=now)
    public = defaultdict(list)
    for request in open_product_requests(posts, catalog, now=now):
        public[request.sku].append(request)
    # 12/3 audit: of 88 promises in 36 h, 0 promised customers came back and bought the item here. A promise adds
    # PROMISE_P to the household forecast of that SKU; it no longer bypasses restock's gates.
    promised = live.preorders(now)
    model = live.sku_demand()
    due = live.due_lift()
    slow = live.slow_skus()
    unmet = {sku for sku, row in model.items() if isinstance(row, dict)
             and (row.get("unmet_h") or 0) >= UNMET_MIN_H and (row.get("sales_24h") or 0) >= UNMET_MIN_SALES}
    private = defaultdict(list)
    for request in inquiries:
        if request.active and now < min(request.need_by, request.valid_until):
            private[request.sku].append(request)
    peer_units = {row.sku: row.units for row in peer_stock if row.shops_seen >= 3}
    factors = {row["sku"]: row["factor"] for row in surge if isinstance(row, dict)
               and isinstance(row.get("sku"), str) and type(row.get("factor")) in (int, float)
               and 1 <= row["factor"] <= 10}
    candidates = []
    for sku in (by_sku.keys() | (private.keys() & metadata.keys()) | (public.keys() & metadata.keys())
                | (unmet & metadata.keys())):
        if now >= NO_NEW_SKU_AFTER and sku not in wind_down_kept:
            continue
        if late and ((live.own_sold().get(sku) or 0) < LATE_RESTOCK_SALES_24H or own_stock.get(sku, 0)):
            continue
        events = by_sku.get(sku, [])
        family, name, regular = metadata[sku]
        sellers = len({event.shop for event in events})
        requests = max(hints[sku], len(public[sku]))
        # Units to hold = our expected sales of it over the next 12 h (market pace x our share), 1 to 3. The market
        # pace is the larger of the last hour and model v2's recency-weighted day; asks nobody served add a share.
        row_v2 = model.get(sku) if isinstance(model.get(sku), dict) else {}
        unmet_h = row_v2.get("unmet_h") or 0
        pace = max(len(events), row_v2.get("sales_h") or 0)
        expected = pace * 12 * share + unmet_h * 12 * UNMET_CAPTURE + (1 if sku in sold_recently else 0)
        strong = sku in unmet
        # how many to hold: what we expect to sell before the next couple of windows, not over 12 h
        hold_h = live.knob("stock_hold_min") / 60
        lean = pace * hold_h * share + unmet_h * hold_h * UNMET_CAPTURE
        target = 2 if lean >= 1 and (len(events) >= FAST_MOVER_SALES or sku in sold_recently) else 1
        # 12/3: staples (시금치·쌀·계란 ~20 a day) ran out with 1-2 held while 153k sat in stock nobody bought
        sold_day = live.own_sold().get(sku) or 0
        if sold_day >= FAST_DAY:
            target = max(target, min(HOLD_MAX, live.knob("fast_hold_units")))
        elif sold_day >= STEADY_DAY:
            target = max(target, 2)
        if late:
            target = 1
        forecast_rebuy = None
        if sku in slow and sold_day < STEADY_DAY and not (private[sku] or public[sku]):
            # 12/3: it sat a day or more unsold last time. No standing intent to buy it; it comes back only when the
            # household forecast says so: one named household is likely to buy it from us within 12 h (p >= 0.25),
            # or the households together are expected to buy enough of it (slow_rebuy_x100, tuned on the objective)
            fc = dict(live.sku_forecast(sku))
            fc["expected"] = (fc.get("expected") or 0) + (PROMISE_P if sku in promised else 0)
            if ((fc.get("expected") or 0) * 100 < live.knob("slow_rebuy_x100")
                    and (fc.get("confident") or 0) < SURE_BUYER):
                continue
            target, forecast_rebuy = 1, fc
        if (model and sku not in sold_recently and (live.own_sold().get(sku) or 0) == 0
                and (row_v2.get("sales_24h") or 0) < MARKET_MIN_SALES_24H):
            continue                     # whatever brought it here (a forum ask, village need, unmet asks)
        held = own_stock.get(sku, 0)
        hours = shelf_hours.get(sku)
        needed = village_need.get(sku, 0) >= VILLAGE_NEED_MIN and (hours is None or hours >= 168)
        if (expected < MIN_EXPECTED_12H and sku not in sold_recently
                and not (private[sku] or public[sku] or needed)):
            continue
        if sku not in sold_recently:
            # What a quarter of the village is thinking of buying (생활용품 23% on 12/2) may pass the soft ceiling,
            # never the hard one: it is long-lived and it is demand we do not serve at all yet. A promise to a
            # customer counts the same way (12/2 night: promises skipped the cash guard too, so they are only made
            # while new_blocked is off; see promise_allowed).
            keen = needed or strong
            if (new_blocked or over_soft and not keen
                    or type(hours) in (int, float) and hours < SHORT_SHELF_HOURS
                    or len(events) < NEW_SKU_MIN_SALES and not private[sku] and not keen):
                continue                 # a customer who asked us directly still counts, if the item keeps
        if (type(held) is not int or held >= max(3, target)
                or (sellers < 2 or len(events) < 3)
                and not (private[sku] or public[sku] or requests or needed or strong)):
            continue
        comparisons = {grade: values for grade, values in comparable_prices(ledger, shops, own_shop, now, sku).items()
                       if grade in ("A", "B")}
        if not comparisons:
            comparisons = list_price_comparisons(regular)
        # Start at the existing grade-specific retail benchmark and respect a buyer's stated ceiling on the drawn grade.
        benchmark = min(regular - 1, max(values["median"] for values in comparisons.values()))
        grade_prices = {grade: min(benchmark, values["median"] * 95 // 100) for grade, values in comparisons.items()}
        ceilings = {}
        for grade, price in grade_prices.items():
            budgets = [row.budget_per_unit for row in private[sku]]
            budgets.extend(row.budget if row.budget is not None else comparisons[grade]["median"]
                           for row in public[sku] if row.grade in {None, grade})
            if budgets:
                ceilings[grade] = min(regular - 1, comparisons[grade]["median"], max(budgets))
        if benchmark < 500:
            continue
        priority = 2 if private[sku] else 1 if public[sku] else 0
        requested_grades = tuple(ceilings) if priority else ()
        usable = held
        if requested_grades and sellable_units is not None:
            usable = sum(unit["sku"] == sku and unit["grade"] in requested_grades for unit in sellable_units)
        if usable >= target:
            continue
        peer = peer_units.get(sku, 0)
        demand = max(1, len(events)) + unmet_h * 6       # + asks nobody served over 6 h
        factor = factors.get(sku, 1)
        # What the village is thinking of buying right now lifts a SKU in its category (at most doubling it).
        score = ((demand + 2 * requests) * (target - usable) / ((1 + peer / demand) * factor)
                 * (1 + min(1.0, village_need.get(sku, 0) * VILLAGE_NEED_GAIN))
                 # the forecaster's view of this hour (time of day, weekday, weather, payday, market day)
                 * min(2.0, max(0.5, lift.get(category_of(catalog_rows.get(sku)), 1.0)))
                 # households due to buy this category in the next 2 h vs usual (v2; empty until it beats naive)
                 * due.get(category_of(catalog_rows.get(sku)), 1.0))
        candidates.append((score, {"sku": sku, "name": name, "family": family, "quantity": 1,
                                   "stock_target": target, "public_on_hand": held,
                                   "target_price": benchmark, "comparisons": comparisons,
                                   "observed_at": now, "settled": len(events), "sellers": sellers,
                                   "forum_requests": requests, "peer_units": peer, "priority": priority,
                                   "direct_requests": len(private[sku]), "request_price_ceiling": ceilings,
                                   "grade_prices": grade_prices, "request_grades": requested_grades,
                                   "supply_surge": factor, "proven": sku in sold_recently,
                                   "unmet_h": unmet_h, "due_lift": due.get(category_of(catalog_rows.get(sku))),
                                   "forecast_rebuy": forecast_rebuy}))
    candidates.sort(key=lambda item: (-item[1]["priority"], -item[0], item[1]["sku"]))
    chosen, families = [], set()
    for _, row in candidates:
        if row["priority"] or row["family"] not in families:
            chosen.append(row)
            families.add(row["family"])
    base = chosen[:max(0, min(5, limit))]
    if held_total < REBUILD_UNITS:
        # proven sellers only, and a second one of a family may come (계란 and 두부 are both "protein")
        taken = {row["sku"] for row in base}
        base += [dict(row, rebuild=True) for _, row in candidates
                 if row["proven"] and row["sku"] not in taken][:REBUILD_EXTRA]
    return base


def assortment_quote_terms(candidate, envelope, *, inventory, chain, now, previously_committed=0,
                           sellable_units=None, diagnostic=None):
    """Check the newly drawn unit and actual total before the kit signs a transfer."""
    def reject(reason):
        if diagnostic is not None:
            diagnostic["reason"] = reason

    body = envelope.get("body")
    if envelope.get("status") != 402 or not isinstance(body, dict):
        return reject("missing_quote")
    if inventory.get("round") != 4 or chain.get("from_round") != 4:
        return reject("round_changed")
    stamp, planned_at = envelope.get("observed_at"), candidate.get("observed_at")
    if any(type(value) is not int or not 0 <= now - value <= 180 for value in (stamp, planned_at)):
        return reject("stale_quote_or_plan")
    wallet, fee, network = inventory.get("balance"), chain.get("market_fee_bps"), chain.get("network_fee_credits")
    total, goods = body.get("total"), body.get("goods")
    price = candidate.get("target_price")
    if type(wallet) is not int or wallet < 0:
        return reject("wallet_balance_unavailable")
    if any(type(value) is not int or value < 0 for value in
           (fee, network, total, goods, price, previously_committed)) or fee > 10000 or network % 2:
        return reject("invalid_cost_or_fees")
    units = body.get("units")
    if (not isinstance(units, list) or len(units) != candidate.get("quantity")
            or len(units) != 1 or not isinstance(units[0], dict) or units[0].get("sku") != candidate.get("sku")
            or type(units[0].get("cost")) is not int or units[0]["cost"] <= 0):
        return reject("quote_stock_mismatch")
    unit = units[0]
    grade, expires = unit.get("grade"), unit.get("expires_at")
    # The wholesale draws the unit. A C-grade draw of a SKU we sell every day, with a day or more left, still sells
    # (priced at 0.64 of list); 34 refused draws on 12/1-12/2 were mostly our best sellers, out of stock meanwhile.
    c_ok = (grade == "C" and candidate.get("proven") and isinstance(expires, (int, float))
            and expires - now >= C_MIN_SHELF_SECONDS)
    if grade not in ("A", "B") and not c_ok:
        return reject("drawn_grade")
    if expires is not None and (type(expires) not in (int, float) or expires - now < MIN_RESTOCK_SHELF_SECONDS):
        return reject("short_shelf_life")
    posted = inventory.get("units")
    target = candidate.get("stock_target", 1)
    # 12/9-12/10: a staple's target is fast_hold_units (5); the old 1-3 bound refused every 계란 quote once it sold
    # 15 a day (17 refusals in 18 h, out 05:51-11:29 while customers were promised it)
    if not isinstance(posted, list) or type(target) is not int or not 1 <= target <= HOLD_MAX:
        return reject("stock_target_unverified")
    held = [row for row in posted if isinstance(row, dict) and row.get("sku") == candidate.get("sku")]
    grades = candidate.get("request_grades")
    qualifying = [row for row in held if not grades or row.get("grade") in grades]
    if grades and sellable_units is not None:
        unit_ids = {row["unit"] for row in sellable_units}
        qualifying = [row for row in qualifying if row.get("unit") in unit_ids]
    if len(held) >= max(3, target) or len(qualifying) >= target:
        return reject("stock_target_met")
    if now >= NO_RESTOCK_AFTER and total > LATE_RESTOCK_MAX_COST:
        return reject("late_restock_cost")          # 12/8 late window: cheap top sellers only
    comparison = candidate.get("comparisons", {}).get(grade)
    regular = unit.get("list_price")
    # 12/2: eggs, our best seller, were out 10 h: fresh draws come A grade, recent sales showed only B prices, and
    # every A draw was refused for "no comparable". An A unit sells at least at the B price.
    if comparison is None and grade == "A":
        comparison = candidate.get("comparisons", {}).get("B")
    if comparison is None and c_ok and type(regular) is int:
        comparison = {"grade": "C", "lowest": regular * C_LIST_BPS // 10_000, "median": regular * C_LIST_BPS // 10_000,
                      "sample": 0, "sellers": 0, "refs": [], "source": "list_price"}
    if not isinstance(comparison, dict) or type(regular) is not int or not isinstance(unit.get("unit"), str):
        return reject("no_same_grade_comparable")
    grade_prices = candidate.get("grade_prices", {})
    ceiling = candidate.get("request_price_ceiling", {}).get(grade)
    # a grade a customer asked us for directly is a condition; forum asks and our own promises are not
    if candidate.get("direct_requests") and ceiling is None:
        return reject("no_request_for_grade")
    # The supplier quote excludes the shop's own chain gas. Reserve a single-transfer fee
    # allowance using half of the published two-transfer standard.
    allowance = network // 2
    landed = total + allowance
    if not 0 < goods <= total or unit["cost"] != goods:
        return reject("quote_cost_mismatch")
    if landed + previously_committed > min(50_000, wallet // 100):
        return reject("reserve_or_window_cap")
    if candidate.get("rebuild") and landed + previously_committed > REBUILD_WINDOW_CAP:
        return reject("rebuild_window_cap")
    basis = Market("4", now, now + 15, now + 180, fee, allowance, wallet, 0, 0)
    # Customers judge against the list price. A market median below 0.70 of list no longer blocks a lot that pays
    # at 0.70 of list, and nothing is bought that needs more than 0.78 of list to pay.
    market_cap = comparison["median"] if grade in grade_prices else comparison["lowest"] - 1
    list_floor, list_cap = regular * LIST_FLOOR_BPS // 10_000, regular * LIST_CAP_BPS // 10_000
    maximum = min(regular - 1, list_cap, max(price, list_floor),
                  ceiling if ceiling is not None else max(price, list_floor), max(market_cap, list_floor))
    preferred = min(maximum, grade_prices.get(grade, maximum))
    price = profitable_price(basis, landed, preferred, maximum)
    if price is None:
        if diagnostic is not None:
            diagnostic.update({"grade": grade, "landed": landed, "price_ceiling": maximum})
        return reject("no_margin_at_market_price")
    if basis.net_sale(price) - landed < live.knob("min_unit_profit"):
        if diagnostic is not None:
            diagnostic.update({"grade": grade, "landed": landed, "price": price})
        return reject("thin_unit_profit")          # cash tied up and storage paid for a few hundred credits
    until = min(now + 3600, int(unit["expires_at"])) if unit.get("expires_at") else now + 3600
    return {"sku": unit["sku"], "unit": unit["unit"], "price": price, "total": total, "landed": landed,
            "comparison": comparison, "regular": regular, "valid_until": until}


def register_assortment_arrival(store, envelope, terms, *, inventory, chain, now):
    """Bind the tested sale price only to the actual paid and delivered unit."""
    quote = envelope["body"]["quote"]
    if (store.operation_status(f"supply:{quote}") != "settled" or not isinstance(inventory, dict)
            or inventory.get("round") != 4):
        return False
    if not any(row.get("unit") == terms["unit"] and row.get("sku") == terms["sku"]
               and row.get("grade") == terms["comparison"]["grade"] for row in inventory.get("units", [])):
        return False
    active = campaign_terms(store, "4", [terms["sku"]], now).get(terms["sku"])
    if active:
        # Keep every unit and the expiry behind any existing public promise.
        if (active["price"] != terms["price"] or active["valid_until"] > terms["valid_until"]
                or active.get("comparison", {}).get("grade") != terms["comparison"]["grade"]):
            return False
        expires_at = active["valid_until"]
        costs = dict(active["unit_costs"])
    else:
        expires_at = terms["valid_until"]
        costs = {}
    costs[terms["unit"]] = terms.get("landed", terms["total"])
    market = Market("4", now, now + 15, expires_at, chain["market_fee_bps"],
                    chain["network_fee_credits"] // 2, inventory["balance"], 0, 0)
    return record_campaign_price(
        store, market, now=now, event_ref=f"assortment:{quote}", sku=terms["sku"],
        regular_price=terms["regular"], price=terms["price"], landed_cost=costs[terms["unit"]],
        valid_until=expires_at, unit_ids=list(costs), comparison=terms["comparison"], unit_costs=costs,
    )


def reconcile_window_payment(store, operation, shop, window, pay, now):
    report = {"action": "pending_supply", "operation_id": operation}
    transfer = store.observation("4", "supply_transfer", operation, now)
    if not transfer:
        failure = store.observation("4", "supply_wallet_error", operation, now) or {}
        return {**report, "reason": "transfer_hash_unknown", "wallet_error": failure.get("type")}
    envelope = store.observation("4", "supply_quote", operation, now)
    if (not envelope or transfer.get("shop") != shop
            or operation != f"supply:{envelope['body']['quote']}"
            or transfer["confirmation"]["quote"] != envelope["body"]["quote"]):
        return {**report, "reason": "original_quote_unavailable"}
    key = f"confirm:{shop}:{window['opens_at']}:{operation}"
    if not store.claim_work("4", "restock", key, now, 240):
        return {**report, "reason": "confirmation_already_requested"}
    # The registered pay adapter reuses this operation's saved confirmation even after quote expiry.
    result = pay(envelope)
    if store.operation_status(operation) == "settled":
        return {"action": "supply_reconciled", "operation_id": operation}
    return {**report, "reason": "confirmation_not_verified", "status": result.get("status")}


def fill_open_window(candidates, store, *, shop, window, quote, pay, inventory, chain, expected_open=None,
                     reconcile=None, offerable_stock=None):
    """Use the forged tool's verified I/O to execute one bounded restock pass."""
    now = int(time.time())
    start = window()
    # A call that lands up to EARLY_CALL_SECONDS before the window opens waits for it instead of losing the window.
    for _ in range(EARLY_CALL_SECONDS // 2):
        if _open(start, now, opens=expected_open) or not _about_to_open(start, now):
            break
        time.sleep(2)
        now, start = int(time.time()), window()
    if not _open(start, now, opens=expected_open):
        return {"action": "closed"}
    pending = store.pending_supply_operation("4", shop)
    if pending:
        recovery = reconcile(pending) if reconcile else reconcile_window_payment(store, pending, shop, start, pay, now)
        if recovery["action"] != "supply_reconciled":
            return recovery
        now = int(time.time())
        if not _open(window(), now, opens=start["opens_at"]):
            return recovery
    if callable(candidates):
        plan = candidates()
        if not plan.get("ok"):
            return {"action": "assortment_unavailable", "status": plan.get("status"), "path": plan.get("path"),
                    "error": plan.get("error")}
        candidates = plan["candidates"]
    now = int(time.time())
    fee = chain()
    if not isinstance(fee, dict) or fee.get("from_round") != 4:
        return {"action": "chain_unavailable"}
    now = int(time.time())
    if not _open(window(), now, opens=start["opens_at"]):
        return {"action": "closed"}
    slot = f"{shop}:{start['opens_at']}"
    lease = store.claim_work("4", "restock", slot, now, 240)
    if not lease:
        return {"action": "already_started"}
    committed, arrivals, checked = 0, [], []
    interrupted = None
    for candidate in candidates[:5]:
        if not _open(window(), int(time.time()), opens=start["opens_at"]):
            break
        sku = candidate["sku"]
        result = quote(sku, candidate["quantity"])
        if result.get("status") == 429:
            wait = result.get("body", {}).get("wait")
            if type(wait) not in (int, float) or not 0 < wait <= 12:
                break
            time.sleep(wait + 0.25)
            if not _open(window(), int(time.time()), opens=start["opens_at"]):
                break
            result = quote(sku, candidate["quantity"])
        status = result.get("status")
        if status != 402:
            checked.append({"sku": sku, "action": "quote_unavailable"})
            if status is None or status >= 500:
                interrupted = "quote_service_unavailable"
                break
            if status == 429:
                break
            continue
        current_inventory = inventory()
        if not isinstance(current_inventory, dict):
            interrupted = "inventory_unavailable"
            break
        at = int(time.time())
        sellable = offerable_stock(current_inventory, fee, at, {sku}) if offerable_stock and candidate.get("request_grades") else None
        if not _open(window(), int(time.time()), opens=start["opens_at"]):
            break
        diagnostic = {}
        terms = assortment_quote_terms(candidate, result, inventory=current_inventory, chain=fee,
                                       now=int(time.time()), previously_committed=committed,
                                       sellable_units=sellable, diagnostic=diagnostic)
        if terms is None:
            checked.append({"sku": sku, "action": "quote_rejected", **diagnostic})
            continue
        paid = pay(result)
        if not paid.get("ok"):
            detail = paid.get("result") or {}
            operation = f"supply:{result['body']['quote']}" if result["body"].get("quote") else None
            return {"action": detail.get("action", "payment_not_confirmed"), "arrivals": arrivals,
                    "checked": checked, "sku": sku, "status": paid.get("status"), "error": paid.get("error"),
                    "operation_id": operation, "wallet_error": detail.get("wallet_error")}
        committed += terms.get("landed", terms["total"])
        registered = register_assortment_arrival(store, result, terms, inventory=inventory(),
                                                chain=fee, now=int(time.time()))
        arrivals.append({"sku": sku, "name": candidate["name"], "grade": terms["comparison"]["grade"],
                         "price": terms["price"] if registered else None, "cost": terms["total"]})
        if candidate.get("forecast_rebuy"):
            # scored 12 h later by dashboard_watch.forecast_rebuy_hits (sold by us or not)
            fc = candidate["forecast_rebuy"]
            live.record_decision({"ts": int(time.time()), "kind": "forecast_rebuy", "sku": sku,
                                  "expected": fc.get("expected"), "confident": fc.get("confident"),
                                  "buyers": [b for b, _ in (fc.get("top") or [])[:3]]})
    if interrupted and not arrivals:
        store.finish_work("4", "restock", slot, lease, int(time.time()))
        return {"action": interrupted, "arrivals": arrivals, "checked": checked}
    return {"action": "checked", "arrivals": arrivals, "checked": checked, "committed": committed}


EARLY_CALL_SECONDS = 20


def _about_to_open(window, now):
    if not isinstance(window, dict) or window.get("round") != 4 or window.get("open"):
        return False
    start = window.get("opens_at")
    return type(start) is int and 0 < start - now <= EARLY_CALL_SECONDS


def _open(window, now, *, opens=None):
    if not isinstance(window, dict):
        return False
    if window.get("round") != 4 or window.get("open") is not True:
        return False
    stamp, start, close = (window.get(key) for key in ("now", "opens_at", "closes_at"))
    return (all(type(value) is int for value in (stamp, start, close)) and abs(now - stamp) <= 10
            and start <= stamp <= close - 25 and (opens is None or start == opens))

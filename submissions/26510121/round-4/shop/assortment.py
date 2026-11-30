"""Prioritize distinct household needs and check official quotes before restocking."""

from collections import Counter, defaultdict
from statistics import median_low
import time

from .campaign import campaign_terms, record_campaign_price
from .competition import comparable_prices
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
MIN_RESTOCK_SHELF_SECONDS = 6 * 3600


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
        if match and regular > 0:
            family, words = match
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


def assortment_plan(*, catalog, shops, ledger, posts, own_shop, now, limit=5):
    """Replenish thin fast-selling lines and add verified gaps in assortment."""
    if isinstance(shops, dict):
        shops = shops.get("shops")
    if not all(isinstance(rows, list) for rows in (catalog, shops, ledger, posts)):
        return []
    own = next((shop for shop in shops if isinstance(shop, dict) and shop.get("name") == own_shop), {})
    own_stock = own.get("stock", {})
    if not isinstance(own_stock, dict):
        return []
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
    metadata, by_sku, peer_stock, hints = market_demand(catalog=catalog, shops=shops, ledger=ledger, posts=posts,
                                                     own_shop=own_shop, now=now)
    peer_units = {row.sku: row.units for row in peer_stock if row.shops_seen >= 3}
    candidates = []
    for sku, events in by_sku.items():
        family, name, regular = metadata[sku]
        sellers = len({event.shop for event in events})
        requests = hints[sku]
        target = 3 if sku in sold_recently and (len(events) >= 4 or requests >= 2) else 1
        held = own_stock.get(sku, 0)
        if (type(held) is not int or held >= target or (sellers < 2 or len(events) < 3) and not requests):
            continue
        benchmark = min(regular, median_low(event.price for event in events)) - 1
        comparisons = {grade: values for grade, values in comparable_prices(ledger, shops, own_shop, now, sku).items()
                       if grade in ("A", "B")}
        if benchmark < 500 or not comparisons:
            continue
        peer = peer_units.get(sku, 0)
        score = (len(events) + 3 * requests) * (target - held) / (1 + peer / len(events))
        candidates.append((score, {"sku": sku, "name": name, "family": family, "quantity": 1,
                                   "stock_target": target, "public_on_hand": held,
                                   "target_price": benchmark, "comparisons": comparisons,
                                   "observed_at": now, "settled": len(events), "sellers": sellers,
                                   "forum_requests": requests, "peer_units": peer}))
    candidates.sort(key=lambda item: (-item[0], item[1]["sku"]))
    chosen = {}
    for _, row in candidates:
        chosen.setdefault(row["family"], row)
    return list(chosen.values())[:max(0, min(5, limit))]


def assortment_quote_terms(candidate, envelope, *, inventory, chain, now, previously_committed=0):
    """Check the newly drawn unit and actual total before the kit signs a transfer."""
    body = envelope.get("body")
    if envelope.get("status") != 402 or not isinstance(body, dict):
        return None
    if inventory.get("round") != 4 or chain.get("from_round") != 4:
        return None
    stamp, planned_at = envelope.get("observed_at"), candidate.get("observed_at")
    if any(type(value) is not int or not 0 <= now - value <= 180 for value in (stamp, planned_at)):
        return None
    wallet, fee, network = inventory.get("balance"), chain.get("market_fee_bps"), chain.get("network_fee_credits")
    total, goods = body.get("total"), body.get("goods")
    price = candidate.get("target_price")
    if any(type(value) is not int or value < 0 for value in
           (wallet, fee, network, total, goods, price, previously_committed)) or fee > 10000 or network % 2:
        return None
    units = body.get("units")
    if (not isinstance(units, list) or len(units) != candidate.get("quantity")
            or not all(isinstance(unit, dict) and unit.get("sku") == candidate.get("sku")
                       and unit.get("grade") in ("A", "B") and type(unit.get("cost")) is int and unit["cost"] > 0
                       and not (unit.get("expires_at") is not None and (
                           type(unit["expires_at"]) not in (int, float)
                           or unit["expires_at"] - now < MIN_RESTOCK_SHELF_SECONDS))
                       for unit in units)):
        return None
    posted = inventory.get("units")
    target = candidate.get("stock_target", 1)
    if (not isinstance(posted, list) or type(target) is not int or not 1 <= target <= 3
            or sum(isinstance(unit, dict) and unit.get("sku") == candidate.get("sku") for unit in posted) >= target):
        return None
    if len(units) != 1:
        return None
    unit = units[0]
    comparison = candidate.get("comparisons", {}).get(unit["grade"])
    regular = unit.get("list_price")
    if not isinstance(comparison, dict) or type(regular) is not int or not isinstance(unit.get("unit"), str):
        return None
    price = min(regular - 1, price, comparison["lowest"] - 1)
    net = price - price * fee // 10000 - network // 2
    if not (0 < total and total + previously_committed <= min(50_000, wallet // 100)
            and unit["cost"] == goods and goods <= total < net and price > 0):
        return None
    until = min(now + 3600, int(unit["expires_at"])) if unit.get("expires_at") else now + 3600
    return {"sku": unit["sku"], "unit": unit["unit"], "price": price, "total": total,
            "comparison": comparison, "regular": regular, "valid_until": until}


def register_assortment_arrival(store, envelope, terms, *, inventory, chain, now):
    """Bind the tested sale price only to the actual paid and delivered unit."""
    quote = envelope["body"]["quote"]
    if store.operation_status(f"supply:{quote}") != "settled" or inventory.get("round") != 4:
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
    costs[terms["unit"]] = terms["total"]
    market = Market("4", now, now + 15, expires_at, chain["market_fee_bps"],
                    chain["network_fee_credits"] // 2, inventory["balance"], 0, 0)
    return record_campaign_price(
        store, market, now=now, event_ref=f"assortment:{quote}", sku=terms["sku"],
        regular_price=terms["regular"], price=terms["price"], landed_cost=terms["total"],
        valid_until=expires_at, unit_ids=list(costs), comparison=terms["comparison"], unit_costs=costs,
    )


def fill_open_window(candidates, store, *, shop, window, quote, pay, inventory, chain):
    """Use the forged tool's verified I/O to execute one bounded restock pass."""
    now = int(time.time())
    start = window()
    if not _open(start, now):
        return {"action": "closed"}
    if not store.claim_work("4", "restock", f"{shop}:{start['opens_at']}", now, 240):
        return {"action": "already_started"}
    if any(row["epoch"] == "4" and row["kind"] == "supply" and row["scope"] == shop
           for row in store.pending_operations(limit=100)):
        return {"action": "pending_supply"}
    fee = chain()
    if not fee:
        return {"action": "chain_unavailable"}
    committed, arrivals, checked = 0, [], []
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
        if result.get("status") != 402:
            checked.append({"sku": sku, "action": "quote_unavailable"})
            if result.get("status") == 429:
                break
            continue
        terms = assortment_quote_terms(candidate, result, inventory=inventory(), chain=fee,
                                       now=int(time.time()), previously_committed=committed)
        if terms is None:
            checked.append({"sku": sku, "action": "quote_rejected"})
            continue
        paid = pay(result)
        if not paid.get("ok"):
            return {"action": "payment_not_confirmed", "arrivals": arrivals, "checked": checked,
                    "sku": sku, "status": paid.get("status"), "error": paid.get("error")}
        committed += terms["total"]
        registered = register_assortment_arrival(store, result, terms, inventory=inventory(),
                                                chain=fee, now=int(time.time()))
        arrivals.append({"sku": sku, "name": candidate["name"], "grade": terms["comparison"]["grade"],
                         "price": terms["price"] if registered else None, "cost": terms["total"]})
    return {"action": "checked", "arrivals": arrivals, "checked": checked, "committed": committed}


def _open(window, now, *, opens=None):
    if window.get("round") != 4 or window.get("open") is not True:
        return False
    stamp, start, close = (window.get(key) for key in ("now", "opens_at", "closes_at"))
    return (all(type(value) is int for value in (stamp, start, close)) and abs(now - stamp) <= 10
            and start <= stamp <= close - 25 and (opens is None or start == opens))

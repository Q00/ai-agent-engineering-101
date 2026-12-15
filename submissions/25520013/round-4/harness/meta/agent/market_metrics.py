"""Public settle metrics and conservative matching to shop demand rows."""
from bisect import bisect_left, bisect_right
from collections import defaultdict
from math import sqrt
from numbers import Real

OURS = "lee-sungsoo"
HOST = "<shop-public-url>"
HOUR = 3600
FOLLOWUP = 2 * HOUR
REASONS = ("stockout", "offered_checkout", "offered_no_checkout", "not_carried", "unclassified")


def ours(data):
    shop = str(data.get("shop") or "")
    return shop == OURS or HOST in shop


def buy_id(data):
    return data.get("buyer") or data.get("customer")


def finite_amount(data):
    amount = data.get("amount")
    return amount if isinstance(amount, Real) and 0 <= amount < float("inf") else None


def settlements(events):
    buyers = {data.get("order"): buy_id(data) for e in events
              if e.get("kind") == "order" and (data := e.get("data") or {}).get("order") and buy_id(data)}
    seen = set()
    for e in sorted(events, key=lambda row: (row["ts"], row["seq"])):
        if e.get("kind") != "settle" or e["seq"] in seen:
            continue
        seen.add(e["seq"])
        d = e.get("data") or {}
        yield (e["ts"], ours(d), buy_id(d) or buyers.get(d.get("order")), d.get("sku"), finite_amount(d))


def shares(rows, end, hours):
    window = [r for r in rows if end - hours * HOUR <= r[0] < end]
    n, mine = len(window), sum(r[1] for r in window)
    share = mine / n if n else None
    amount = [(r[1], r[-1]) for r in window if r[-1] is not None]
    total = sum(a for _, a in amount)
    revenue = sum(a for us, a in amount if us)
    ratio = revenue / total if total else None
    m = len(amount)
    # Delta-method standard error of the ratio of mean our revenue to mean total revenue.
    variance = m / (m - 1) * sum((a * (int(us) - ratio)) ** 2 for us, a in amount) if ratio is not None and m > 1 else None
    return {
        "count": {"ours": mine, "total": n, "share": share,
                  "se": sqrt(share * (1 - share) / n) if n else None},
        "revenue": {"ours": revenue, "total": total, "share": ratio,
                    "se": sqrt(variance) / total if variance is not None else None,
                    "visible": m, "unpriced": n - m},
    }


def unique_buyers(rows, end, coverage_start):
    cut = (end - 1200) // HOUR * HOUR + 1200
    out = []
    while cut - 3 * HOUR >= coverage_start:
        ours_set, market_set = set(), set()
        unknown = 0
        for ts, us, buyer, _, _ in rows:
            if cut - 3 * HOUR <= ts < cut:
                if buyer:
                    market_set.add(buyer)
                    if us:
                        ours_set.add(buyer)
                elif us:
                    unknown += 1
        out.append({"end": cut, "ours": len(ours_set), "market": len(market_set), "ours_unlinked": unknown})
        cut -= HOUR
    return out[::-1]


def classify(row, sku, carried):
    offered = row.get("skus_offered") or []
    if sku in offered:
        signed = row.get("order_signed") and offered[0] == sku
        return "offered_checkout" if signed else "offered_no_checkout"
    stock = (row.get("q") or {}).get(sku)
    if stock == 0:
        return "stockout" if carried else "not_carried"
    return "unclassified"


def lost_sales(rows, inquiries, carried, end):
    grouped = defaultdict(list)
    own_sale, own_sku = defaultdict(list), defaultdict(list)
    audience = 0
    mature = end - FOLLOWUP
    oldest = mature - 3 * HOUR
    for d in inquiries:
        ts = d.get("ts", 0)
        if oldest <= ts <= mature and d.get("from"):
            audience += 1
        if oldest <= ts < end and d.get("from"):
            grouped[str(d["from"])].append(d)
    for ts, us, buyer, sku, _ in rows:
        if us and buyer and oldest <= ts < end:
            own_sale[buyer].append(ts)
            if sku:
                own_sku[buyer, sku].append(ts)
    for entries in grouped.values():
        entries.sort(key=lambda d: d["ts"])

    result = {label: {"count": 0, "amount": 0, "unpriced": 0} for label in REASONS}
    used = set()
    # Match exact SKU links first, then keep buyer-only links in an unclassified bucket.
    sold_elsewhere = [r for r in rows if not r[1] and r[2] and oldest <= r[0] < end]
    def exact_link(row):
        ts, _, buyer, sku, _ = row
        return bool(sku and any(ts - FOLLOWUP <= d["ts"] <= ts
                               and (sku in (d.get("q") or {}) or sku in (d.get("skus_offered") or []))
                               for d in grouped.get(buyer, [])))
    for ts, us, buyer, sku, amount in sorted(sold_elsewhere, key=lambda r: not exact_link(r)):
        exact = exact_link((ts, us, buyer, sku, amount))
        eligible = []
        for d in grouped.get(buyer, []):
            t = d["ts"]
            if not (ts - FOLLOWUP <= t <= ts):
                continue
            if exact and sku not in (d.get("q") or {}) and sku not in (d.get("skus_offered") or []):
                continue
            eligible.append(d)
        if not eligible:
            continue
        d = eligible[-1]
        if d["ts"] > mature or id(d) in used:
            continue
        # If this buyer settled the same item with us too, conversion is ambiguous.
        owns = own_sku[buyer, sku] if exact else own_sale[buyer]
        if bisect_right(owns, d["ts"] + FOLLOWUP) > bisect_left(owns, d["ts"]):
            continue
        label = classify(d, sku, sku in carried and carried[sku] <= d["ts"]) if exact else "unclassified"
        entry = result[label]
        entry["count"] += 1
        entry["amount"] += amount if amount is not None else 0
        entry["unpriced"] += amount is None
        used.add(id(d))
    return {"from": oldest, "to": mature, "mature_inquiries": audience,
            "telemetry_rows": sum("q" in d for group in grouped.values() for d in group if d["ts"] <= mature),
            "by_reason": result}


def observed_assortment(book, events):
    carried = {}
    def record(sku, ts):
        if sku and ts:
            carried[sku] = min(ts, carried.get(sku, ts))
    for b in book:
        for label in ("bought", "sold", "expired"):
            for row in b.get(label) or []:
                record(row.get("sku"), row.get("supplied_at") or b.get("ts"))
    for e in events:
        d = e.get("data") or {}
        if e.get("kind") in ("settle", "supply") and ours(d):
            record(d.get("sku"), e["ts"])
    return carried


def measure_market(events, inquiries, book, end, coverage_start):
    rows = list(settlements(events))
    return {
        "shares": {f"{h}h": shares(rows, end, h) for h in (3, 12)
                   if coverage_start <= end - h * HOUR},
        "unique_buyers": unique_buyers(rows, end, coverage_start),
        "lost_sales": lost_sales(rows, inquiries, observed_assortment(book, events), end)
        if coverage_start <= end - 3 * HOUR - FOLLOWUP else None,
        "as_of": end,
    }

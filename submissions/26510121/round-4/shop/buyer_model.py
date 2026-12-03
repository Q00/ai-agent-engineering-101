"""Demand model v2: what every household in the market wants, not only what our shop sold.

Three pieces, all fitted on public data from every shop (the ledger's settlements and the buyer forum):

1. Unmet demand. Sales only show what was on some shelf; a post like "세탁세제 찾았는데 다 없다네요" is demand
   that no shop served (censored demand). Item words in such posts are mapped to catalog SKUs whose names carry the
   word, each ask split across those SKUs in proportion to their market sales (+1, so unsold SKUs get a share).

2. SKU rates. Market sales per hour of every SKU, exponentially weighted (6 h half-life) so a SKU that just started
   selling counts at once, plus its unmet asks per hour.

3. Households. For every buyer and category: the purchase times across all shops. A household buys the category
   at a steady rate of one per its mean gap (its own gaps, shrunk toward the category's median gap), while it is
   still active: once it has gone longer than its gap without buying, the chance it is still shopping for it decays
   with half its gap as the time constant. That gives each household's probability of buying the category in the
   next 2 h, and summed, the category's expected buyers.

   Backtest on 12/2 (hourly origins over 24 h, 2 h horizon, error in buyers per category): Weibull k=2 without
   dropout 29.2 (it called every lapsed household certain and predicted 5x the buyers); this model 1.49 against
   1.81 for "the last 2 h again", total predicted / actual 0.95.

Every forecast of (3) is scored after its 2 h are over against a naive baseline (the last 2 h repeated), so the
dashboard shows whether the household model actually predicts better before anything leans on it harder.
"""
from collections import defaultdict
import math
import re
import statistics

from . import lexicon
from .demand import category_of

HOUR = 3600
HORIZON = 2 * HOUR
HALF_LIFE = 6 * HOUR
SESSION = 30 * 60              # purchases closer than this are one shopping trip
MIN_GAP, MAX_GAP, DEFAULT_GAP = 2 * HOUR, 96 * HOUR, 24 * HOUR
DROPOUT_START = 1.0            # gaps without a purchase before we doubt the household still buys it
DROPOUT_SCALE = 0.5            # gaps: time constant of that doubt

ITEM_WORDS = (
    "계란", "달걀", "두부", "우유", "두유", "요거트", "치즈", "버터",
    "쌀", "햅쌀", "찹쌀", "현미", "잡곡", "라면", "국수", "소면", "스파게티", "파스타", "즉석밥", "컵반", "떡볶이",
    "식빵", "단팥빵", "빵", "시리얼", "과자", "고구마스틱",
    "김치", "총각김치", "배추김치", "깍두기", "반찬", "된장", "고추장", "간장", "참기름", "식용유", "설탕", "소금",
    "시금치", "콩나물", "취나물", "쌈채소", "부추", "양파", "감자", "고구마", "대파", "당근", "버섯", "채소",
    "사과", "배", "귤", "바나나", "딸기", "과일",
    "고기", "삼겹살", "소고기", "돼지고기", "닭고기", "사태", "생선", "고등어", "가자미", "갈치", "오징어", "멸치",
    "생수", "커피", "둥굴레차", "녹차", "주스",
    "세탁세제", "주방세제", "섬유유연제", "수세미", "청소포", "키친타올", "화장지", "휴지", "물티슈",
    "칫솔", "치약", "샴푸", "린스", "비누", "바디워시", "생리대", "기저귀", "건전지", "수첩",
)
NOT_FOUND = re.compile(r"없(?:다|어|고|대|네|는|더|었)|품절|못\s*(?:샀|구|찾)|빈손|재고가\s*없|안\s*팔")


def _decay(age):
    return 0.5 ** (age / HALF_LIFE)


def unmet_asks(posts, catalog, sales_by_sku, now, *, window=24 * HOUR):
    """({word: asks}, {sku: weighted asks}) from buyer posts in the window that report not finding an item."""
    names = {row["sku"]: row.get("name") or "" for row in catalog
             if isinstance(row, dict) and isinstance(row.get("sku"), str)}
    # the word must end a word of the name: "햅쌀" holds 쌀, "칫솔꽂이" (a holder) does not hold 칫솔
    vocabulary = {*ITEM_WORDS, *lexicon.GROUPS}
    # a head word is held by a name carrying any word of its group ("쌈채소" by 상추 too)
    patterns = {word: re.compile("(?:" + "|".join(map(re.escape, lexicon.GROUPS.get(word, (word,)))) + r")(?![가-힣])")
                for word in vocabulary}
    holders = {word: [sku for sku, name in names.items() if patterns[word].search(name)] for word in vocabulary}
    words, skus = defaultdict(int), defaultdict(float)
    for post in posts:
        text = post.get("text") if isinstance(post, dict) else None
        if (not isinstance(text, str) or post.get("role") != "buyer" or post.get("thread") is not None
                or type(post.get("ts")) not in (int, float) or not 0 <= now - post["ts"] <= window
                or not NOT_FOUND.search(text)):
            continue
        flat = re.sub(r"\s+", "", text[:2000])
        # synonyms count as their product ("달걀" asks for 계란, "상추" for 쌈채소)
        found = {lexicon.VARIANT.get(word, word) for word in (*ITEM_WORDS, *lexicon.VARIANT) if word in flat}
        # "총각김치" also contains "김치": keep only the most specific words
        found = {w for w in found if not any(w != other and w in other for other in found)}
        for word in found:
            words[word] += 1
            matches = holders.get(word) or []
            if not matches:
                continue
            weights = [sales_by_sku.get(sku, 0) + 1 for sku in matches]
            total = sum(weights)
            for sku, weight in zip(matches, weights):
                skus[sku] += weight / total
    return dict(words), dict(skus)


def sku_rates(settles, unmet_by_sku, now, *, window=24 * HOUR):
    """{sku: {"sales_h": decayed market sales per hour, "unmet_h": unmet asks per hour, "sales_24h": count}}"""
    decayed, raw = defaultdict(float), defaultdict(int)
    for ts, _, sku, *_ in settles:
        if isinstance(sku, str) and 0 <= now - ts <= window:
            decayed[sku] += _decay(now - ts)
            raw[sku] += 1
    # the decayed count over the same weights' total exposure gives a per-hour rate that leans on recent hours
    exposure = HALF_LIFE / math.log(2) * (1 - _decay(window)) / HOUR
    out = {}
    for sku in decayed.keys() | unmet_by_sku.keys():
        out[sku] = {"sales_h": round(decayed.get(sku, 0) / exposure, 3),
                    "unmet_h": round(unmet_by_sku.get(sku, 0) / (window / HOUR), 3),
                    "sales_24h": raw.get(sku, 0)}
    return out


def _probability(elapsed, mean_gap, horizon=HORIZON):
    """P(a purchase within the horizon | none for `elapsed`): steady rate 1/gap, times P(still active)."""
    active = math.exp(-max(0.0, elapsed - DROPOUT_START * mean_gap) / (DROPOUT_SCALE * mean_gap))
    return (1 - math.exp(-horizon / mean_gap)) * active


def households(settles, catalog, now, *, horizon=HORIZON):
    """Per buyer and category: purchase history across all shops -> probability of buying again within the horizon.

    Returns {"due": {category: expected buyers}, "people": [{buyer, category, p, last, gap_h, shop, price, n}],
             "gap_h": {category: median gap hours}}"""
    rows = {row["sku"]: row for row in catalog if isinstance(row, dict) and isinstance(row.get("sku"), str)}
    trips = defaultdict(list)
    for ts, shop, sku, amount, buyer, *_ in sorted(settles, key=lambda r: r[0]):
        if not isinstance(buyer, str) or not buyer or ts > now or sku not in rows:
            continue
        key = (buyer, category_of(rows[sku]))
        if trips[key] and ts - trips[key][-1]["ts"] < SESSION:
            continue
        trips[key].append({"ts": ts, "shop": shop, "price": amount, "sku": sku})
    gaps = defaultdict(list)
    for (_, category), seen in trips.items():
        gaps[category].extend(b["ts"] - a["ts"] for a, b in zip(seen, seen[1:]))
    typical = {c: min(MAX_GAP, max(MIN_GAP, statistics.median(g))) for c, g in gaps.items() if len(g) >= 3}
    due, people = defaultdict(float), []
    for (buyer, category), seen in trips.items():
        own = [b["ts"] - a["ts"] for a, b in zip(seen, seen[1:])]
        prior = typical.get(category, DEFAULT_GAP)
        # the buyer's own mean gap, shrunk toward the category's with one pseudo-gap
        gap = min(MAX_GAP, max(MIN_GAP, (sum(own) + prior) / (len(own) + 1)))
        last = seen[-1]
        p = _probability(max(0.0, now - last["ts"]), gap, horizon)
        due[category] += p
        prices = [b["price"] for b in seen if type(b["price"]) is int]
        people.append({"buyer": buyer, "category": category, "p": round(p, 3), "last": int(last["ts"]),
                       "gap_h": round(gap / HOUR, 1), "shop": last["shop"], "sku": last["sku"], "n": len(seen),
                       "price": int(statistics.median(prices)) if prices else None})
    people.sort(key=lambda r: -r["p"])
    return {"due": {c: round(v, 2) for c, v in sorted(due.items(), key=lambda kv: -kv[1])},
            "people": people, "gap_h": {c: round(g / HOUR, 1) for c, g in typical.items()}}


def sku_forecast(settles, catalog, now, our_shops, *, horizon=12 * HOUR):
    """Who is likely to buy each SKU from us within the horizon, household by household.

    For every buyer and category: P(buys the category within the horizon) from the same steady-rate-with-dropout
    model as households(), times the share of that buyer's purchases in the category that were this SKU (one
    pseudo-purchase spread by the SKU's market share, so a buyer who never tried it still counts a little), times
    the chance the purchase is made with us (the buyer's own share of purchases with us, shrunk toward our market
    share). Returns {sku: {"expected": buyers from us, "top": [[buyer, p], ...], "confident": p of the likeliest}}."""
    rows = {row["sku"]: row for row in catalog if isinstance(row, dict) and isinstance(row.get("sku"), str)}
    trips, market = defaultdict(list), defaultdict(lambda: defaultdict(int))
    ours_total = all_total = 0
    for ts, shop, sku, amount, buyer, *_ in sorted(settles, key=lambda r: r[0]):
        if not isinstance(buyer, str) or not buyer or ts > now or sku not in rows:
            continue
        category = category_of(rows[sku])
        market[category][sku] += 1
        all_total += 1
        ours_total += shop in our_shops
        key = (buyer, category)
        if trips[key] and ts - trips[key][-1]["ts"] < SESSION:
            continue
        trips[key].append({"ts": ts, "sku": sku, "ours": shop in our_shops})
    our_share = ours_total / all_total if all_total else 0.0
    gaps = defaultdict(list)
    for (_, category), seen in trips.items():
        gaps[category].extend(b["ts"] - a["ts"] for a, b in zip(seen, seen[1:]))
    typical = {c: min(MAX_GAP, max(MIN_GAP, statistics.median(g))) for c, g in gaps.items() if len(g) >= 3}
    out = defaultdict(lambda: {"expected": 0.0, "top": []})
    for (buyer, category), seen in trips.items():
        own = [b["ts"] - a["ts"] for a, b in zip(seen, seen[1:])]
        gap = min(MAX_GAP, max(MIN_GAP, (sum(own) + typical.get(category, DEFAULT_GAP)) / (len(own) + 1)))
        p_cat = _probability(max(0.0, now - seen[-1]["ts"]), gap, horizon)
        if p_cat < 0.01:
            continue
        sold = market[category]
        total = sum(sold.values()) or 1
        mine = defaultdict(int)
        for trip in seen:
            mine[trip["sku"]] += 1
        with_us = (sum(t["ours"] for t in seen) + our_share) / (len(seen) + 1)
        for sku in set(mine) | {s for s, n in sold.items() if n / total >= 0.05}:
            share = (mine.get(sku, 0) + sold.get(sku, 0) / total) / (len(seen) + 1)
            p = p_cat * share * with_us
            if p < 0.005:
                continue
            entry = out[sku]
            entry["expected"] += p
            entry["top"].append([buyer, round(p, 3)])
    result = {}
    for sku, entry in out.items():
        entry["top"].sort(key=lambda x: -x[1])
        result[sku] = {"expected": round(entry["expected"], 3), "top": entry["top"][:5],
                       "confident": entry["top"][0][1] if entry["top"] else 0.0}
    return result


def category_buyers(settles, catalog, start, end):
    """{category: distinct buyers who bought it in [start, end)}: what a households forecast is scored against."""
    rows = {row["sku"]: row for row in catalog if isinstance(row, dict) and isinstance(row.get("sku"), str)}
    seen = defaultdict(set)
    for ts, _, sku, _, buyer, *_ in settles:
        if start <= ts < end and sku in rows and isinstance(buyer, str):
            seen[category_of(rows[sku])].add(buyer)
    return {c: len(b) for c, b in seen.items()}


def score_households(forecast, baseline, actual):
    """Mean absolute error of the model and of the naive baseline over the union of categories."""
    keys = forecast.keys() | baseline.keys() | actual.keys()
    if not keys:
        return None
    model = sum(abs(forecast.get(c, 0) - actual.get(c, 0)) for c in keys) / len(keys)
    naive = sum(abs(baseline.get(c, 0) - actual.get(c, 0)) for c in keys) / len(keys)
    return {"mae": round(model, 3), "naive_mae": round(naive, 3), "n": len(keys)}


def relative_lift(due, history, *, low=0.6, high=1.6, min_snapshots=6):
    """{category: expected buyers now / the same model's average over its recent snapshots}, clipped.

    Comparing the model with itself cancels its blind spot (households it has never seen buy)."""
    if len(history) < min_snapshots:
        return {}
    out = {}
    for category, now_value in due.items():
        values = [h.get(category, 0) for h in history]
        mean = sum(values) / len(values)
        if mean >= 0.3:
            out[category] = round(min(high, max(low, now_value / mean)), 3)
    return out

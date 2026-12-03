"""Live signals for the sale and restock paths, written by dashboard_watch.py every minute.

They close the loop between what the dashboard observes and what the shop does:
  - village: the village calendar (weekday, payday, market day, weather, how many households want to come)
  - needs: what customers in town are thinking of buying, by category, with the words that name it
  - unhappy: customers whose latest feeling about this shop was bad (they get an apology and 5% off)
  - concerns: why customers felt bad about us (grade, suspicion, price, confusion)
  - policy: the approved policy values (approved in the mini app, or applied by the bounded autopilot)

Missing, unreadable or stale signals fall back to the coded defaults, so a dashboard outage never stops a sale.
Tests set SHOP_LIVE_SIGNALS=0 so the live file cannot change their expected prices.
"""
import json
import os
from pathlib import Path
import time

SIGNALS = Path(".runtime") / "negotiation" / "signals.json"
POLICY = Path(".runtime") / "negotiation" / "policy.json"     # control values, versioned, kept apart from observations
DECISIONS = Path(".runtime") / "negotiation" / "decisions.jsonl"
MAX_AGE = 15 * 60
# Every policy value an approval or the autopilot may set, with the range it must stay inside.
BOUNDS = {
    "list_target_bps": (6_200, 7_800),
    "clearance_bps": (5_000, 7_000),
    "stock_soft_cap": (8, 48),
    "stock_hard_cap": (16, 80),
    # 12/3 knobs the objective tuner moves (dashboard_watch.tune_knobs); defaults are the hand-set 12/3 values
    "stock_hold_min": (30, 480),        # stock target = our expected sales over this many minutes
    "fast_hold_units": (1, 5),          # units always held of a SKU we sell FAST_DAY or more a day
    "min_unit_profit": (0, 1_500),      # credits a bought unit must leave after fees
    "stale_after_h": (4, 48),           # hours on the shelf before the 0.62-of-list markdown
    "liquidate_after_h": (12, 72),      # hours before the 0.52-of-list liquidation
    "usual_edge_bps": (50, 800),        # how far under a household's usual shop we price
    "bundle_bps": (0, 1_500),           # second product in the same conversation
    "checkout_hold_s": (120, 1_800),    # an unpaid checkout holds its unit this long
    "slow_rebuy_x100": (10, 300),       # expected buyers (x100) from us in 12 h that bring a slow SKU back
}
KNOB_DEFAULTS = {"stock_hold_min": 120, "fast_hold_units": 3, "min_unit_profit": 500, "stale_after_h": 12,
                 "liquidate_after_h": 30, "usual_edge_bps": 200, "bundle_bps": 500, "checkout_hold_s": 300,
                 "slow_rebuy_x100": 60}


def knob(name):
    """The policy value of a tunable knob, or its 12/3 default."""
    return policy(name, KNOB_DEFAULTS[name])
_cache = {}


def signals(now=None):
    if os.environ.get("SHOP_LIVE_SIGNALS", "1") == "0":
        return {}
    try:
        stamp = SIGNALS.stat().st_mtime
    except OSError:
        return {}
    if _cache.get("mtime") != stamp:
        try:
            _cache.update(mtime=stamp, body=json.loads(SIGNALS.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            return {}
    body = _cache.get("body")
    now = time.time() if now is None else now
    if not isinstance(body, dict) or not 0 <= now - (body.get("observed_at") or 0) <= MAX_AGE:
        return {}
    return body


def _policy_file():
    if os.environ.get("SHOP_LIVE_SIGNALS", "1") == "0":
        return {}
    try:
        stamp = POLICY.stat().st_mtime
    except OSError:
        return {}
    if _cache.get("policy_mtime") != stamp:
        try:
            _cache.update(policy_mtime=stamp, policy_body=json.loads(POLICY.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            return {}
    body = _cache.get("policy_body")
    return body if isinstance(body, dict) else {}


def policy(name, default):
    low, high = BOUNDS[name]
    value = (_policy_file().get("values") or {}).get(name)
    return value if type(value) is int and low <= value <= high else default


def policy_version():
    """The version of the policy in force: every sale decision records it, so outcomes can be compared by version."""
    version = _policy_file().get("version")
    return version if type(version) is int else 0


def record_decision(event):
    """Append one sale decision (offer, checkout or hold) for the meta-harness. Never blocks a sale."""
    if os.environ.get("SHOP_LIVE_SIGNALS", "1") == "0":
        return                                         # tests must not write into the live decision record
    try:
        DECISIONS.parent.mkdir(parents=True, exist_ok=True)
        with open(DECISIONS, "a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n")
    except OSError:
        pass


def cover_days():
    """Stock cost / our net sales per day (24 h). None when the dashboard has no reading."""
    value = signals().get("cover_days")
    return value if isinstance(value, (int, float)) and value >= 0 else None


def market_share():
    """Our share of all market settlements over 24 h."""
    value = signals().get("market_share")
    return value if isinstance(value, (int, float)) and 0 <= value <= 1 else 0.0


PREORDERS = Path(".runtime") / "negotiation" / "preorders.json"
PREORDER_HOURS = 6


def preorders(now=None):
    """{sku: when we publicly promised to stock it next window} for the last 6 h (written by promotion_watch)."""
    if os.environ.get("SHOP_LIVE_SIGNALS", "1") == "0":
        return {}
    try:
        body = json.loads(PREORDERS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    now = time.time() if now is None else now
    return {sku: at for sku, at in body.items() if isinstance(sku, str) and type(at) in (int, float)
            and 0 <= now - at <= PREORDER_HOURS * 3600} if isinstance(body, dict) else {}


def remember_preorder(sku, now):
    if os.environ.get("SHOP_LIVE_SIGNALS", "1") == "0":
        return
    found = preorders(now)
    found[sku] = int(now)
    try:
        PREORDERS.parent.mkdir(parents=True, exist_ok=True)
        tmp = PREORDERS.with_suffix(".tmp")
        tmp.write_text(json.dumps(found), encoding="utf-8")
        tmp.replace(PREORDERS)
    except OSError:
        pass


def sku_demand():
    """{sku: {"sales_h", "unmet_h", "sales_24h"}} from demand model v2 (all shops' sales and unmet forum asks)."""
    found = signals().get("sku_demand")
    return found if isinstance(found, dict) else {}


def due_lift():
    """{category: households due to buy it in the next 2 h / usual}, from demand model v2's household model."""
    found = signals().get("due_lift")
    return found if isinstance(found, dict) else {}


def market_price(sku, grade):
    """Median settled price of this SKU and grade at other shops over the last 6 h, or None (fewer than 3 sales)."""
    found = (signals().get("market_prices") or {}).get(sku) or {}
    row = found.get(grade) if isinstance(found, dict) else None
    return row["median"] if isinstance(row, dict) and type(row.get("median")) is int and row.get("n", 0) >= 3 else None


def customer(name):
    """What we know of a household: where it buys each category and at what price, price sensitivity, needs."""
    found = (signals().get("customers") or {}).get(name) if isinstance(name, str) else None
    return found if isinstance(found, dict) else {}


def shop_price(sku, shop):
    """Median price of the SKU at that shop over the last 6 h, or None."""
    found = ((signals().get("shop_prices") or {}).get(sku) or {}).get(shop)
    return found if type(found) is int and found > 0 else None


def concerns():
    """{concern: count} the village voiced about shops lately (suspicion, confusion, grade, price)."""
    found = signals().get("concerns")
    return found if isinstance(found, dict) else {}


def own_sold():
    """{sku: our settlements in the last 24 h}, whatever URL the shop had when it sold them."""
    found = signals().get("own_sold")
    return found if isinstance(found, dict) else {}


def slow_skus():
    """SKUs whose units sat a day or more unsold (dashboard_watch.slow_skus): not bought again unless asked for."""
    found = signals().get("slow_skus")
    return set(found) if isinstance(found, list) else set()


def sku_forecast(sku):
    """{"expected", "top", "confident"}: households likely to buy this SKU from us in 12 h (buyer_model)."""
    found = (signals().get("sku_forecast") or {}).get(sku)
    return found if isinstance(found, dict) else {}


def reviewer(name):
    """A customer who bought here and then wrote about us on the forum (any tone): owed one 5% thank-you."""
    return isinstance(name, str) and name in (signals().get("reviewers") or ())


def unhappy(name):
    return isinstance(name, str) and name in (signals().get("unhappy") or ())


def calendar():
    return signals().get("village") or {}


def needs():
    """{category: {"weight": share of current thinking, "words": [...]}}"""
    found = signals().get("needs")
    return found if isinstance(found, dict) else {}


def demand_lift():
    """{category: forecast rate now / its average rate}, from the context-aware demand forecaster."""
    found = signals().get("demand_lift")
    return found if isinstance(found, dict) else {}

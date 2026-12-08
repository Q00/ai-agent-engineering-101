"""Pure v5.1 policy checks on reader-normalized observations, never market tools.

Missing fields fail closed. Readers must discover the live schema and supply facts;
these names are our internal contract, not HTTP request/response fields.
"""
import math

# Storage is billed with the next lot. On the 2026-11-30 ledger the billed amount
# was 2-31% of the full 12%/day accrual across shops, so a price reserve beyond
# six hours only pushes asking prices above the market without covering a real bill.
HOLDING_RESERVE_SECONDS = 21600


def natural(value, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError("Verified integer required")
    return value


def timestamp(value):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError("Verified timestamp required")
    return value


def wallet_cash(data):
    """Spendable whole credits after gas and unconfirmed outgoing commitments."""
    money = data["money"]
    scale = natural(money["credit_wei"], 1)
    balance = natural(money["balance_wei"])
    reserved = natural(money["gas_reserve_wei"]) + natural(money["pending_outgoing_wei"])
    return max(0, balance - reserved) // scale


# How old a unit's observed grade may be when it is quoted or sold. 2026-12-08: it was 40 s for naming a price
# and 60 s for trading, while one inventory refresh takes 64 s at the median (84 s between successes), so the
# shop could trade only 57% of the time and 100 customers in 36 hours were told the terms were "being
# refreshed" for stock that was on the shelf. A grade changes a few times in a unit's life (food by shelf life
# left, goods every 48 h); the owner accepted the small chance of one changing inside two minutes.
GRADE_FRESH_SECONDS = 120


def current_product(unit, rules, now):
    """Validate live grade; never degrade an already downgraded inventory grade."""
    observed = timestamp(unit["grade_observed_at"])
    if not 0 <= now - observed <= GRADE_FRESH_SECONDS or unit["grade"] not in "ABC" or len(unit["grade"]) != 1:
        raise ValueError("Refresh the current inventory grade before quoting")
    if unit["kind"] == "goods":
        supplied = timestamp(unit["supplied_at"])
        interval = natural(rules["goods_hold_seconds"], 1)
        original = unit["supply_grade"]
        if original not in ("A", "B", "C") or supplied > observed:
            raise ValueError("Verified supply certificate required")
        index = "ABC".index(original)
        at_read = min(2, index + int((observed - supplied) // interval))
        at_now = min(2, index + int((now - supplied) // interval))
        if unit["grade"] != "ABC"[at_read] or at_now != at_read:
            raise ValueError("Grade changed or differs from the certificate timeline; refresh inventory")
    elif unit["kind"] == "food":
        if timestamp(unit["expires_at"]) <= now:
            raise ValueError("Expired food cannot be offered")
    else:
        raise ValueError("Unknown inventory kind")
    # Reader allocates paid + accrued storage once per unit. Preserve raw cost.
    storage = natural(unit['storage_cost'])
    if unit.get('storage_cost_basis') == 'lifetime_upper_bound':
        age = min(HOLDING_RESERVE_SECONDS, max(0, now - timestamp(unit['supplied_at'])))
        storage = max(storage, storage_forecast([unit], rules, age))
    overhead = natural(unit.get('acquisition_overhead_credits', 0))
    return dict(unit, cost=natural(unit["cost"], 1) + storage + overhead)


def storage_forecast(units, rules, seconds):
    """Conservative whole-credit estimate; the supply quote is the actual charge."""
    rate = natural(rules["storage_per_day_bps"])
    seconds = math.ceil(timestamp(seconds))
    cost = sum(natural(unit["cost"], 1) for unit in units)
    return (cost * rate * seconds + 864_000_000 - 1) // 864_000_000

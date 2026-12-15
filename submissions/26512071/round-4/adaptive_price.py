"""Owned shared reader for the adaptive (settlement-informed) price policy (user message 1575301022505508996).

No estimation happens here. The market AI's forged tool adaptive_price_refresh writes adaptive_price_policy.json;
this module only checks that output against the parent-owned adaptive_price_bounds.json (no-loss floor, ceiling,
freshness, producer hash) and the parent activation record. Every consumer (desk facts, issuers, card, forum)
reads prices through prices(); anything invalid -> that SKU is unpriced, never a guessed or catalog price.
Forged tools load this file by exact sha256 (they cannot import from the project root)."""
import hashlib
import json
import math
import os
import time

BOUNDS = 'adaptive_price_bounds.json'
POLICY = 'adaptive_price_policy.json'
ACTIVATION = 'evaluation/market-pricing-claude/PRICE_ACTIVATION.json'
REFRESH_TOOL = 'adaptive_price_refresh'
STAMP = 'adaptive_price_attempt.stamp'
BOUNDS_SCHEMA, POLICY_SCHEMA, ACTIVATION_SCHEMA = \
    'adaptive-price-bounds-v1', 'adaptive-price-policy-v1', 'adaptive-price-activation-v1'
FUTURE_SKEW = 60        # seconds a policy timestamp may lead this clock
RETRY_SECONDS = 120     # minimum gap between lazy refresh attempts
MAX_CREDITS = 10 ** 7   # sanity cap for any cost, fee or ceiling in bounds (credits)
MAX_PERCENT = 50        # a seller fee at or above this share of the price is rejected as misconfigured


def _path(root, name):
    return os.path.join(str(root), name)


def sha(root, name):
    with open(_path(root, name), 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def strict_load(path):
    """JSON with duplicate keys or NaN/Infinity rejected."""
    def pairs(kv):
        d = {}
        for k, v in kv:
            if k in d:
                raise ValueError('duplicate_key')
            d[k] = v
        return d

    def const(x):
        raise ValueError('non_finite')
    with open(path, encoding='utf-8') as f:
        return json.load(f, object_pairs_hook=pairs, parse_constant=const)


def is_int(v):
    return type(v) is int


def is_num(v):
    return type(v) in (int, float) and math.isfinite(v)


def seller_fee(price, fee):
    return -(-price * fee['percent_ceil'] // 100) + fee['fixed']


def floor_price(cost, fee):
    """Smallest integer price whose net after the seller fee covers cost (no below-cost sale)."""
    k, f = fee['percent_ceil'], fee['fixed']
    if not (is_int(k) and is_int(f) and 0 <= k < MAX_PERCENT and 0 <= f <= MAX_CREDITS and is_num(cost)
            and 0 <= cost <= MAX_CREDITS):
        raise ValueError('fee_or_cost_out_of_range')
    p = max(1, math.ceil((cost + f + 1) * 100 / (100 - k)))       # always covers cost; bounded walk down to minimum
    for _ in range(1000):
        if p > 1 and (p - 1) - seller_fee(p - 1, fee) >= cost:
            p -= 1
        else:
            return p
    raise ValueError('floor_not_converged')


def bounds(root):
    b = strict_load(_path(root, BOUNDS))
    fee = b.get('seller_fee') if isinstance(b, dict) else None
    ok = isinstance(b, dict) and b.get('schema') == BOUNDS_SCHEMA and b.get('currency') == 'credits' \
        and b.get('below_cost_liquidation') is False \
        and is_int(b.get('refresh_seconds')) and 60 <= b['refresh_seconds'] <= 86400 \
        and is_int(b.get('max_policy_age_seconds')) and b['max_policy_age_seconds'] >= b['refresh_seconds'] \
        and isinstance(fee, dict) and is_int(fee.get('percent_ceil')) and is_int(fee.get('fixed')) \
        and 0 <= fee['percent_ceil'] < MAX_PERCENT and 0 <= fee['fixed'] <= MAX_CREDITS \
        and isinstance(b.get('skus'), dict) and b['skus']
    for s in (b.get('skus') or {}).values() if ok else ():
        ok = ok and isinstance(s, dict) and isinstance(s.get('unit'), str) and s.get('kind') in ('food', 'goods') \
            and is_int(s.get('offered_warranty_hours')) and s['offered_warranty_hours'] >= 0 \
            and is_num(s.get('all_in_cost_credits')) and 0 < s['all_in_cost_credits'] <= MAX_CREDITS \
            and is_int(s.get('ceiling_credits')) and 0 < s['ceiling_credits'] <= MAX_CREDITS \
            and is_num(s.get('cost_upper_bound_credits', 0)) and 0 <= s.get('cost_upper_bound_credits', 0) <= MAX_CREDITS
    if ok:
        try:
            ok = all(sku_floor(b, sku) <= s['ceiling_credits'] for sku, s in b['skus'].items())
        except ValueError:
            ok = False
    if not ok:
        raise ValueError('bounds_invalid')
    return b


def sku_floor(b, sku):
    s = b['skus'][sku]
    return floor_price(max(s['all_in_cost_credits'], s.get('cost_upper_bound_credits', 0)), b['seller_fee'])


def activation(root):
    """Parent activation pinning this reader, the bounds and the refresh tool; None unless exactly valid."""
    try:
        a = strict_load(_path(root, ACTIVATION))
        if not (isinstance(a, dict) and a.get('schema') == ACTIVATION_SCHEMA and a.get('accepted') is True):
            return None
        pins = {'reader_sha256': 'adaptive_price.py', 'bounds_sha256': BOUNDS,
                'refresh_logic_sha256': 'tools/%s/logic.py' % REFRESH_TOOL}
        if any(a.get(k) != sha(root, f) for k, f in pins.items()):
            return None
        return a
    except (OSError, ValueError):
        return None


def prices(root, now=None, detail=False, grades=None, gate=True):
    """{sku: price} from a fresh, producer-pinned policy that respects the bounds; {} on any file-level fault.
    A single bad SKU entry drops only that SKU. detail=True returns the validated entries instead.
    gate=True (every consumer): no exact parent activation -> {}, so a self-written unreleased policy is never a
    price. grades={unit: current grade} drops an entry priced for another grade."""
    now = time.time() if now is None else now
    if gate and activation(root) is None:
        return {}
    try:
        b = bounds(root)
        p = strict_load(_path(root, POLICY))
        if not isinstance(p, dict) or p.get('schema') != POLICY_SCHEMA or p.get('bounds_sha256') != sha(root, BOUNDS) \
                or p.get('tool_sha256') != sha(root, 'tools/%s/logic.py' % REFRESH_TOOL):
            return {}
        t = p.get('generated_at')
        if not is_num(t) or t > now + FUTURE_SKEW or now - t > b['max_policy_age_seconds'] \
                or not isinstance(p.get('prices'), dict):
            return {}
    except (OSError, ValueError):
        return {}
    out = {}
    for sku, e in p['prices'].items():
        if sku not in b['skus'] or not isinstance(e, dict):
            continue
        price = e.get('price')
        if not is_int(price) or not sku_floor(b, sku) <= price <= b['skus'][sku]['ceiling_credits'] \
                or e.get('basis') not in ('market', 'fallback') or e.get('unit') != b['skus'][sku]['unit'] \
                or e.get('warranty_hours') != b['skus'][sku]['offered_warranty_hours'] \
                or e.get('grade') not in ('A', 'B', 'C') or (grades is not None and grades.get(e['unit']) != e['grade']):
            continue
        out[sku] = dict(e) if detail else price
    return out


def due(root, now=None):
    """True when the policy is missing, unusable or older than refresh_seconds."""
    now = time.time() if now is None else now
    try:
        b = bounds(root)
        t = strict_load(_path(root, POLICY)).get('generated_at')
        return not is_num(t) or not prices(root, now, gate=False) or now - t >= b['refresh_seconds']
    except (OSError, ValueError, AttributeError):
        return True


def refresh_if_due(root, call, now=None):
    """Lazy refresh on a normal hook (no cron, no model call): when due and not attempted in the last
    RETRY_SECONDS, run the forged refresh tool via call(name, args). Returns a status string; never raises."""
    now = time.time() if now is None else now
    if activation(root) is None:
        return 'inactive'
    if not due(root, now):
        return 'fresh'
    stamp = _path(root, STAMP)
    try:
        if now - os.stat(stamp).st_mtime < RETRY_SECONDS:
            return 'throttled'
    except OSError:
        pass
    try:
        with open(stamp, 'w', encoding='utf-8') as f:
            f.write(str(now))
        out = call(REFRESH_TOOL, {})
    except Exception:
        return 'error'
    return 'refreshed' if isinstance(out, dict) and out.get('ok') and prices(root, gate=False) else 'refresh_failed'

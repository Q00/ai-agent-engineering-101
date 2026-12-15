"""Owned shared consumer reader for snapshot-stage adaptive prices (user message 1575301022505508996).

Stdlib only, no subprocess, no network, no writes: safe to exec inside native tool sandboxes. Consumers load this
file by exact sha256 and call state(root, now, grades) -> (mode, {sku: int price}):
  'closed'  activation missing/corrupt/pins mismatch  -> no price at all (never silently revert to old asks)
  'staging' parent staging record (accepted false, generation_only true, closure pins valid) -> {}; the consumer
            may keep ONLY its own pre-existing legacy price for this explicit state
  'active'  parent accepted=true incl. reader_sha256 pin -> validated proposal prices (missing SKU = unpriced)
Trust boundary: hashes here detect accidental drift and self-reported metadata mismatches; they are not a
cryptographic authorization. A local actor able to rewrite every file can forge all of it."""
import hashlib
import json
import math
import os
import time

ACTIVATION = 'evaluation/market-pricing-claude/SNAPSHOT_ACTIVATION.json'
PROPOSAL = 'adaptive_price_proposal.json'
BOUNDS = 'adaptive_price_bounds.json'
CLOSURE = {'adapter_sha256': 'price_snapshot.py', 'child_sha256': 'price_snapshot_child.py',
           'producer_source_sha256': 'frozen/adaptive_price_refresh@4.logic.py', 'original_bounds_sha256': BOUNDS}
PRODUCER_SHA256 = '0ee41d16dd9832e3ed2186f00a5067a5f557a735a8d633362366bdc3cdfa071b'
SCHEMAS = ('adaptive-price-snapshot-activation-v1', 'adaptive-price-proposal-v1')
FUTURE_SKEW = 60


def _sha(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def _canon(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def _load(path):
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


def _num(v):
    return type(v) in (int, float) and math.isfinite(v)


def floor_price(cost, fee):
    """Exact smallest p with p - ceil(p*k/100) - fixed >= cost; same contract as price_snapshot.owned_floor."""
    from fractions import Fraction
    k, f = fee.get('percent_ceil'), fee.get('fixed')
    if not (type(k) is int and type(f) is int and 0 <= k < 50 and 0 <= f <= 10 ** 7 and _num(cost) and 0 < cost <= 10 ** 7):
        raise ValueError('fee_or_cost_out_of_range')
    c = Fraction(cost)
    start = math.ceil((c + f) * 100 / (100 - k))
    for p in range(start, start + 4):
        if p - (-(-p * k // 100)) - f >= c:
            return p
    raise ValueError('floor_not_converged')


def activation(root):
    """('active'|'staging', record) or ('closed', None). Consumers never write this file."""
    try:
        a = _load(os.path.join(root, ACTIVATION))
        if not (isinstance(a, dict) and a.get('schema') == SCHEMAS[0]
                and a.get('owner_message_id') == '1575301022505508996'
                and a.get('producer_source_sha256') == PRODUCER_SHA256
                and all(a.get(k) == _sha(os.path.join(root, f)) for k, f in CLOSURE.items())):
            return 'closed', None
        if a.get('accepted') is True and a.get('generation_only') is not True \
                and a.get('reader_sha256') == _sha(os.path.abspath(__file__)):
            return 'active', a
        if a.get('accepted') is False and a.get('generation_only') is True:
            return 'staging', a
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return 'closed', None


def _proposal_prices(root, a, now, grades):
    b = _load(os.path.join(root, BOUNDS))
    p = _load(os.path.join(root, PROPOSAL))
    h, raw = p.get('hashes') or {}, p.get('raw_native_output')
    ls, inv = p.get('ledger_status') or {}, p.get('inventory_status') or {}
    t = p.get('generated_at')
    if not (p.get('schema') == SCHEMAS[1] and p.get('status') == 'accepted'
            and all(h.get(k) == a[k] for k in CLOSURE)
            and h.get('raw_native_output_sha256') == hashlib.sha256(_canon(raw)).hexdigest()
            and isinstance(raw, dict) and raw.get('state') == 'ok' and isinstance(raw.get('prices'), dict)
            and ls.get('state') == 'ok' and ls.get('complete') is True and ls.get('error') is None
            and not ls.get('gaps') and not ls.get('link_breaks') and not ls.get('conflicts')
            and inv.get('ok') is True and _num(inv.get('fetched_at')) and _num(t)
            and t - 120 <= inv['fetched_at'] <= t + 120 + 1
            and t <= now + FUTURE_SKEW and now - t <= b['max_policy_age_seconds']):
        return {}
    out = {}
    for sku, e in (p.get('prices') or {}).items():
        s, n = b['skus'].get(sku), raw['prices'].get(sku)
        try:
            ok = isinstance(s, dict) and isinstance(e, dict) and isinstance(n, dict) \
                and type(e.get('price')) is int and e['price'] == n.get('price') \
                and e.get('unit') == s['unit'] == n.get('unit') and e.get('grade') == n.get('grade') \
                and e.get('grade') in ('A', 'B', 'C') and e.get('warranty_hours') == s['offered_warranty_hours'] \
                and floor_price(max(s['all_in_cost_credits'], s.get('cost_upper_bound_credits', 0)),
                                b['seller_fee']) <= e['price'] <= s['ceiling_credits'] \
                and (n.get('basis') != 'market' or set(n.get('sample_seqs') or []) <= set(e.get('firewall_passed_seqs') or [])) \
                and (grades is None or grades.get(e['unit']) == e['grade'])
        except (ValueError, KeyError, TypeError):
            ok = False
        if ok:
            out[sku] = e['price']
    return out


def state(root, now=None, grades=None):
    """grades={unit: current inventory grade} read fresh by the caller at quote/sign/publish time."""
    now = time.time() if now is None else now
    mode, a = activation(root)
    if mode != 'active':
        return mode, {}
    try:
        return 'active', _proposal_prices(root, a, now, grades)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return 'active', {}


def price_for(root, sku, legacy=None, now=None, grades=None):
    """Single-SKU consumer contract: active -> validated price or None; staging -> legacy (pre-existing) or None;
    closed -> None."""
    mode, prices = state(root, now, grades)
    if mode == 'active':
        return prices.get(sku)
    if mode == 'staging' and type(legacy) is int and legacy > 0:
        return legacy
    return None

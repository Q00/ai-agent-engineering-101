"""STAGED candidate owned routing for scope amendment 1 (source only; not installed, not imported by production).

Reject-only seams that a parent-accepted integration would call from recurring_trade_runtime / conditional_restock /
market_runtime for the NEW route (tool scope_restock_100a) on the SAME authority (scope_amendment_guard). The old
paths (safe_restock_100, demand_quote_guard_100@1, generic_sku_checkout@9, archive5) are untouched and keep working.

Ownership: the market AI interprets demand, chooses the exact catalog SKU and the resale price; its decision reaches
engineering ONLY as an immutable market_decisions row (scope_amendment_guard). PRODUCTION STATUS: that row's official
writer is an inert seam (fails closed) until the owned runtime integration exists, so this route cannot trade today. Nothing here maps a
name to a SKU, ranks SKUs, matches keywords or computes a price. Engineering only refuses:
  - no bound market-AI decision, or a decision whose SKU/snapshots/obs/conditions differ from the preintent
  - demand_match not bound to transported source observation ids (vendor pitch/refusal/old history are not demand:
    the market AI must not cite them; we can only check the ids exist, are customer-channel and current)
  - SKU not exactly in the official catalog snapshot, or an original-route SKU
  - explicit customer conditions that the fresh quote contradicts; omitted conditions stay null (never invented)
  - missing native checkout / price-registry registration for the SKU => honest HOLD (unsupported SKU)
  - non-positive net after fees/gas reserve/storage, warranty, below-cost, global unresolved/cap/slot problems
"""
import hashlib
import json
import math
from pathlib import Path
import re
import time

import scope_amendment_guard as sa

rg = sa.rg
DM_KEYS = frozenset({'obs', 'sku', 'grade', 'max_credits', 'min_life_s', 'resale_credits'})
CUSTOMER_SRC = re.compile(r'(ops_memory:(a2a_handler|a2a|miniapp))|(forum:.+)')
GENERIC_CHECKOUT_PERMISSION = 'tools/generic_sku_checkout/permission.yml'
PRICE_BOUNDS = 'adaptive_price_bounds.json'
PRICE_APPROVAL = 'evaluation/recurring-trade-100/OWNER_APPROVAL.json'   # restock_price_integration._allowed source
UNIT_RE = re.compile(r'u-[A-Za-z0-9]{1,62}')

# raw sha256 of every dependency this candidate relies on (frozen at staging; any drift => HOLD, re-review)
DEPENDENCIES = {
    'recurring_trade_guard.py': '51ed97fb1b3f83e2beb1a1c333fc83a6eaec5e43c7c4dd32024696f3354e931f',
    'gas_budget_guard.py': '529c3bf09182820063046724222262138282f47d506cad2c34cf48541273ca2a',
    'recurring_trade_runtime.py': '9133500ebe0621598872f08fe3c9b323218edf10792ba348335b25cdee371764',
    'demand_facts.py': 'f60b3f0dfb593c21fcc8850b1ad382adaae1400a67d6b322eb29fb917072dca8',
    'conditional_restock.py': '54f3c228bdb92f76314dd4df91f02bf5fa5b2b786f3e4c70af1cb2b0d1beb97a',
    'market_runtime.py': '8a21dc7a7dc204824bda0ab31ff97ee7c4cc48cb570e4852de79813f8f1ed7ef',
    'restock_price_integration.py': 'f641aef09e781335754bd69eccd7297fed43ee9836304e034648614f345cfe53',
    'tools/.deprecated/safe_restock_100@5/logic.py': 'bcb86da03c15512ea1fbb8a24606963bc428d6b05e9f94c9f496b04d6953bc8c',
    'tools/.deprecated/generic_sku_checkout@6/logic.py':
        'b719b48805fd52efe3b979f1d2ab63b2f5e0b9622ffca18909622bb7c617abd8',
    'tools/safe_restock_100/logic.py': '56a5c0b0823f9931c9d384b9802f7874af3acda4e6961e9dda8910e719cf10aa',
    'tools/demand_quote_guard_100/logic.py': 'c6f3e58c7044668d6792ca376cbe2a3373a616d2863434463b899397dad98976',
    'tools/generic_sku_checkout/logic.py': '3f20f986172550245477499b1b270117efb6103c1b2cacfa86781d6d301d8579',
}


def file_sha(path):
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


def dependency_problems(root, deps=None):
    deps = DEPENDENCIES if deps is None else deps
    return {k: dict(expected=v, actual=file_sha(Path(root) / k)) for k, v in deps.items()
            if v is not None and file_sha(Path(root) / k) != v}


def _cond_problem(g, mc, ml):
    if (g is not None and not (isinstance(g, str) and 0 < len(g) <= 4)) \
            or (mc is not None and not (type(mc) is int and mc > 0)) \
            or (ml is not None and not (type(ml) is int and ml >= 0)):
        return 'malformed_condition'
    return None


def demand_match_problem(dm, demand_snapshot, catalog, now=None):
    """The market AI's decision (exact SKU + resale + cited obs + customer conditions) vs owned facts. Reject-only."""
    now = time.time() if now is None else now
    if not isinstance(dm, dict):
        return 'demand_match_required'
    if set(dm) - DM_KEYS:
        return 'model_asserted_fields_not_accepted'
    if set(dm) != DM_KEYS:
        return 'demand_match_incomplete'                 # keys must be present; values may be null (= not stated)
    obs_list = demand_snapshot.get('observations') if isinstance(demand_snapshot, dict) else None
    obs = {o.get('ref'): o for o in obs_list or [] if isinstance(o, dict)}
    cited = dm['obs']
    if not isinstance(cited, list) or not cited or len(set(cited)) != len(cited) \
            or not all(isinstance(o, str) and o in obs for o in cited):
        return 'unknown_observation'
    for ref in cited:
        o = obs[ref]
        if not (isinstance(o.get('src'), str) and CUSTOMER_SRC.fullmatch(o['src'])):
            return 'not_customer_source'
        if type(o.get('at')) not in (int, float) or not 0 <= now - o['at'] <= sa.DEMAND_MAX_AGE:
            return 'observation_not_current'
    sku = dm['sku']
    if not isinstance(sku, str) or sku in rg.ELIGIBLE_SKUS:
        return 'sku_not_amendment_route'
    if not isinstance(catalog, list) or sum(1 for x in catalog if isinstance(x, dict) and x.get('sku') == sku) != 1:
        return 'sku_not_in_official_catalog'
    if type(dm['resale_credits']) is not int or dm['resale_credits'] <= 0:
        return 'resale_required'                         # the market AI's price; we only require it exists
    return _cond_problem(dm['grade'], dm['max_credits'], dm['min_life_s'])


def _permission_write_list(text):
    m = re.search(r'^\s*write:\s*\[(.*?)\]\s*$', text, re.M)
    return [s.strip() for s in m.group(1).split(',')] if m else []


def checkout_readiness(root, sku, catalog_row):
    """Native checkout + current cost/price registration must exist BEFORE a new buy. Returns HOLD reasons (empty =
    ready). Unsupported SKU => honest HOLD; nothing here registers anything."""
    root, holds = Path(root), []
    try:
        perm = (root / GENERIC_CHECKOUT_PERMISSION).read_text(encoding='utf-8')
    except OSError:
        perm = ''
    if f'demand_checkout_records/{sku}.json' not in _permission_write_list(perm):
        holds.append('generic_checkout_unregistered')
    try:
        b = json.loads((root / PRICE_BOUNDS).read_text(encoding='utf-8'))
        s = b['skus'].get(sku)
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        b, s = None, None
    if not isinstance(s, dict):
        holds.append('price_registry_unregistered')
    else:
        if not isinstance(catalog_row, dict) or s.get('kind') != catalog_row.get('kind'):
            holds.append('price_registry_kind_mismatch')
        if s.get('offered_warranty_hours') not in (0, None):
            holds.append('warranty_not_allowed')
        if not (isinstance(s.get('ceiling_credits'), (int, float)) and s['ceiling_credits'] > 0):
            holds.append('price_registry_incomplete')
    if isinstance(b, dict) and b.get('below_cost_liquidation') not in (False, None):
        holds.append('below_cost_policy_enabled')
    try:
        allowed = json.loads((root / PRICE_APPROVAL).read_text(encoding='utf-8')).get('initial_eligible_skus')
    except (OSError, ValueError, AttributeError):
        allowed = None
    if not isinstance(allowed, list) or sku not in allowed:
        holds.append('price_integration_scope')          # restock_price_integration._allowed would reject the lot
    return holds


def precheck(root, ledger, args, now=None):
    """Candidate amend-route precheck (before the executor; never consumes capacity). Raises sa.GuardRejected.
    The decision is NOT caller input: args names a market_decisions row (id + sha) that the ledger re-verifies with
    its catalog/demand snapshots. A caller-supplied demand_match is only compared, never trusted."""
    now = time.time() if now is None else now
    if dependency_problems(root):
        raise sa.GuardRejected('dependency_drift_hold')
    g = ledger.global_snapshot()                          # BOTH routes (corrects rg.snapshot's single-table view)
    if g['revoked']:
        raise sa.GuardRejected('amendment_revoked')
    if g['unresolved']:
        raise sa.GuardRejected('unresolved_payment_hold')
    if g['remaining_wei'] <= 0:
        raise sa.GuardRejected('no_remaining_lifetime')
    # Two distinct checks: a different UTC slot does NOT imply >= 1800 s (1799 -> 1801 crosses a slot in 2 s), so the
    # elapsed spacing over both routes' created timestamps is checked separately (SQLite triggers enforce both too).
    if g['last_created'] is not None and now < g['last_created']:
        raise sa.GuardRejected('clock_regression')
    if g['last_created'] is not None and now - g['last_created'] < rg.REVIEW_SECONDS:
        raise sa.GuardRejected('review_spacing_under_1800s')
    if any(i['review_slot'] == int(now // rg.REVIEW_SECONDS) for i in g['intents']):
        raise sa.GuardRejected('review_window_used')
    if not isinstance(args, dict):
        raise sa.GuardRejected('market_decision_required')
    d, catalog, demand_snapshot = ledger.read_decision(args.get('market_decision_id'),
                                                       args.get('market_decision_sha256'), now)
    dm = dict(obs=d['obs'], sku=d['sku'], resale_credits=d['resale_credits'], **d['conditions'])
    if 'demand_match' in args and args['demand_match'] != dm:
        raise sa.GuardRejected('demand_match_not_the_market_decision')
    why = demand_match_problem(dm, demand_snapshot, catalog, now)
    if why:
        raise sa.GuardRejected(why)
    row = next(x for x in catalog if isinstance(x, dict) and x.get('sku') == dm['sku'])
    holds = checkout_readiness(root, dm['sku'], row)
    if holds:
        raise sa.GuardRejected('HOLD:' + ','.join(holds))
    unsold = [i for i in g['intents'] if i['sku'] == dm['sku']]
    if unsold and args.get('prior_settlement') is None:
        raise sa.GuardRejected('prior_unit_not_proven_sold')      # per-SKU unsold <= 1 (guard re-checks with proof)
    return f"{dm['sku']}.c{len(unsold) + 1}", dm


from scope_quote_gate import quote_gate  # noqa: E402  (stdlib-only, SHA-pinned by the wrapper)

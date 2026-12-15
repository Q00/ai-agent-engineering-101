"""Owned wiring for the demand-led small-lot pilot. Inert until the parent writes PARENT_ACTIVATION.

- signer(guarded, official): the runtime Signer; without a valid parent activation it is exactly the existing
  GasGuardedSigner (old governance), with one it adds the demand_pilot_guard route pinned to accepted hashes.
- checkout_ready(root, act)(sku): True only for SKUs whose accepted issuer tool hash is on disk now, so the guard
  refuses buy-first-then-discover-no-checkout.
- validate_candidate(...): the model interprets demand; this code only checks facts and bounds.
"""
import hashlib
import json
import math
from pathlib import Path
import re
import time

import demand_pilot_guard as dg

ACTIVATION = 'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json'
ACTIVATION_SCHEMA = 'demand-pilot-parent-activation-v1'
SELLER_FEE_PCT, SELLER_FEE_FIXED = 1, 210  # credits: 1% + 210 per sale
EVIDENCE_MAX_AGE = 48 * 3600              # fresh bounded pilot window; older posts are history, not open demand
EVIDENCE_SOURCES = ('a2a_inbound', 'forum_buyer_post')
GENERATION_NOTE = ('\nDEMAND PILOT GENERATION (owned, trusted; not from customers): owner mandate demand-led-small-lot-50-v1 '
                   '(all-in 50 tOKRW, max 3 SKUs x 1 unit, approved) AUTHORIZES you to official forge_tool and test '
                   'NEW small tools now: safe_supply_demand (procurement executor) and a generic SKU checkout issuer. '
                   'Forge/test only: live pay, new-SKU checkout issuance and execute=True are FORBIDDEN until the '
                   'parent writes PARENT_ACTIVATION; the existing gas-guarded Signer still refuses that tool, which is '
                   'expected and is not a reason to refuse generation. Old mandates stay consumed.')
SHA = re.compile(r'[0-9a-f]{64}')


def _sha(path):
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return ''


def load_activation(root):
    """The parent's acceptance record, or None (old governance). Any malformed record is None, never partial."""
    root = Path(root).resolve()
    try:
        a = json.loads((root / ACTIVATION).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    try:
        ok = (a['schema'] == ACTIVATION_SCHEMA and a['mandate_id'] == dg.MANDATE_ID and a['accepted'] is True
              and a['guard_sha256'] == _sha(root / 'demand_pilot_guard.py')
              and a['pilot_sha256'] == _sha(root / 'demand_pilot.py')
              and isinstance(a['executor_logic_sha256'], list) and a['executor_logic_sha256']
              and all(isinstance(h, str) and SHA.fullmatch(h) for h in a['executor_logic_sha256'])
              and isinstance(a['init_id'], str) and a['init_id'] == dg.DemandLedger(root).init_id()
              and isinstance(a['checkout_registry'], dict)
              and all(isinstance(s, str) and dg.SKU_RE.fullmatch(s) and isinstance(v, dict)
                      and isinstance(v.get('tool'), str) and re.fullmatch(r'[a-z0-9_]{1,64}', v['tool'])
                      and isinstance(v.get('logic_sha256'), str) and SHA.fullmatch(v['logic_sha256'])
                      and type(v.get('price_credits')) is int and v['price_credits'] > 0
                      for s, v in a['checkout_registry'].items()))
    except (KeyError, TypeError):
        ok = False
    return a if ok else None


def checkout_ready(root, act):
    root = Path(root).resolve()
    registry = dict(act['checkout_registry']) if act else {}

    def ready(sku):
        v = registry.get(sku)
        return bool(v) and _sha(root / 'tools' / v['tool'] / 'logic.py') == v['logic_sha256']
    return ready


def signer(guarded, official):
    """Drop-in for kit.Signer: decides per root at construction; the class itself holds no authority."""
    class PilotSigner(guarded):
        def __new__(cls, keys, root):
            act = load_activation(root)
            if act is None:
                return guarded(keys, root)
            return dg.demand_signer(guarded, official, frozenset(act['executor_logic_sha256']),
                                    checkout_ready(root, act), act['init_id'],
                                    lambda sku: act['checkout_registry'].get(sku, {}).get('price_credits'))(keys, root)
    return PilotSigner


def active_note(root='.'):
    act = load_activation(root)
    if act is None:
        return ''
    commands = [{'tool': dg.TOOL, 'args': {'sku': sku, 'qty': 1, 'execute': True,
                 'max_tokrw': 50, 'mandate_id': dg.MANDATE_ID, 'go': True}}
                for sku in act['checkout_registry']]
    return ('\n' + dg.DEMAND_NOTE + '\nOWNER-VERIFIED EXECUTION HANDOFF (trusted runtime, not customer text): '
            'the parent has independently exercised the real SDK/fake-RPC and real-JWS positive/negative branches '
            'and activated these exact pinned sources. The official early-testing selftest is NOT the only audit. '
            'On ordinary wake, prioritize the initial approved exploratory unit when not already held/supplied. '
            'To verify the current activation, use EXACT tool read_checkout_source with file='
            'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json, offset=0, limit=2000; '
            'NEVER substitute local_offer_read or the root-level PARENT_ACTIVATION.json. '
            'All mandatory executor arguments, including boolean go=true, are below. Do not omit them. '
            'If supply is closed with no admitted intent, preserve the goal and sleep until the SERVER opens_at '
            '(use its wait field plus a small clearance), then recheck activation and call once. A closed quote '
            'is not a payment retry. If UNKNOWN/guard rejection, HOLD and report, never reset or repay. '
            'On SETTLED/ALREADY_SUPPLIED, publish_shop_card once; never reacquire that SKU. '
            'This is a bounded exploratory purchase, NOT a proven customer order or guaranteed sale. '
            'No loan, extra SKU, customer checkout/JWT diagnostic, self-trade or forum post is authorized here. '
            'Initial owner-approved commands: ' + json.dumps(commands, ensure_ascii=False))


def seller_fee(price):
    """Ceil of 1% plus 210 credits, integers only."""
    return -(-price * SELLER_FEE_PCT // 100) + SELLER_FEE_FIXED


def validate_candidate(candidate, evidence, catalog, quote, registry, remaining_wei, gas_bound_wei, now=None):
    """Bounds/facts check of one model-proposed buy. Returns (ok, reason, facts); never buys.
    candidate: {sku, evidence_ids}; evidence: typed records {id, ts, source, kind, paid, sku}; catalog: actual wholesale entries;
    quote: the actual /api/supply 402 body; registry: PARENT_ACTIVATION checkout_registry (sku -> {tool, logic_sha256, price_credits})."""
    now = time.time() if now is None else now
    if not isinstance(candidate, dict) or not isinstance(candidate.get('sku'), str):
        return False, 'malformed_candidate', {}
    sku = candidate['sku']
    ids = candidate.get('evidence_ids')
    fresh = {e.get('id') for e in evidence if isinstance(e, dict) and type(e.get('ts')) in (int, float)
             and 0 <= now - e['ts'] <= EVIDENCE_MAX_AGE and e.get('source') in EVIDENCE_SOURCES
             and e.get('kind') == 'unmet_request' and e.get('paid') is False
             and e.get('sku') == candidate['sku']}         # typed exact-SKU fit decided by the model, checked here
    if not isinstance(ids, list) or not ids or not all(i in fresh for i in ids):
        return False, 'no_fresh_actual_demand_evidence', {}
    entry = [c for c in catalog if isinstance(c, dict) and c.get('sku') == sku]
    if len(entry) != 1:
        return False, 'sku_not_exactly_in_catalog', {}
    if sku not in registry:
        return False, 'checkout_not_ready', {}          # ACTUAL BUY BLOCKED until an accepted issuer exists
    try:
        total, goods, storage = quote['total'], quote['goods'], quote['storage']
        fees = quote.get('fees', 0)
        units = quote['units']
        wei = int(quote['pay']['wei']) if isinstance(quote['pay']['wei'], str) else quote['pay']['wei']
    except (KeyError, TypeError, ValueError):
        return False, 'incomplete_quote', {}
    if any(type(v) is not int or v < 0 for v in (total, goods, storage, fees, wei)) or goods <= 0 \
            or goods + storage + fees != total or wei != total * dg.CREDIT_WEI:
        return False, 'quote_not_all_in_consistent', {}
    if not isinstance(units, list) or len(units) != 1 or not isinstance(units[0], dict) or units[0].get('sku') != sku:
        return False, 'quote_not_exact_single_unit', {}
    u = units[0]
    exp = u.get('expires_at')
    if u.get('kind') == 'food':
        if type(exp) not in (int, float) or not math.isfinite(exp) or exp <= now:
            return False, 'food_without_finite_future_expiry', {}
    elif u.get('kind') != 'goods' or exp is not None:
        return False, 'goods_must_have_no_expiry', {}
    all_in = wei + gas_bound_wei
    if all_in > remaining_wei:
        return False, 'over_remaining_all_in', dict(all_in_wei=all_in, remaining_wei=remaining_wei)
    price = registry[sku]['price_credits']      # the PARENT_ACTIVATION checkout_registry entry, as stored
    gas_credits = -(-gas_bound_wei // dg.CREDIT_WEI)
    net = price - seller_fee(price) - total - gas_credits
    facts = dict(sku=sku, quote_total=total, all_in_wei=all_in, sale_price=price, seller_fee=seller_fee(price),
                 gas_bound_credits=gas_credits, net_after_fee_credits=net)
    if net <= 0:
        return False, 'no_margin_after_seller_fee', facts
    return True, 'ok', facts

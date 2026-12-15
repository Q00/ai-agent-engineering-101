"""Owned new-lot fact transport into the snapshot price pipeline (scope B1; no buying, no price choice).

Called by the parent execution consumer AFTER an exact confirmed acquisition. It only rebinds ONE existing SKU's
unit + receipt-based all-in cost / conservative max-gas upper bound in adaptive_price_bounds.json, re-pins
SNAPSHOT_ACTIVATION.original_bounds_sha256, runs the caller's genuine refresh (frozen native v4 via
price_snapshot) and, only if price_reader then prices the NEW unit at its fresh grade, calls publish_shop_card once.
It never chooses, clamps or invents a price or a market sample; native v4 + price_snapshot.guard + price_reader do.

Trust boundary (caller MUST authenticate independently; this module only enforces local field consistency):
  evidence  : confirmed-acquisition-v1 produced by the financial guard/native executor from the on-chain receipt
              of the exact signed quote (tx_hash, status, gas_used, effective gas price, value). A dict that merely
              looks right is NOT proof; we check bindings/arithmetic, not signatures or chain state.
  inventory : price_snapshot.collect_inventory() output of the official authenticated shop_inventory_read, fetched
              within INVENTORY_MAX_AGE. We check its raw sha, the unit's signed-cert fields, not the signature.
Cost: all_in_wei = value_wei + gas_used*effective_gas_price_wei; all_in_upper_wei = value_wei + max_gas_wei
(max_gas_wei = reserved gas_limit*max_fee >= actual gas fee). Credits are exact integer ceilings (credit_wei=10**15);
the wei facts are kept verbatim under skus[sku].acquisition_wei. value_wei must already include the mandatory
transaction fees of the quote; later storage fees/arrears are not known at acquisition and are not included.

Transition order; every intermediate state fails closed for every SKU (never old unit / old cost / legacy price):
  1 rejected proposal superseding the old one  -> active, no prices
  2 bounds rebind (atomic replace)             -> closed (activation bounds pin mismatch)
  3 activation original_bounds_sha256 re-pin   -> active, proposal hash/unit mismatch -> no prices
  4 caller refresh (genuine pipeline)          -> reader prices only new unit @ fresh grade, >= new floor
A crash between 2 and 3, or a failed refresh, is retryable only with the SAME evidence (exact provenance match).
Concurrency (honest limits): the task-local O_EXCL lease serialises only callers of this module; the in-process
price_refresh_hook._lock serialises only the lazy refresh thread of THIS process. A lazy refresh in another process
honours neither; if it loaded the old bounds, its proposal hashes the new bounds file but carries the old unit, so
price_reader drops that SKU (unit + new floor check) until the next refresh: unpriced, never unsafe. A stale lease
(crash) blocks further transitions until an operator removes it; reader state stays fail-closed meanwhile."""
import copy
import json
import os
import re
import time

import price_reader as pr
import price_snapshot as ps

EVIDENCE_SCHEMA = 'confirmed-acquisition-v1'
CREDIT_WEI = 10 ** 15
MAX_WEI = ps.MAX_CREDITS * CREDIT_WEI
INVENTORY_MAX_AGE = 300
LOCK_TIMEOUT = 120
LEASE = 'restock_price_transition.lease'
APPROVAL = 'evaluation/recurring-trade-100/OWNER_APPROVAL.json'
PUBLISHER = 'publish_shop_card'
REBOUND = ('unit', 'all_in_cost_credits', 'cost_upper_bound_credits', 'acquisition_wei')
TX_RE = re.compile(r'0x[0-9a-f]{64}\Z')
_write = ps.atomic_write


class Rejected(ValueError):
    pass


def _need(cond, why):
    if not cond:
        raise Rejected(why)


def _int(v, lo=0, hi=MAX_WEI):
    return type(v) is int and lo <= v <= hi


def _ceil_credits(wei):
    return -(-wei // CREDIT_WEI)


def _provenance(e):
    r = e['receipt']
    return {'credit_wei': CREDIT_WEI, 'tx_hash': e['tx_hash'], 'quote_id': e['quote']['quote_id'],
            'block_number': r['block_number'], 'gas_used': r['gas_used'],
            'effective_gas_price_wei': r['effective_gas_price_wei'], 'value_wei': e['value_wei'],
            'max_gas_wei': e['max_gas_wei'], 'all_in_wei': e['all_in_wei'], 'all_in_upper_wei': e['all_in_upper_wei']}


def check_evidence(e, b, allowed, shop):
    _need(isinstance(e, dict) and e.get('schema') == EVIDENCE_SCHEMA and e.get('confirmed') is True,
          'evidence_not_confirmed')
    sku, unit, q, r, tx = e.get('sku'), e.get('unit'), e.get('quote'), e.get('receipt'), e.get('tx_hash')
    _need(isinstance(sku, str) and sku in allowed and sku in b['skus'], 'sku_unsupported')
    s = b['skus'][sku]
    _need(e.get('kind') == s['kind'], 'kind_mismatch')
    _need(isinstance(shop, str) and e.get('shop') == shop, 'shop_mismatch')
    _need(isinstance(tx, str) and TX_RE.match(tx), 'tx_hash_invalid')
    v, mg, ai, up = (e.get(k) for k in ('value_wei', 'max_gas_wei', 'all_in_wei', 'all_in_upper_wei'))
    _need(_int(v, 1) and _int(mg) and _int(ai, 1) and _int(up, 1), 'wei_invalid')
    _need(isinstance(q, dict) and isinstance(q.get('quote_id'), str) and q['quote_id'] and q.get('sku') == sku
          and q.get('unit') == unit and type(q.get('value_wei')) is int and q['value_wei'] == v, 'quote_binding')
    _need(isinstance(r, dict) and r.get('tx_hash') == tx and type(r.get('status')) is int and r['status'] == 1
          and _int(r.get('block_number'), 1, 2 ** 63) and _int(r.get('gas_used'))
          and _int(r.get('effective_gas_price_wei')), 'receipt_binding')
    fee = r['gas_used'] * r['effective_gas_price_wei']
    _need(ai == v + fee, 'all_in_not_receipt_based')
    _need(mg >= fee and up == v + mg, 'upper_bound_invalid')
    _need(isinstance(unit, str) and unit.startswith('u-') and len(unit) <= 64
          and all(x['unit'] != unit for k, x in b['skus'].items() if k != sku)
          and (unit != s['unit'] or s.get('acquisition_wei') == _provenance(e)), 'unit_not_new')   # or same lot re-run
    return sku, unit


def check_inventory(inv, sku, unit, kind, shop, now):
    _need(isinstance(inv, dict) and inv.get('ok') is True and isinstance(inv.get('raw'), dict)
          and inv.get('raw_sha256') == ps.sha_bytes(ps.canon(inv['raw'])), 'inventory_unavailable_or_altered')
    t = inv.get('fetched_at')
    _need(ps.is_num(t) and now - INVENTORY_MAX_AGE <= t <= now + pr.FUTURE_SKEW, 'inventory_stale')
    hits = [u for u in inv['raw'].get('units') or [] if isinstance(u, dict) and u.get('unit') == unit]
    _need(len(hits) == 1, 'new_unit_not_in_inventory')
    u = hits[0]
    _need(u.get('sku') == sku and u.get('kind') == kind and u.get('grade') in ('A', 'B', 'C'), 'inventory_unit_mismatch')
    c = u.get('cert')
    cc = c.get('cert') if isinstance(c, dict) else None
    _need(isinstance(cc, dict) and isinstance(c.get('sig'), str) and c['sig'] and cc.get('unit') == unit
          and cc.get('sku') == sku and cc.get('shop') == shop and cc.get('kind') == kind
          and cc.get('grade') in (None, u['grade']), 'cert_mismatch')
    return u['grade']


def _activation(root, bounds_sha):
    try:
        a = ps.strict_load(os.path.join(root, ps.ACTIVATION))
    except (OSError, ValueError):
        raise Rejected('activation_unreadable')
    _need(isinstance(a, dict) and a.get('schema') == pr.SCHEMAS[0] and a.get('owner_message_id') == '1575301022505508996'
          and a.get('producer_source_sha256') == pr.PRODUCER_SHA256 and a.get('accepted') is True
          and a.get('generation_only') is not True and a.get('reader_sha256') == ps.sha_file(pr.__file__)
          and all(a.get(k) == ps.sha_file(os.path.join(root, f)) for k, f in pr.CLOSURE.items() if f != pr.BOUNDS),
          'activation_not_active')
    resume = a.get('original_bounds_sha256') != bounds_sha
    _need(resume or pr.activation(root)[0] == 'active', 'activation_not_active')
    return a, resume


def plan(root, e, inv, now, allowed, shop):
    """Pure validation: (activation, target_bounds, sku, unit, grade, resume). Raises Rejected; writes nothing."""
    try:
        b = ps.load_bounds(root)
    except (OSError, ValueError):
        raise Rejected('bounds_invalid')
    a, resume = _activation(root, ps.sha_file(os.path.join(root, ps.BOUNDS)))
    sku, unit = check_evidence(e, b, allowed, shop)
    grade = check_inventory(inv, sku, unit, b['skus'][sku]['kind'], shop, now)
    nb = copy.deepcopy(b)
    nb['skus'][sku].update(unit=unit, all_in_cost_credits=_ceil_credits(e['all_in_wei']),
                           cost_upper_bound_credits=_ceil_credits(e['all_in_upper_wei']), acquisition_wei=_provenance(e))
    _need(not resume or nb == b, 'bounds_pin_mismatch_not_this_lot')     # crash resume: same lot only
    try:
        floor = ps.sku_floor(nb, sku)
    except ValueError:
        raise Rejected('cost_out_of_range')
    _need(floor <= nb['skus'][sku]['ceiling_credits'], 'floor_exceeds_ceiling')
    return a, nb, sku, unit, grade, resume, floor


def _allowed(root):
    try:
        skus = ps.strict_load(os.path.join(root, APPROVAL)).get('initial_eligible_skus')
    except (OSError, ValueError, AttributeError):
        raise Rejected('owner_approval_unavailable')
    _need(isinstance(skus, list) and all(isinstance(s, str) for s in skus), 'owner_approval_unavailable')
    return tuple(skus)


def _reject_proposal(root, reason):
    _write(os.path.join(root, ps.PROPOSAL), {'schema': ps.PROPOSAL_SCHEMA, 'status': 'rejected',
                                             'generated_at': int(time.time()), 'reason': reason, 'prices': {}})


def transition(root, evidence, inventory, refresh, call_tool, now=None, allowed_skus=None, shop='kimchyoungman'):
    """refresh(root) -> proposal record (production: lambda r: price_refresh_hook.refresh_now(r, call_tool, own_shops)).
    call_tool: the toolbox base call (never re-enters the lazy hook). Returns a result dict; raises Rejected before
    any write, or propagates an I/O error mid-transition (state on disk is then fail-closed, see module doc)."""
    import price_refresh_hook as hook
    root = str(root)
    now = time.time() if now is None else now
    allowed = _allowed(root) if allowed_skus is None else tuple(allowed_skus)
    planned = plan(root, evidence, inventory, now, allowed, shop)
    lease = os.path.join(root, LEASE)
    try:
        fd = os.open(lease, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise Rejected('transition_lease_held')
    with os.fdopen(fd, 'w') as f:
        json.dump({'pid': os.getpid(), 'sku': planned[2], 'unit': planned[3], 'started_at': time.time()}, f)
    if not hook._lock.acquire(timeout=LOCK_TIMEOUT):
        os.unlink(lease)
        raise Rejected('refresh_busy')
    try:
        a, nb, sku, unit, grade, resume, floor = plan(root, evidence, inventory, now, allowed, shop)   # re-check
        _need(nb == planned[1], 'state_changed_before_lock')
        pins = {k: a[k] for k, f in pr.CLOSURE.items() if f != pr.BOUNDS}
        _reject_proposal(root, 'restock_rebind_pending:%s' % sku)
        bpath = os.path.join(root, ps.BOUNDS)
        if ps.load_bounds(root) != nb:                        # idempotent for a resumed/retried same lot
            _write(bpath, nb)
        _need(ps.load_bounds(root) == nb, 'bounds_write_mismatch')
        _need(all(ps.sha_file(os.path.join(root, pr.CLOSURE[k])) == v for k, v in pins.items()), 'source_pin_drift')
        _write(os.path.join(root, ps.ACTIVATION), dict(a, original_bounds_sha256=ps.sha_file(bpath)))
        _need(pr.activation(root)[0] == 'active', 'activation_not_active_after_repin')
        out = {'sku': sku, 'unit': unit, 'grade': grade, 'resumed': resume, 'floor': floor,
               'all_in_cost_credits': nb['skus'][sku]['all_in_cost_credits'],
               'cost_upper_bound_credits': nb['skus'][sku]['cost_upper_bound_credits'],
               'bounds_sha256': ps.sha_file(bpath), 'price': None, 'published': None}
        try:
            rec = refresh(root)
            out['proposal_status'] = rec.get('status') if isinstance(rec, dict) else None
        except Exception as e:                                   # same fail-closed supersede as the lazy hook
            _reject_proposal(root, 'restock_refresh_error:%s' % type(e).__name__)
            out.update(status='refresh_failed', error=type(e).__name__)
            return out
        price = pr.price_for(root, sku, grades={unit: grade})
        if price is None:
            out['status'] = 'not_priced'
            return out
        out['price'] = price
        try:
            res = call_tool(PUBLISHER, {})
            inner = res.get('result') if isinstance(res, dict) else None
            ok = isinstance(res, dict) and res.get('ok') is True and isinstance(inner, dict) and inner.get('ok') is True
            out['published'] = 'ok' if ok else 'failed'
        except Exception as e:
            out['published'] = 'error:%s' % type(e).__name__
        out['status'] = 'published' if out['published'] == 'ok' else 'priced_publish_failed'
        return out
    finally:
        hook._lock.release()
        os.unlink(lease)

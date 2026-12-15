"""PARENT-ONLY deploy helper for the exact one-unit existing-stock sale phase.

  check                       read-only preflight (no writes): pins, hold-maintenance approval vs current source,
                              native reader state/TTL, registry==reader binding, READ-ONLY /api/inventory (same
                              getter as batch_capture.probe_inventory) -> sell_phase.admit with the real market
                              public key. Prints counts/ids/prices only (no cookie, key, cert sig, JWT).
  deploy  --approval A.json   one SKU only, parent-accepted sell-phase approval: re-admits against a fresh read-only
                              snapshot, consumes the nonce, writes SALE_PHASE_ACTIVATION.json atomically. It does NOT
                              restart anything; the running runtime picks it up only through activate_from_file()
                              called right after hold_maintenance.install() at the parent's next exact restart.
  rollback                    moves SALE_PHASE_ACTIVATION.json aside (activate_from_file then keeps full maintenance).

Child agents must never run deploy/rollback (exit 3 without --parent)."""
import argparse
import hashlib
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
import sell_phase as sp  # noqa: E402
import hold_maintenance as hm  # noqa: E402

ACTIVATION = HERE / 'SALE_PHASE_ACTIVATION.json'
LEDGER = HERE / 'SALE_PHASE_NONCES.json'
INVENTORY_URL = 'http://127.0.0.1:18840/api/inventory'


def read_inventory(root=ROOT, timeout=10):
    """READ-ONLY GET (batch_capture.probe_inventory getter). Returns the snapshot in memory only."""
    key = (Path(root) / '.kit' / 'app.key').read_text(encoding='utf-8').strip()
    req = urllib.request.Request(INVENTORY_URL, headers={'Cookie': 'miniapp_access=' + key}, method='GET')
    t = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.load(r)
    return {'fetched_at': t, 'units': (data or {}).get('units', []) if isinstance(data, dict) else []}


def _unit_summary(u, now):
    c = u.get('cert') if isinstance(u.get('cert'), dict) else {}
    x = u.get('expires_at')
    return {'sku': u.get('sku'), 'unit': u.get('unit'), 'grade': u.get('grade'), 'kind': u.get('kind'),
            'has_cert': isinstance(c.get('cert'), dict) and isinstance(c.get('sig'), str),
            'cost': u.get('cost'), 'expires_at': x,
            'expired': (type(x) in (int, float) and x <= now)}


def hold_approval_status():
    cur = hm.source_hash()
    out = []
    for p in sorted(HERE.glob('*.json')):
        try:
            a = json.loads(p.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if isinstance(a, dict) and a.get('schema') == hm.APPROVAL_SCHEMA:
            out.append({'file': p.name, 'parent_accepted': a.get('parent_accepted'),
                        'source_sha256_matches_current': a.get('source_sha256') == cur})
    return {'current_hold_maintenance_sha256': cur, 'approvals': out}


def check(root=ROOT, now=None):
    now = time.time() if now is None else now
    rep = {'check_only': True, 'writes': 0, 'pins': sp.source_pins(root), 'hold': hold_approval_status()}
    state, _ = sp.native_reader(root)
    mode, prices = state(str(root), now, None)
    bounds = json.loads((Path(root) / sp.BOUNDS_REL).read_text(encoding='utf-8'))
    prop = json.loads((Path(root) / sp.PROPOSAL_REL).read_text(encoding='utf-8'))
    reg = json.loads((Path(root) / sp.REGISTRY_REL).read_text(encoding='utf-8'))['checkout_registry']
    ttl = prop['generated_at'] + bounds['max_policy_age_seconds']
    rep['reader'] = {'mode': mode, 'prices': prices, 'proposal_generated_at': prop['generated_at'],
                     'ttl_expires_at': ttl, 'ttl_expired': not now < ttl,
                     'proposal_prices': {k: v.get('price') for k, v in (prop.get('prices') or {}).items()},
                     'registry_prices': {k: (v or {}).get('price_credits') for k, v in reg.items()}}
    try:
        snap = read_inventory(root)
        rep['inventory'] = {'ok': True, 'fetched_at': snap['fetched_at'], 'unit_count': len(snap['units']),
                            'units': [_unit_summary(u, now) for u in snap['units'] if isinstance(u, dict)]}
    except Exception as e:
        snap = None
        rep['inventory'] = {'ok': False, 'error': f'{type(e).__name__}:{str(e)[:160]}'}
    if snap is not None:
        skus = sorted({u.get('sku') for u in snap['units'] if isinstance(u, dict) and u.get('sku') in bounds['skus']})
        a = sp.approval_template(root, now)   # dry-run shape only: never written, never accepted
        a.update(approved=True, parent_accepted_sell_phase=True, owner_message_id='0', skus=skus or ['G00000000'],
                 expires_at=now + 600)
        r = sp.admit(root, a, snap, now)
        rep['dry_admit'] = {'admitted': {k: {'unit': v['unit'], 'price': v['price']} for k, v in r['admitted'].items()},
                            'refused': r['refused'], 'problems': r['problems']}
        rep['actual_saleable_quantity'] = len(r['admitted'])
    else:
        rep['actual_saleable_quantity'] = 0
    blockers = []
    if mode != 'active' or not prices:
        blockers.append(f'reader_{mode}_prices_{len(prices)}')
    if rep['reader']['ttl_expired']:
        blockers.append('market_ai_price_ttl_expired_needs_fresh_market_ai_decision')
    if not any(x['source_sha256_matches_current'] and x['parent_accepted'] for x in rep['hold']['approvals']):
        blockers.append('hold_maintenance_source_changed_parent_reapproval_required')
    if rep['actual_saleable_quantity'] == 0:
        blockers.append('actual_sale_inventory_zero_needs_real_purchase')
    rep['blockers'], rep['deploy_ready'] = blockers, not blockers
    return rep


def deploy(approval_path, root=ROOT, now=None):
    now = time.time() if now is None else now
    a = json.loads(Path(approval_path).read_text(encoding='utf-8'))
    if not (isinstance(a.get('skus'), list) and len(a['skus']) == 1):
        return {'deployed': False, 'reason': 'exactly_one_sku_required'}
    led = sp.NonceLedger(LEDGER)
    r = sp.admit(root, a, read_inventory(root), now, led.consumed())
    if not r['active'] or len(r['admitted']) != 1:
        return {'deployed': False, 'reason': 'admission_failed', 'problems': r['problems'], 'refused': r['refused']}
    led.consume(a['nonce'])
    rec = {'schema': 'sale-phase-activation-v1', 'approval': a,
           'approval_sha256': hashlib.sha256(Path(approval_path).read_bytes()).hexdigest(),
           'admitted_at_deploy': r['admitted'], 'deployed_at': now}
    tmp = ACTIVATION.with_name(ACTIVATION.name + '.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(rec, f, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, ACTIVATION)
    return {'deployed': True, 'activation': str(ACTIVATION), 'admitted': r['admitted'],
            'restart_required': 'parent exact restart with activate_from_file() after hold_maintenance.install()'}


def rollback():
    if not ACTIVATION.exists():
        return {'rolled_back': False, 'reason': 'no_activation'}
    dst = ACTIVATION.with_name(f'SALE_PHASE_ACTIVATION.rolledback-{int(time.time())}.json')
    os.replace(ACTIVATION, dst)
    hm.disable_sale_phase()   # in-process callers close immediately; a running server closes at its next check
    return {'rolled_back': True, 'moved_to': dst.name}


def activate_from_file(kit, root=ROOT, path=ACTIVATION, now=None):
    """Runtime hook (call right after hold_maintenance.install). Re-admits on a FRESH read-only snapshot with the
    recorded approval (nonce already consumed by deploy, so it is checked against an empty set here) and enables
    the gate only for the same single SKU/unit/price. Any failure leaves full maintenance."""
    try:
        rec = json.loads(Path(path).read_text(encoding='utf-8'))
        a = rec['approval']
        r = sp.admit(root, a, read_inventory(root), now)
        if r['admitted'] != {k: v for k, v in rec['admitted_at_deploy'].items() if k in r['admitted']} \
                or set(r['admitted']) != set(rec['admitted_at_deploy']):
            return {'enabled': False, 'reason': 'admission_changed_since_deploy'}
        return sp.enable_sale_phase(kit, root, sp.SaleGate(r['admitted'], a['expires_at']))
    except Exception as e:
        return {'enabled': False, 'reason': f'{type(e).__name__}:{str(e)[:160]}'}


def main(argv=None):
    ap = argparse.ArgumentParser(prog='sale_phase_deploy')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('cmd', nargs='?', choices=['deploy', 'rollback'])
    ap.add_argument('--approval')
    ap.add_argument('--parent', action='store_true', help='required for deploy/rollback (parent only)')
    a = ap.parse_args(argv)
    if a.check or a.cmd is None:
        out = check()
        print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
        return 0
    if not a.parent:
        print(json.dumps({'refused': 'parent_only'}))
        return 3
    out = deploy(a.approval) if a.cmd == 'deploy' else rollback()
    print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    return 0 if out.get('deployed') or out.get('rolled_back') else 2


if __name__ == '__main__':
    sys.exit(main())

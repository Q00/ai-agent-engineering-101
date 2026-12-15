"""Owned checkout producer bridge for owner batch 1575881874717548565 (stage-owned, versioned, NOT applied).

Binds  authentic unit/cert/current grade/expiry + actual confirmed supplier quote cost (owner-batch DB evidence)
     + Market-AI chosen resale price (recorded batch decision)
  ->   cost register   (adaptive_price_bounds.json skus[sku], same shape as the existing entries)
       price register  (PARENT_ACTIVATION.json checkout_registry[sku], exact key set the generic@6 loader requires)
       checkout eligibility + journal (demand_checkout_records/<sku>.json, demand-checkout-journal-v1, empty holds)

inspect_ready(...)       read-only readiness + exact producer plan (advisory; never counts as registration)
apply_after_confirm(...) the producer registration; requires a CONFIRMED purchase row of the SAME owner batch
                         (amendment installed, not revoked, decision -> signed unit -> confirmed outcome).
No network, no JWT, no wallet. Writes only under an explicit --target-root; the real ROOT needs --live AND
--ack-snapshot-repin (parent only). Prices are never computed here: resale = recorded Market-AI resale_credits,
floor check uses price_reader.floor_price loaded by exact sha pin; the native producer (frozen
adaptive_price_refresh@4) stays unchanged and is the only thing that turns the cost register into a price.
"""
import argparse
import hashlib
import json
import math
import os
import sqlite3
import sys
import time
from pathlib import Path

VERSION = 'checkout-bridge-v1'
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BATCH_ID = 'owner-batch-1575881874717548565'
BATCH_SCHEMA_VERSION = 'owner-finite-batch-amendment-v1'
DB_REL = '.kit/recurring_trade_100_v1.sqlite3'
CREDIT_WEI = 10 ** 15
SNAPSHOT_MAX_AGE = 600

CHECKOUT_ACTIVATION_REL = 'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json'
SNAPSHOT_ACTIVATION_REL = 'evaluation/market-pricing-claude/SNAPSHOT_ACTIVATION.json'
BOUNDS_REL = 'adaptive_price_bounds.json'
WRAPPER_REL = 'tools/generic_sku_checkout/logic.py'
PERMISSION_REL = 'tools/generic_sku_checkout/permission.yml'
GENERIC6_REL = 'tools/.deprecated/generic_sku_checkout@6/logic.py'
FROZEN_V9_REL = 'evaluation/price-and-demand-claude/frozen-checkout-v9.py'
READER_REL = 'price_reader.py'
JOURNAL_DIR = 'demand_checkout_records'
JOURNAL_SCHEMA = 'demand-checkout-journal-v1'
REGISTRY_KEYS = {'tool', 'logic_sha256', 'price_credits', 'journal_id', 'kind'}

# Source pins observed 2026-11-27 (read-only). Any drift => fail closed.
PINS = {
    WRAPPER_REL: '3f20f986172550245477499b1b270117efb6103c1b2cacfa86781d6d301d8579',
    PERMISSION_REL: '3efffaff74b058a6e2cf7919669eaf826087b112f68ad4238ef74a09ed5c4cbc',
    GENERIC6_REL: 'b719b48805fd52efe3b979f1d2ab63b2f5e0b9622ffca18909622bb7c617abd8',
    FROZEN_V9_REL: 'f6df69c72ba70611ae8adbfc29c4956dfd2d5be168f4808283c0e010792e15f7',
    READER_REL: '80e10f388b6aabf673e162541ba27d478f50195a8965267bc5592343178ee30f',
    'price_snapshot.py': '26d9d9e7625b23919e207828be4d43198a373edd4cbef5233bb385904d04fda2',
    'frozen/adaptive_price_refresh@4.logic.py': '0ee41d16dd9832e3ed2186f00a5067a5f557a735a8d633362366bdc3cdfa071b',
}

# Exact structural facts (file:line) that keep a NEW SKU out of production checkout without official changes.
STRUCTURAL_BLOCKERS = [
    {'file': PERMISSION_REL, 'line': 5, 'what': 'permission.write allowlists only demand_checkout_records/'
     '{Ge7c7a1f6,Gee21123c,Gfb75cab6}.json(+.tmp,.lock); frozen v9 run() writes path+.tmp/lock for the new SKU '
     '-> sandbox denies -> checkout_failed. Needs an official generic_sku_checkout@10 forge (prohibited here).'},
    {'file': READER_REL, 'line': '20-21,76', 'function': 'activation',
     'what': 'CLOSURE pins original_bounds_sha256 = sha(adaptive_price_bounds.json); writing the cost register '
     'changes that sha -> mode closed -> price_for None for EVERY SKU until the parent re-pins '
     + SNAPSHOT_ACTIVATION_REL + ' and the native producer regenerates adaptive_price_proposal.json.'},
    {'file': READER_REL, 'line': 110, 'function': '_proposal_prices',
     'what': 'bounds.skus[sku].unit is ONE unit; a second unit of an already-stocked SKU cannot be priced '
     '(this bridge fails closed with register_mismatch instead of rebinding).'},
    {'file': GENERIC6_REL, 'line': 38, 'function': 'run', 'what': 'G02f9f99c is hard-excluded (kimchi route).'},
]
BLOCKER_LABEL = '시장AI 공식수정 없이는 구조적으로 막힘'


class Refuse(Exception):
    pass


def canon(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def sha(b):
    return hashlib.sha256(b).hexdigest()


def _strict_load(path):
    def pairs(kv):
        d = {}
        for k, v in kv:
            if k in d:
                raise ValueError('duplicate_key')
            d[k] = v
        return d
    with open(path, encoding='utf-8') as f:
        return json.load(f, object_pairs_hook=pairs, parse_constant=lambda c: (_ for _ in ()).throw(ValueError(c)))


def _int(v, lo=1):
    return type(v) is int and v >= lo


def source_pins(root):
    out = {}
    for rel, want in PINS.items():
        try:
            got = sha((Path(root) / rel).read_bytes())
        except OSError:
            got = None
        out[rel] = {'expected': want, 'actual': got, 'ok': got == want}
    return out


def _floor_fn(root):
    """price_reader.floor_price, exec'd only when the file matches the pin (stdlib-only, no I/O at import)."""
    raw = (Path(root) / READER_REL).read_bytes()
    if sha(raw) != PINS[READER_REL]:
        raise Refuse('source_mismatch:' + READER_REL)
    ns = {'__name__': 'price_reader_pinned', '__file__': str(Path(root) / READER_REL)}
    exec(compile(raw, READER_REL, 'exec'), ns, ns)
    return ns['floor_price'], ns['activation']


def _units(snapshot):
    if isinstance(snapshot, dict) and isinstance(snapshot.get('data'), dict):
        snapshot = snapshot['data']
    u = snapshot.get('units') if isinstance(snapshot, dict) else None
    if not isinstance(u, list):
        raise Refuse('snapshot_malformed')
    return u


def load_evidence(db_path, sku):
    """Owner-batch authority, read-only: amendment installed/not revoked, Market-AI decision for this SKU, and the
    LATEST signed unit with a CONFIRMED outcome (tx_hash == signed_hash). Never an unconditional caller-SKU allow."""
    con = sqlite3.connect(Path(db_path).resolve().as_uri() + '?mode=ro', uri=True)
    try:
        names = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
        if 'batch_amendment' not in names:
            raise Refuse('owner_batch_amendment_not_installed')
        v = con.execute('select version from batch_amendment').fetchall()
        if len(v) != 1 or v[0][0] != BATCH_SCHEMA_VERSION:
            raise Refuse('owner_batch_amendment_version')
        if con.execute('select count(*) from batch_revocations').fetchone()[0]:
            raise Refuse('owner_batch_amendment_revoked')
        rows = con.execute(
            "select u.id, u.decision_id, u.quote_id, u.credits, u.max_gas_wei, u.total_wei, u.signed_hash, "
            "o.tx_hash, o.facts, d.decision from batch_units u join batch_outcomes o on o.intent_id = u.id "
            "join batch_decisions d on d.id = u.decision_id where u.sku = ? and u.status = 'signed' "
            "and o.status = 'confirmed' order by u.id desc", (sku,)).fetchall()
        unknown = con.execute("select count(*) from batch_units u left join batch_outcomes o on o.intent_id = u.id "
                              "where u.sku = ? and (o.status is null or o.status = 'unknown')", (sku,)).fetchone()[0]
    finally:
        con.close()
    if not rows:
        raise Refuse('no_confirmed_owner_batch_purchase_for_sku')
    uid, did, qid, credits, max_gas, total, signed, tx, facts, dec = rows[0]
    if not tx or tx != signed:
        raise Refuse('outcome_tx_mismatch')
    d = json.loads(dec)
    f = json.loads(facts) if facts else {}
    if d.get('sku') != sku or not _int(d.get('resale_credits')):
        raise Refuse('decision_sku_or_resale_mismatch')
    return {'unit_row': uid, 'decision_id': did, 'quote_id': qid, 'credits': int(credits), 'max_gas_wei':
            int(max_gas), 'total_wei': int(total), 'tx_hash': tx, 'facts': f if isinstance(f, dict) else {},
            'decision': d, 'unresolved_same_sku': unknown}


def _cost(ev):
    f = ev['facts']
    value = ev['credits'] * CREDIT_WEI
    upper = ev['total_wei']
    gu, gp = f.get('gas_used'), f.get('effective_gas_price_wei')
    actual = value + gu * gp if _int(gu, 0) and _int(gp, 0) else upper   # no receipt gas => conservative upper
    acq = {'quote_id': ev['quote_id'], 'tx_hash': ev['tx_hash'], 'value_wei': value, 'all_in_wei': actual,
           'all_in_upper_wei': upper, 'max_gas_wei': ev['max_gas_wei'], 'credit_wei': CREDIT_WEI}
    for k in ('gas_used', 'effective_gas_price_wei', 'block_number'):
        if _int(f.get(k), 0):
            acq[k] = f[k]
    return -(-actual // CREDIT_WEI), -(-upper // CREDIT_WEI), acq


def inspect_ready(sku, snapshot, *, root=ROOT, db_path=None, evidence=None, now=None, cert_verifier=None,
                  shop=None, expected_name=None, snapshot_max_age=SNAPSHOT_MAX_AGE):
    """Read-only. Returns {'ready': bool, 'reason', 'plan'?}. 'ready' means the producer MAY register after the
    confirmed purchase; it is advisory and does not register anything."""
    now = time.time() if now is None else now
    root = Path(root)
    out = {'version': VERSION, 'sku': sku, 'ready': False, 'registered': False, 'advisory_only': True,
           'structural_blockers': STRUCTURAL_BLOCKERS, 'blocker_label': BLOCKER_LABEL}
    try:
        pins = source_pins(root)
        bad = [k for k, v in pins.items() if not v['ok']]
        if bad:
            raise Refuse('source_mismatch:' + ','.join(bad))
        if not (isinstance(sku, str) and len(sku) == 9 and sku[0] == 'G'
                and all(c in '0123456789abcdefABCDEF' for c in sku[1:])) or sku == 'G02f9f99c':
            raise Refuse('invalid_sku')
        ev = evidence if evidence is not None else load_evidence(db_path or root / DB_REL, sku)
        if ev.get('unresolved_same_sku'):
            raise Refuse('unresolved_purchase_same_sku')
        d = ev['decision']
        resale = d['resale_credits']
        t = snapshot.get('fetched_at') if isinstance(snapshot, dict) else None
        if not (type(t) in (int, float) and math.isfinite(t) and now - snapshot_max_age <= t <= now + 60):
            raise Refuse('snapshot_stale_or_undated')
        units = [u for u in _units(snapshot) if isinstance(u, dict) and u.get('sku') == sku]
        if not units:
            raise Refuse('unit_unknown')
        # the snapshot unit is ALWAYS the exact unit named by the confirmed facts (one unit or many): a different
        # unit of the same SKU is never accepted as this purchase's supply
        want = ev['facts'].get('unit')
        u = next((x for x in units if isinstance(want, str) and want and x.get('unit') == want), None)
        if u is None:
            raise Refuse('unit_not_confirmed_purchase' if len(units) == 1 else 'unit_ambiguous')
        f_ = ev['facts']
        if (f_.get('sku') not in (None, sku) or ('grade' in f_ and f_['grade'] != u.get('grade'))
                or ('expires_at' in f_ and f_['expires_at'] != u.get('expires_at'))
                or ('cost' in f_ and f_['cost'] != ev['credits'])):
            raise Refuse('confirmed_facts_identity_mismatch')
        c = u.get('cert')
        cc = c.get('cert') if isinstance(c, dict) else None
        if not (isinstance(cc, dict) and isinstance(c.get('sig'), str) and c['sig']):
            raise Refuse('cert_missing')
        if cc.get('unit') != u.get('unit') or cc.get('sku') != sku or (shop is not None and cc.get('shop') != shop):
            raise Refuse('cert_binding_mismatch')
        sig_level = 'presence_only_no_market_pubkey'
        if cert_verifier is not None:
            if cert_verifier(cc, c['sig']) is not True:
                raise Refuse('cert_signature_rejected')
            sig_level = 'verified'
        grade = u.get('grade')
        if grade not in ('A', 'B', 'C'):
            raise Refuse('grade_rejected')
        if cc.get('grade') != grade:
            raise Refuse('grade_changed_since_cert')
        want_grade = (d.get('customer_conditions') or {}).get('grade')
        if want_grade is not None and want_grade != grade:
            raise Refuse('grade_not_customer_condition')
        kind = u.get('kind')
        if kind not in ('goods', 'food') or cc.get('kind') != kind:
            raise Refuse('kind_mismatch')
        x = u.get('expires_at')
        if kind == 'goods' and x is not None:
            raise Refuse('expiry_mismatch')
        if kind == 'food' and not (type(x) in (int, float) and math.isfinite(x) and x > now):
            raise Refuse('expired')
        if x != cc.get('expires_at') and not (type(x) in (int, float) and x == cc.get('expires_at')):
            raise Refuse('expiry_mismatch')
        name = ev['facts'].get('name', expected_name)
        if not isinstance(name, str) or not name or name != u.get('name'):
            raise Refuse('name_mismatch')
        if u.get('cost') != ev['credits']:
            raise Refuse('cost_mismatch')
        all_in, upper, acq = _cost(ev)
        floor_price, _ = _floor_fn(root)
        bounds = _strict_load(root / BOUNDS_REL)
        floor = floor_price(max(all_in, upper), bounds['seller_fee'])
        if resale < floor:
            raise Refuse(f'below_cost:resale={resale}<floor={floor}')
        cost_entry = {'acquisition_wei': acq, 'all_in_cost_credits': all_in, 'ceiling_credits': resale,
                      'cost_upper_bound_credits': upper, 'kind': kind, 'offered_warranty_hours': 0,
                      'unit': u['unit']}
        own = sha((root / WRAPPER_REL).read_bytes())
        jid = 'ob_' + sha(f'{BATCH_ID}|{ev["decision_id"]}|{sku}'.encode())[:32]
        price_entry = {'tool': 'generic_sku_checkout', 'logic_sha256': own, 'price_credits': resale,
                       'journal_id': jid, 'kind': kind}
        journal = {'schema': JOURNAL_SCHEMA, 'sku': sku, 'journal_id': jid, 'reservations': {}}
        _check_registers(root, sku, cost_entry, price_entry, journal)
        out.update(ready=True, reason=None, plan={
            'cost_register': {'file': BOUNDS_REL, 'key': ['skus', sku], 'entry': cost_entry},
            'price_register': {'file': CHECKOUT_ACTIVATION_REL, 'key': ['checkout_registry', sku],
                               'entry': price_entry},
            'journal': {'file': f'{JOURNAL_DIR}/{sku}.json', 'initial': journal},
            'observed': {'unit': u['unit'], 'grade': grade, 'expires_at': x, 'cert_sha256': sha(canon(c)),
                         'cert_signature': sig_level, 'snapshot_fetched_at': t, 'name': name,
                         'floor_credits': floor, 'resale_credits_market_ai': resale,
                         'decision_id': ev['decision_id'], 'quote_id': ev['quote_id'], 'tx_hash': ev['tx_hash']},
            'source_pins': {k: v['actual'] for k, v in pins.items()}})
    except Refuse as e:
        out['reason'] = str(e)
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as e:
        out['reason'] = f'fail_closed:{type(e).__name__}:{e}'
    return out


def _check_registers(root, sku, cost_entry, price_entry, journal):
    """Existing state must be absent or IDENTICAL; signed holds are never rewritten."""
    b = _strict_load(root / BOUNDS_REL)
    old = b.get('skus', {}).get(sku)
    if old is not None and old != cost_entry:
        raise Refuse('register_mismatch:cost')
    a = _strict_load(root / CHECKOUT_ACTIVATION_REL)
    if a.get('accepted') is not True or not isinstance(a.get('checkout_registry'), dict):
        raise Refuse('checkout_activation_not_accepted')
    old = a['checkout_registry'].get(sku)
    if old is not None and old != price_entry:
        raise Refuse('register_mismatch:price')
    jp = root / JOURNAL_DIR / f'{sku}.json'
    if jp.exists():
        st = _strict_load(jp)
        if not (isinstance(st, dict) and set(st) == set(journal) and st['schema'] == JOURNAL_SCHEMA
                and st['sku'] == sku and st['journal_id'] == journal['journal_id']
                and isinstance(st['reservations'], dict)):
            raise Refuse('register_mismatch:journal')


def _atomic_json(path, obj):
    tmp = Path(str(path) + '.bridge.tmp')
    with open(tmp, 'x', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def apply_after_confirm(sku, snapshot, *, root, inspected, live=False, ack_snapshot_repin=False, **kw):
    """Producer registration. Re-runs inspect on a FRESH snapshot and requires it to match the earlier inspection
    (same unit/grade/expiry/cert/cost/price). Writes journal (exclusive create), price register, cost register."""
    root = Path(root).resolve()
    if root == ROOT.resolve() and not (live and ack_snapshot_repin):
        return {'applied': False, 'reason': 'live_root_requires_--live_and_--ack-snapshot-repin'}
    if not (isinstance(inspected, dict) and inspected.get('ready') is True):
        return {'applied': False, 'reason': 'inspection_not_ready'}
    now = inspect_ready(sku, snapshot, root=root, **kw)
    if not now['ready']:
        return {'applied': False, 'reason': now['reason']}
    p0, p1 = inspected['plan'], now['plan']
    for k in ('unit', 'grade', 'expires_at', 'cert_sha256', 'resale_credits_market_ai', 'quote_id', 'tx_hash'):
        if p0['observed'][k] != p1['observed'][k]:
            return {'applied': False, 'reason': f'changed_since_inspect:{k}'}
    if (p0['cost_register'], p0['price_register'], p0['journal']) != \
            (p1['cost_register'], p1['price_register'], p1['journal']):
        return {'applied': False, 'reason': 'register_plan_changed'}
    bp, ap, jp = root / BOUNDS_REL, root / CHECKOUT_ACTIVATION_REL, root / JOURNAL_DIR / f'{sku}.json'
    saved = {bp: bp.read_bytes(), ap: ap.read_bytes()}
    created = False
    try:
        if not jp.exists():
            with open(jp, 'x', encoding='utf-8') as f:
                json.dump(p1['journal']['initial'], f, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            created = True
        a = _strict_load(ap)
        a['checkout_registry'][sku] = p1['price_register']['entry']
        _atomic_json(ap, a)
        b = _strict_load(bp)
        b['skus'][sku] = p1['cost_register']['entry']
        _atomic_json(bp, b)
    except BaseException:
        for path, raw in saved.items():
            path.write_bytes(raw)
        if created:
            jp.unlink()
        raise
    _, activation = _floor_fn(root)
    mode, _ = activation(str(root))
    return {'applied': True, 'registered': True, 'advisory_only': False, 'sku': sku, 'root': str(root),
            'journal_created': created, 'bounds_sha256_after': sha(bp.read_bytes()),
            'checkout_activation_sha256_after': sha(ap.read_bytes()), 'price_reader_mode_after': mode,
            'parent_next': [] if mode != 'closed' else [
                'price_reader closed by bounds pin: parent re-pins ' + SNAPSHOT_ACTIVATION_REL
                + ' original_bounds_sha256 and reruns the unchanged native producer'],
            'plan': p1}


def plan_existing(root=ROOT, capture=None):
    """Read-only registration status for the existing (old4) bounds SKUs; capture is labelled stale data."""
    root = Path(root)
    b = _strict_load(root / BOUNDS_REL)
    a = _strict_load(root / CHECKOUT_ACTIVATION_REL)
    own = sha((root / WRAPPER_REL).read_bytes())
    cap = {}
    if capture:
        st = os.stat(capture)
        for u in _units(_strict_load(capture)):
            cap[u.get('sku')] = {'unit': u.get('unit'), 'grade': u.get('grade'), 'cert_grade':
                                 (u.get('cert') or {}).get('cert', {}).get('grade'), 'cost': u.get('cost'),
                                 'expires_at': u.get('expires_at'), 'label': 'STALE_CAPTURE_mtime_%d' % st.st_mtime}
    out = {}
    for sku, e in sorted(b['skus'].items()):
        r = a.get('checkout_registry', {}).get(sku)
        out[sku] = {'cost_register': True, 'bounds_unit': e.get('unit'),
                    'price_register': bool(isinstance(r, dict) and set(r) == REGISTRY_KEYS and r['logic_sha256'] == own),
                    'journal': (root / JOURNAL_DIR / f'{sku}.json').is_file(),
                    'generic_route': sku != 'G02f9f99c', 'captured_inventory': cap.get(sku)}
    return out


def _main(argv=None):
    ap = argparse.ArgumentParser(description='checkout bridge: dry-run by default; never network/JWT')
    ap.add_argument('mode', choices=['inspect', 'apply', 'plan-existing'])
    ap.add_argument('--sku')
    ap.add_argument('--snapshot', help='JSON of a FRESH /api/inventory read incl. fetched_at')
    ap.add_argument('--db', help='owner batch sqlite (default ROOT/' + DB_REL + ', opened read-only)')
    ap.add_argument('--target-root', default=str(ROOT))
    ap.add_argument('--inspected', help='JSON output of the earlier inspect run (apply)')
    ap.add_argument('--expected-name', help='supplier quote item name when confirmed facts carry none')
    ap.add_argument('--shop')
    ap.add_argument('--capture')
    ap.add_argument('--live', action='store_true')
    ap.add_argument('--ack-snapshot-repin', action='store_true')
    o = ap.parse_args(argv)
    root = Path(o.target_root)
    if o.mode == 'plan-existing':
        res = plan_existing(root, o.capture)
    else:
        snap = _strict_load(o.snapshot)
        kw = dict(db_path=o.db or root / DB_REL, expected_name=o.expected_name, shop=o.shop)
        if o.mode == 'inspect':
            res = inspect_ready(o.sku, snap, root=root, **kw)
        else:
            res = apply_after_confirm(o.sku, snap, root=root, inspected=_strict_load(o.inspected), live=o.live,
                                      ack_snapshot_repin=o.ack_snapshot_repin, **kw)
    print(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    return 0 if res.get('ready') or res.get('applied') or o.mode == 'plan-existing' else 2


if __name__ == '__main__':
    sys.exit(_main())

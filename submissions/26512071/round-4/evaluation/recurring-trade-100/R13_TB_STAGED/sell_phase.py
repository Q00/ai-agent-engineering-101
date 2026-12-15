"""Existing-stock sell-phase admission: a narrow, parent-accepted replacement for the GLOBAL maintenance deny.

Inactive by default. Without a valid parent approval (schema, accepted flags, unconsumed nonce, short window, source
pins) every request behaves exactly like hold_maintenance: empty card, POST 503. With one, ONLY units that are
  * named by the parent approval (the child never picks SKU/qty/price),
  * registered in adaptive_price_bounds.json with the SAME unit id,
  * present in a fresh private inventory snapshot with a cert bound to that unit/sku/grade/kind/expiry,
  * priced by the pinned native price_reader (active mode, fresh proposal) at floor <= price <= ceiling,
are published, and the card price must EQUAL the reader price (registry/card drift such as 8732 vs 12000 is
excluded, never rewritten). Acquisition (supply/restock/buy/pay) stays denied in every phase; spend is always 0.
This module never writes production files; the nonce ledger path is supplied by the caller.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import os
import re
import secrets
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SCHEMA = 'existing-stock-sell-phase-v1'
MAX_WINDOW = 6 * 3600
SNAPSHOT_MAX_AGE = 600
BOUNDS_REL = 'adaptive_price_bounds.json'
READER_REL = 'price_reader.py'
SKU_RE = re.compile(r'^G[0-9a-fA-F]{8}$')
REGISTRY_REL = 'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json'
PROPOSAL_REL = 'adaptive_price_proposal.json'
SALE_TOOL = 'generic_sku_checkout'
ACQUISITION_WORDS = ('supply', 'restock', 'buy', 'purchase', 'acquire', 'pay', 'reserve_supply')

sys.path.insert(0, str(HERE))
import hold_maintenance as hm  # noqa: E402  (stdlib-only; reused so the closed state is byte-identical)


class Refuse(Exception):
    pass


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def pinned_files(root):
    root = Path(root)
    return {'sell_phase.py': HERE / 'sell_phase.py', 'hold_maintenance.py': HERE / 'hold_maintenance.py',
            READER_REL: root / READER_REL, BOUNDS_REL: root / BOUNDS_REL}


def source_pins(root):
    return {k: _sha(p) for k, p in pinned_files(root).items()}


def approval_template(root, now=None):
    """approved/accepted FALSE; skus EMPTY: the parent (with the market AI's choice) fills them, never the child."""
    return {'schema': SCHEMA, 'approved': False, 'parent_accepted_sell_phase': False, 'owner_message_id': None,
            'nonce': secrets.token_hex(16), 'issued_at': time.time() if now is None else now, 'expires_at': None,
            'skus': [], 'acquisitions_allowed': False, 'spend_wei': 0, 'pins': source_pins(root)}


def approval_problems(root, approval, now=None, consumed=()):
    now = time.time() if now is None else now
    a = approval if isinstance(approval, dict) else {}
    p = []
    if a.get('schema') != SCHEMA:
        p.append('schema')
    if a.get('approved') is not True or a.get('parent_accepted_sell_phase') is not True:
        p.append('not_parent_accepted')
    if not (isinstance(a.get('owner_message_id'), str) and a['owner_message_id'].isdigit()):
        p.append('owner_message_id')
    n = a.get('nonce')
    if not (isinstance(n, str) and re.fullmatch(r'[0-9a-f]{32}', n)):
        p.append('nonce_malformed')
    elif n in set(consumed):
        p.append('nonce_reused')
    i, x = a.get('issued_at'), a.get('expires_at')
    if not all(type(v) in (int, float) and math.isfinite(v) for v in (i, x)):
        p.append('window_undated')
    elif not (i - 60 <= now < x and x - i <= MAX_WINDOW):
        p.append('window_expired_or_too_long')
    if a.get('acquisitions_allowed') is not False:
        p.append('acquisitions_must_stay_denied')
    if a.get('spend_wei') != 0:
        p.append('budget_spend_must_be_zero')
    s = a.get('skus')
    if not (isinstance(s, list) and s and all(isinstance(k, str) and SKU_RE.match(k) for k in s) and len(set(s)) == len(s)):
        p.append('skus')
    try:
        if a.get('pins') != source_pins(root):
            p.append('source_pins_stale_parent_rebind_required')
    except OSError:
        p.append('source_pins_unreadable')
    return p


class NonceLedger:
    """Append-only consumed-nonce set; atomic tmp+fsync+replace so a crash leaves either old or new, never partial."""

    def __init__(self, path):
        self.path = Path(path)

    def consumed(self):
        try:
            d = json.loads(self.path.read_text(encoding='utf-8'))
        except FileNotFoundError:
            return set()
        if not (isinstance(d, dict) and isinstance(d.get('consumed'), list)):
            raise Refuse('nonce_ledger_corrupt')
        return set(d['consumed'])

    def consume(self, nonce):
        c = self.consumed()
        if nonce in c:
            raise Refuse('nonce_reused')
        tmp = self.path.with_name(self.path.name + '.tmp')
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({'consumed': sorted(c | {nonce})}, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)


def native_reader(root):
    """Exec the root price_reader by bytes (pinned through approval pins) and return its state()."""
    path = Path(root) / READER_REL
    ns = {'__name__': 'price_reader_sell_phase', '__file__': str(path)}
    exec(compile(path.read_bytes(), str(path), 'exec'), ns, ns)
    return ns['state'], ns['floor_price']


def _units(snapshot):
    s = snapshot.get('data', snapshot) if isinstance(snapshot, dict) else None
    u = s.get('units') if isinstance(s, dict) else None
    if not isinstance(u, list):
        raise Refuse('snapshot_malformed')
    return [x for x in u if isinstance(x, dict)]


def exact_cost_credits(b):
    """Exact actual unit cost from the registry's confirmed acquisition facts (value_wei / credit_wei); None when the
    registry has no exact facts for this SKU (estimates such as all_in_cost_credits alone are never enough)."""
    a = b.get('acquisition_wei') if isinstance(b, dict) else None
    try:
        v, c = a['value_wei'], a['credit_wei']
        if type(v) is int and type(c) is int and c > 0 and v > 0 and v % c == 0 and a.get('tx_hash') \
                and a.get('quote_id'):
            return v // c
    except (TypeError, KeyError):
        pass
    return None


def _check_unit(sku, b, units, now, market_address):
    m = [u for u in units if u.get('sku') == sku]
    u = next((x for x in m if x.get('unit') == b.get('unit')), None)
    if u is None:
        raise Refuse('unit_not_in_inventory' if not m else 'unit_mismatch_registry')
    k = b.get('kind')
    if u.get('kind', k) != k:
        raise Refuse('kind_mismatch')
    import owner_batch as ob   # exact market_kit.check_accept rule: maroo.verify(market, sig, canon(cert)) + binding
    bad = ob.hold_cert_problem(u, sku, k, market_address)
    if bad:
        raise Refuse(bad)
    g = u.get('grade')
    if g not in ('A', 'B', 'C'):
        raise Refuse('grade_rejected')
    want = exact_cost_credits(b)
    if want is None:
        raise Refuse('no_exact_acquisition_facts')
    cost = u.get('cost')
    if type(cost) not in (int, float) or not math.isfinite(cost):
        raise Refuse('cost_missing')
    if cost != want:
        raise Refuse('cost_not_exact')
    x = u.get('expires_at')
    if k == 'food' and not (type(x) in (int, float) and math.isfinite(x) and x > now):
        raise Refuse('expired')
    if k == 'goods' and x is not None:
        raise Refuse('expiry_mismatch')
    return u


def admit(root, approval, snapshot, now=None, consumed=(), reader=None, market_address=None):
    """Read-only. {'active', 'problems', 'admitted': {sku: {unit, grade, price, floor}}, 'refused': {sku: reason}}"""
    now = time.time() if now is None else now
    out = {'schema': SCHEMA, 'active': False, 'problems': approval_problems(root, approval, now, consumed),
           'admitted': {}, 'refused': {}, 'acquisitions_allowed': False, 'spend_wei': 0}
    if out['problems']:
        return out
    try:
        t = snapshot.get('fetched_at') if isinstance(snapshot, dict) else None
        if not (type(t) in (int, float) and math.isfinite(t) and now - SNAPSHOT_MAX_AGE <= t <= now + 60):
            raise Refuse('snapshot_stale_or_undated')
        units = _units(snapshot)
        bounds = json.loads((Path(root) / BOUNDS_REL).read_text(encoding='utf-8'))
        state, floor_price = reader or native_reader(root)
        if market_address is None:
            import checkout_closure as cc   # read-only live finance snapshot lookup
            market_address = cc.market_address(root)
        registry = json.loads((Path(root) / REGISTRY_REL).read_text(encoding='utf-8'))['checkout_registry']
        prop = json.loads((Path(root) / PROPOSAL_REL).read_text(encoding='utf-8'))
        ttl = prop['generated_at'] + bounds['max_policy_age_seconds']
    except Exception as e:
        out['problems'].append(f'fail_closed:{type(e).__name__}:{e}')
        return out
    for sku in approval['skus']:
        try:
            b = (bounds.get('skus') or {}).get(sku)
            if not isinstance(b, dict):
                raise Refuse('not_in_cost_registry')
            u = _check_unit(sku, b, units, now, market_address)
            mode, prices = state(str(root), now, {u['unit']: u['grade']})
            if mode != 'active':
                raise Refuse(f'reader_{mode}')
            price = prices.get(sku)
            if type(price) is not int:
                raise Refuse('no_validated_reader_price')
            floor = floor_price(max(b['all_in_cost_credits'], b.get('cost_upper_bound_credits', 0)), bounds['seller_fee'])
            if price < floor:
                raise Refuse(f'below_cost:{price}<{floor}')
            if price > b['ceiling_credits']:
                raise Refuse('above_ceiling')
            reg = (registry.get(sku) or {}).get('price_credits')
            if reg != price:   # one authoritative price: registry == checkout == native reader, never rewritten
                raise Refuse(f'registry_reader_price_mismatch:{reg}!={price}')
            if not now < ttl:
                raise Refuse('price_ttl_expired')
            out['admitted'][sku] = {'unit': u['unit'], 'grade': u['grade'], 'price': price, 'floor': floor,
                                    'expires_at': u.get('expires_at'), 'cost': u['cost'],
                                    'price_source': 'market_ai_native_reader', 'price_ttl_expires_at': ttl}
        except Refuse as e:
            out['refused'][sku] = str(e)
        except (ValueError, KeyError, TypeError) as e:
            out['refused'][sku] = f'fail_closed:{type(e).__name__}'
    out['active'] = bool(out['admitted'])
    return out


def filter_card(card, admitted):
    """Keep only admitted products whose unit AND price equal the reader's; anything else is dropped (drift)."""
    if not admitted or not isinstance(card, dict):
        return None, {}
    keep, dropped = [], {}
    for p in card.get('products') or []:
        a = admitted.get(p.get('sku')) if isinstance(p, dict) else None
        if a is None:
            continue
        if p.get('unit', a['unit']) != a['unit']:
            dropped[p['sku']] = 'unit_drift'
        elif p.get('price') != a['price']:
            dropped[p['sku']] = f'price_drift:card={p.get("price")}!=reader={a["price"]}'
        else:
            keep.append(p)
    if not keep:
        return None, dropped
    c = dict(card, products=keep, available=True)
    c.pop('maintenance', None)
    return c, dropped


def _skus(x, acc):
    if isinstance(x, dict):
        for k, v in x.items():
            if k == 'sku' and isinstance(v, str):
                acc.add(v)
            elif k == 'unit' and isinstance(v, str):
                acc.add(('unit', v))
            elif k in ('method', 'op', 'kind', 'action') and isinstance(v, str) and \
                    any(w in v.lower() for w in ACQUISITION_WORDS):
                acc.add('!acquisition')
            _skus(v, acc)
    elif isinstance(x, list):
        for v in x:
            _skus(v, acc)
    return acc


def post_skus(body, admitted):
    """frozenset of admitted SKUs named by the body, or None (non-JSON, no SKU, acquisition word, non-admitted SKU,
    or a unit id other than the admitted unit of that SKU, e.g. a held unit of the SAME SKU)."""
    try:
        got = _skus(json.loads(body.decode('utf-8')), set())
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    skus = {x for x in got if isinstance(x, str) and x != '!acquisition'}
    units = {x[1] for x in got if isinstance(x, tuple)}
    if not skus or '!acquisition' in got or not skus <= set(admitted):
        return None
    if not units <= {admitted[k]['unit'] for k in skus}:
        return None
    return frozenset(skus)


def post_allowed(body, admitted):
    return post_skus(body, admitted or {}) is not None


class SaleGate:
    """Immutable admitted set (from admit()) + the parent approval expiry. active() turns False at expiry."""

    def __init__(self, admitted, expires_at, clock=time.time):
        self.admitted = copy.deepcopy(admitted) if isinstance(admitted, dict) else {}
        self.expires_at, self.clock = expires_at, clock

    def active(self):
        return bool(self.admitted) and type(self.expires_at) in (int, float) and self.clock() < self.expires_at

    def allows(self, body):
        return self.active() and post_skus(body, self.admitted) is not None

    def card(self, card):
        return filter_card(card, self.admitted)[0] if self.active() else None


def enable_sale_phase(kit, root, gate, tools=(SALE_TOOL,)):
    """Compose onto the VERIFIED hold_maintenance install of this exact kit module (never unwraps it)."""
    rec = hm._INSTALL
    if rec is None or rec.get('kit') is not kit:
        return {'enabled': False, 'reason': 'maintenance_install_not_verified'}
    return hm.enable_sale_phase(root, gate.allows, gate.card, tools, gate.active)


def disable_sale_phase():
    hm.disable_sale_phase()


def sell_phase_app(app, gate):
    """LEGACY outer ASGI wrapper (kept for the rejection script): it CANNOT undo the installed maintenance 503.
    The production composition is enable_sale_phase(). gate() -> admitted dict, evaluated per request; any exception -> closed (maintenance)."""

    def current():
        try:
            g = gate()
            return g if isinstance(g, dict) else {}
        except Exception:
            return {}

    async def wrapped(scope, receive, send):
        if scope.get('type') != 'http':
            return await app(scope, receive, send)
        method, path = scope.get('method', 'GET'), scope.get('path', '')
        admitted = current()
        if method == 'POST':
            chunks, more = [], True
            while more:
                m = await receive()
                chunks.append(m.get('body', b''))
                more = m.get('more_body', False)
            body = b''.join(chunks)
            if not post_allowed(body, admitted):
                for m in hm._json_response(503, copy.deepcopy(hm._JSONRPC_MAINTENANCE_ERROR)):
                    await send(m)
                return
            sent = False

            async def replay():
                nonlocal sent
                if sent:
                    return {'type': 'http.disconnect'}
                sent = True
                return {'type': 'http.request', 'body': body, 'more_body': False}
            return await app(scope, replay, send)
        if path == hm.CARD_PATH and method == 'GET':
            start, chunks = {}, []

            async def capture(msg):
                if msg.get('type') == 'http.response.start':
                    start.update(msg)
                elif msg.get('type') == 'http.response.body':
                    chunks.append(msg.get('body', b''))
            try:
                await app(scope, receive, capture)
                status = int(start.get('status', 0))
                raw = b''.join(chunks)
                card = json.loads(raw.decode('utf-8')) if status == 200 else None
            except Exception:
                status, raw, card = 0, b'', None
            c, _ = filter_card(card, admitted)
            code, c = (200, c) if c is not None else hm._maintenance_card(raw, status)
            for m in hm._json_response(code, c):
                await send(m)
            return
        await app(scope, receive, send)

    wrapped.original_app = app
    return wrapped


def _main(argv=None):
    ap = argparse.ArgumentParser(prog='sell_phase')
    ap.add_argument('cmd', choices=['template', 'check', 'pins'])
    ap.add_argument('--root', default=str(ROOT))
    ap.add_argument('--approval')
    ap.add_argument('--snapshot')
    ap.add_argument('--nonce-ledger')
    ap.add_argument('--now', type=float)
    a = ap.parse_args(argv)
    if a.cmd == 'pins':
        out = source_pins(a.root)
    elif a.cmd == 'template':
        out = approval_template(a.root, a.now)
    else:
        appr = json.loads(Path(a.approval).read_text(encoding='utf-8')) if a.approval else {}
        snap = json.loads(Path(a.snapshot).read_text(encoding='utf-8')) if a.snapshot else {}
        used = NonceLedger(a.nonce_ledger).consumed() if a.nonce_ledger else ()
        out = admit(a.root, appr, snap, a.now, used)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if a.cmd != 'check' or out.get('active') else 2


if __name__ == '__main__':
    sys.exit(_main())

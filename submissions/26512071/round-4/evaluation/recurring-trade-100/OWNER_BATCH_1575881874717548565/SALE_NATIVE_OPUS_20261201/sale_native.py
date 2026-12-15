"""SALE_NATIVE_OPUS_20261201: staged sale-only gate around the IMMUTABLE native generic_sku_checkout v9 wrapper
(-> .deprecated v6 -> frozen-checkout-v9, the route of sealed sales seq14103/14108). Nothing here is installed.

Adds what the native route lacks, BEFORE any signature:
  * real cryptographic cert verify: maroo.verify(market_pubkey, sig, market_kit.canon(cert)) (same as SDK check_accept);
    market_pubkey is re-derived at run time from real certs inside the immutable historical checkout journals
    (incl. the sealed, settled seq14103 sale) and must equal the pin;
  * explicit release set {sku: unit}: refuse if the held unit is not the released one or the SKU is ambiguous
    (native selects the FIRST unit of the SKU);
  * real price_reader.price_for consumption (TTL/grade/unit/cost floor/ceiling) + registry/proposal agreement;
  * strict args (no caller-supplied JWT/token/price);
  * post-sign check: JWT verified against the shop address, payload unit/price/cert re-verified.
CLI (stdout = safe summary only; raw readback kept under private/):
  readback --release SKU:UNIT      real authenticated GET via batch_cli._rpc('GET','inventory'), verdicts
  start    --release SKU:UNIT --task ID   preflight gate at the real clock; never signs (no keys here)
  rollback                         check-only: protected sha256 unchanged vs PROTECTED_BEFORE.json"""
import hashlib
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
D = HERE.parent
ROOT = D.parents[2]
SDK = ROOT.parents[2] / 'scripts' / 'round4'
sys.path[:0] = [str(SDK)]
import maroo  # noqa: E402
import market_kit as mk  # noqa: E402

MARKET_PUBKEY = '0x1230f5E026d62cA6435D586B10E276d65A937270'
ANCHOR_JOURNALS = ('demand_checkout_records/Gee21123c.json', 'demand_checkout_records/Gfb75cab6.json',
                   'demand_checkout_records/Ge7c7a1f6.json')
TOOL = 'generic_sku_checkout'
REGISTRY = 'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json'
JWTISH = re.compile(r'^[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}$')
PROTECTED = ['tools/generic_sku_checkout/logic.py', 'tools/generic_sku_checkout/permission.yml',
             'tools/generic_sku_checkout/test.py', 'tools/generic_sku_checkout/forge.json',
             'tools/.deprecated/generic_sku_checkout@6/logic.py', 'evaluation/price-and-demand-claude/frozen-checkout-v9.py',
             'price_reader.py', 'adaptive_price_bounds.json', 'adaptive_price_proposal.json', REGISTRY,
             'evaluation/market-pricing-claude/SNAPSHOT_ACTIVATION.json', *ANCHOR_JOURNALS,
             *[str((D / f).relative_to(ROOT)).replace('\\', '/') for f in (
                 'decision_transport_launch.py', 'owner_batch.py', 'native_transport.py', 'batch_capture.py',
                 'batch_cli.py', 'PARENT_NEXT_WINDOW_RUN.py', 'sell_phase.py', 'hold_maintenance.py')]]
SDK_FILES = ('agent_kit.py', 'market_kit.py', 'maroo.py', 'forge_runner.py')


class Refuse(Exception):
    pass


def sha(p):
    with open(p, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def protected_hashes(root=ROOT):
    out = {p: (sha(root / p) if (root / p).exists() else None) for p in PROTECTED}
    out.update({'SDK/' + f: sha(SDK / f) for f in SDK_FILES})
    return out


def _certs(x):
    if isinstance(x, dict):
        if isinstance(x.get('cert'), dict) and isinstance(x.get('sig'), str):
            yield x
        for v in x.values():
            yield from _certs(v)
    elif isinstance(x, list):
        for v in x:
            yield from _certs(v)


def derive_anchor(root=ROOT):
    """Recover the signer of every real cert in the immutable historical journals; must be ONE address == pin."""
    from eth_account import Account
    from eth_account.messages import encode_defunct
    import base64
    seen, n = set(), 0
    for p in ANCHOR_JOURNALS:
        with open(root / p, encoding='utf-8') as f:
            for c in _certs(json.load(f)):
                seen.add(Account.recover_message(encode_defunct(primitive=mk.canon(c['cert'])),
                                                 signature=base64.b64decode(c['sig'])))
                n += 1
    return {'certs': n, 'signers': sorted(seen), 'matches_pin': seen == {MARKET_PUBKEY}}


def verify_cert(u, sku, shop):
    """SDK check_accept contract: market signature over canon(cert body) + unit/sku binding (+ our shop).
    Grade is NOT compared here: food certs carry grade null (SDK derives it from expires_at/shelf_hours)."""
    c = u.get('cert') if isinstance(u, dict) else None
    if not (isinstance(c, dict) and isinstance(c.get('cert'), dict) and isinstance(c.get('sig'), str)):
        return False
    b = c['cert']
    return (maroo.verify(MARKET_PUBKEY, c['sig'], mk.canon(b)) and b.get('unit') == u.get('unit')
            and b.get('sku') == sku == u.get('sku') and b.get('shop') == shop)


_RANK = {'A': 0, 'B': 1, 'C': 2}


def cert_grade_consistent(u):
    """Goods: the JWT claims the CURRENT inventory grade; the signed supply cert grade must be that grade or better
    (goods lose a grade with time after supply - ROLLING_SALE_20261202), never worse. Food: cert grade null (derived)."""
    b = ((u.get('cert') or {}).get('cert') or {})
    if b.get('kind') == 'goods':
        return b.get('grade') in _RANK and u.get('grade') in _RANK and _RANK[b['grade']] <= _RANK[u['grade']]
    return b.get('grade') in (None, u.get('grade'))


def issuer_first_unit(root, inv, sku, shop, now):
    """The unit the IMMUTABLE frozen v9 issuer will pick for sku: the FIRST inventory unit with grade A/B/C, the
    registry kind's expiry rule (goods: expires_at None; food: expires_at > now) and a cert bound to unit/sku/shop.
    Same predicate as the native source (frozen-checkout-v9 + v6 EXPIRY patch). None when no unit qualifies."""
    try:
        with open(Path(root) / REGISTRY, encoding='utf-8') as f:
            kind = ((json.load(f).get('checkout_registry') or {}).get(sku) or {}).get('kind')
    except (OSError, ValueError):
        return None
    t = int(now)
    for x in (inv or {}).get('units') or []:
        if not (isinstance(x, dict) and x.get('sku') == sku and x.get('grade') in ('A', 'B', 'C')):
            continue
        e = x.get('expires_at', 'absent')
        if x.get('kind') != kind or not ((kind == 'goods' and e is None)
                                         or (kind == 'food' and type(e) in (int, float) and e > t)):
            continue
        c = x.get('cert')
        if (isinstance(c, dict) and isinstance(c.get('cert'), dict) and isinstance(c.get('sig'), str) and c['sig']
                and c['cert'].get('unit') == x.get('unit') and c['cert'].get('sku') == sku and c['cert'].get('shop') == shop):
            return x.get('unit')
    return None


def load_reader(root):
    ns = {'__name__': 'price_reader', '__file__': str(Path(root) / 'price_reader.py')}
    with open(Path(root) / 'price_reader.py', 'rb') as f:
        src = f.read()
    exec(compile(src, 'price_reader.py', 'exec'), ns, ns)
    return ns


def price_facts(root, sku, unit, grade, now):
    root = Path(root)
    r = load_reader(root)
    b = r['_load'](str(root / 'adaptive_price_bounds.json'))
    p = r['_load'](str(root / 'adaptive_price_proposal.json'))
    reg = (r['_load'](str(root / REGISTRY)).get('checkout_registry') or {}).get(sku)
    s, e = b['skus'].get(sku), (p.get('prices') or {}).get(sku)
    mode, prices = r['state'](str(root), now, {unit: grade})
    floor = r['floor_price'](max(s['all_in_cost_credits'], s.get('cost_upper_bound_credits', 0)), b['seller_fee']) if s else None
    return {'reader_mode': mode, 'reader_price': prices.get(sku), 'proposal_price': (e or {}).get('price'),
            'proposal_unit': (e or {}).get('unit'), 'proposal_grade': (e or {}).get('grade'),
            'proposal_generated_at': p.get('generated_at'),
            'ttl_expires_at': (p.get('generated_at') or 0) + b['max_policy_age_seconds'],
            'ttl_expired': now - (p.get('generated_at') or 0) > b['max_policy_age_seconds'],
            'registry_price': (reg or {}).get('price_credits'), 'registry_tool': (reg or {}).get('tool'),
            'bound_unit': (s or {}).get('unit'), 'all_in_cost': (s or {}).get('all_in_cost_credits'),
            'cost_upper': (s or {}).get('cost_upper_bound_credits'), 'acq_tx': ((s or {}).get('acquisition_wei') or {}).get('tx_hash'),
            'floor': floor, 'ceiling': (s or {}).get('ceiling_credits')}


def _scan_jwt(x):
    if isinstance(x, str):
        return bool(JWTISH.match(x))
    if isinstance(x, dict):
        return any(_scan_jwt(k) or _scan_jwt(v) for k, v in x.items())
    if isinstance(x, list):
        return any(_scan_jwt(v) for v in x)
    return False


WARRANTY_GOODS_H = 6     # r24 owner chat "Yes, 6-hour warranty": goods only; == forge_r24 v12 checkout tool


def warranty_for(u):
    return WARRANTY_GOODS_H      # r42 owner chat "보증 없음 해결하라고 했지": food too == forge_r42 v14 checkout tool


LOYALTY_RATE = 0.03      # r25 owner chat "3% for past buyers"


def loyalty_price_for(price, floor):
    """r25: the ONE rule. 3% off (>= 1 credit) if the shop's cash-in still beats the floor, else None."""
    if type(price) is not int or type(floor) is not int:
        return None
    d = price - max(1, int(round(price * LOYALTY_RATE)))
    return d if d > 0 and d - maroo.fees(d)['shop'] > floor else None


def gate(root, inv, released, args, shop, now, clearance=None, held=None, loyalty=False):
    """Pre-sign gate. Returns {'sku','unit','price'} or raises Refuse(reason). Never signs.
    clearance (CLEARANCE_KLEENEX_20261201, user-approved owner mandate): {'price','floor','expires_at'} supplied only by
    the verified SaleRuntime. Then the issuer's ACTUAL price source is the original reader in STAGING mode returning the
    Parent registry price; the native proposal TTL/cost floor checks are replaced by mandate floor/expiry checks."""
    if not (isinstance(args, dict) and set(args) == {'task_id', 'data'} and isinstance(args['task_id'], str)
            and re.fullmatch(r'[A-Za-z0-9_-]{8,80}', args['task_id']) and isinstance(args['data'], dict)
            and set(args['data']) <= {'sku', 'qty', 'loyalty_price'} and args['data'].get('qty', 1) == 1):     # r25
        raise Refuse('args_not_strict')
    if _scan_jwt(args):
        raise Refuse('caller_supplied_jwt')
    sku = args['data'].get('sku')
    if sku not in released:
        raise Refuse('sku_not_released')
    units = [u for u in (inv or {}).get('units') or [] if isinstance(u, dict) and u.get('sku') == sku]
    if not units:
        raise Refuse('inventory_unit_absent')
    # The native issuer picks the FIRST eligible unit of the SKU: sell exactly that one (other units of the same SKU wait
    # their turn; ROLLING_SALE_20261202 several-units-per-SKU).
    if issuer_first_unit(root, inv, sku, shop, now) != released[sku]:
        raise Refuse('held_unit_outside_release')
    u = next(x for x in units if x.get('unit') == released[sku])
    if not verify_cert(u, sku, shop):
        raise Refuse('cert_crypto_rejected')
    if not cert_grade_consistent(u):
        raise Refuse('cert_grade_vs_inventory_grade_mismatch')
    with open(Path(root) / 'tools' / TOOL / 'logic.py', 'rb') as f:
        own = hashlib.sha256(f.read()).hexdigest()
    pf = price_facts(root, sku, u['unit'], u['grade'], now)
    if pf['registry_tool'] != TOOL:
        raise Refuse('registry_missing')
    if held is not None:
        # ROLLING_SALE_20261202 (owner chat 2026-12-02): a unit bought by the verified owner-buy route and registered
        # by a Parent-HMAC v2 activation offer. Price = the official Market AI resale decision recorded at purchase;
        # the issuer's ACTUAL price source is the original reader in STAGING mode returning the Parent registry price.
        # The native adaptive bounds (another SKU's cost data) do not apply; the floor is the unit's own ledger
        # acquisition (paid credits + actual gas), checked by SaleRuntime from the ledger and again here.
        if not (isinstance(held, dict) and type(held.get('price')) is int and type(held.get('floor')) is int
                and isinstance(held.get('not_after'), (int, float))):
            raise Refuse('held_terms_invalid')
        if pf['reader_mode'] != 'staging':
            raise Refuse('held_reader_not_staging')
        issued = load_reader(root)['price_for'](str(root), sku, legacy=pf['registry_price'], now=now,
                                                grades={u['unit']: u['grade']})
        if type(issued) is not int or issued != pf['registry_price'] or issued != held['price']:
            raise Refuse('held_issuer_price_mismatch')
        if not issued - maroo.fees(issued)['shop'] > held['floor']:
            raise Refuse('held_price_not_above_acquisition')
        lp = args['data'].get('loyalty_price')                                   # r25: past-buyer price
        if lp != (loyalty_price_for(issued, held['floor']) if loyalty else None):
            raise Refuse('loyalty_price_mismatch')
        if lp is not None:
            if not lp - maroo.fees(lp)['shop'] > held['floor']:
                raise Refuse('loyalty_price_not_above_floor')
            issued = lp
        if not now < held['not_after']:
            raise Refuse('held_offer_expired')
        exp = [held['not_after']] + ([u['expires_at']] if isinstance(u.get('expires_at'), (int, float)) else [])
        return {'warranty_hours': warranty_for(u), 'sku': sku, 'unit': u['unit'], 'grade': u['grade'], 'price': issued, 'logic_sha256': own,
                'registry_price': pf['registry_price'], 'task': args['task_id'], 'cert': u['cert'],
                'deadline': min(exp)}
    if 'loyalty_price' in args['data']:                                          # r25: held/stock offers only
        raise Refuse('loyalty_not_supported_for_offer')
    if pf['bound_unit'] != u['unit']:
        raise Refuse('cost_bound_unit_mismatch')
    if clearance is not None:
        if not (isinstance(clearance, dict) and type(clearance.get('price')) is int and type(clearance.get('floor')) is int
                and isinstance(clearance.get('expires_at'), (int, float))):
            raise Refuse('clearance_terms_invalid')
        if pf['reader_mode'] != 'staging':
            raise Refuse('clearance_reader_not_staging')
        issued = load_reader(root)['price_for'](str(root), sku, legacy=pf['registry_price'], now=now,
                                                grades={u['unit']: u['grade']})
        if type(issued) is not int or issued != pf['registry_price'] or issued != clearance['price']:
            raise Refuse('clearance_issuer_price_mismatch')
        if issued < clearance['floor'] or not now < clearance['expires_at']:
            raise Refuse('clearance_mandate_bounds')
        if issued - maroo.fees(issued)['shop'] <= 0:
            raise Refuse('clearance_cash_in_not_positive')
        exp = [clearance['expires_at']] + ([u['expires_at']] if isinstance(u.get('expires_at'), (int, float)) else [])
        return {'warranty_hours': warranty_for(u), 'sku': sku, 'unit': u['unit'], 'grade': u['grade'], 'price': issued, 'logic_sha256': own,
                'registry_price': pf['registry_price'], 'task': args['task_id'], 'cert': u['cert'],
                'deadline': min(exp)}
    if pf['ttl_expired']:
        raise Refuse('price_ttl_expired')
    if pf['reader_mode'] != 'active' or type(pf['reader_price']) is not int:
        raise Refuse('reader_price_unavailable')
    if not (pf['floor'] <= pf['reader_price'] <= pf['ceiling']):
        raise Refuse('price_outside_cost_floor_ceiling')
    exp = [pf['ttl_expires_at']] + ([u['expires_at']] if isinstance(u.get('expires_at'), (int, float)) else [])
    return {'warranty_hours': warranty_for(u), 'sku': sku, 'unit': u['unit'], 'grade': u['grade'], 'price': pf['reader_price'], 'logic_sha256': own,
            'registry_price': pf['registry_price'], 'task': args['task_id'], 'cert': u['cert'],
            'deadline': min(exp)}


# --- CORRECTION_20261201: signer-thread boundary. The pre-sign gate alone is NOT enough: an allowed
# generic_sku_checkout capability on the unchanged SDK Signer signs ANY payload (INDEPENDENT_SIGNER_VERDICT.json).
# The factory subclasses the real SDK Signer (root SDK untouched); grant/do for TOOL are bound to one immutable
# permit handed over by native_sale through a server-owned, single-use call scope. Other tools delegate unchanged.
# BOUNDARY_FIX_20261201: the scope is OWNED by the calling thread (SDK Toolbox.run calls signer.grant synchronously
# in the caller's thread, then the forge subprocess reaches signer.do over HTTP in a ThreadingHTTPServer worker
# thread). So ownership is resolved ONCE at grant time (caller thread ident + per-scope nonce) and carried to do()
# only through the capability record - do() never consults thread identity. A concurrent grant of the same tool from
# any other thread gets a permit-less capability (zero signatures); concurrent owners each hold their own scope.
# The permit binds shop_url exactly. Buyer: the native v9 issuer payload has no buyer field (only 'task'), and the
# SDK checkout contract derives the buyer from the AP2 mandates, so 'task' is the only buyer-related claim bound here.
_GUARDED = set()


class Permit(tuple):
    """Immutable (tuple) exact sale terms; cert kept as its canonical bytes."""
    FIELDS = ('shop', 'sku', 'unit', 'grade', 'price', 'task', 'cert_canon', 'deadline', 'shop_url', 'warranty_hours')

    def __new__(cls, g, shop, shop_url):
        if not (isinstance(shop_url, str) and re.fullmatch(r'https?://[^\s/]+(/[^\s]*)?', shop_url)):
            raise Refuse('permit_shop_url_invalid')
        return super().__new__(cls, (shop, g['sku'], g['unit'], g['grade'], g['price'], g['task'],
                                     mk.canon(g['cert']), g['deadline'], shop_url, g.get('warranty_hours', 0)))

    def __getattr__(self, k):
        return self[Permit.FIELDS.index(k)]


def guarded_signer_class(base=None, clock=time.time):
    """Return a subclass of the real SDK agent_kit.Signer whose grant/do enforce the sale permit for TOOL.
    clock = the signer HTTP thread's deadline clock (production: time.time; sandbox: the test clock)."""
    import threading
    if base is None:
        import agent_kit
        base = agent_kit.Signer

    class SaleGuardedSigner(base):
        def __init__(self, keys, root):
            super().__init__(keys, root)
            self._lock, self._scopes, self.obligations, self.refusals = threading.Lock(), {}, [], []

        def open_scope(self, permit):
            """Open the calling thread's single-use scope; returns its owner nonce."""
            import secrets
            if not isinstance(permit, Permit):
                raise Refuse('permit_not_immutable')
            me = threading.get_ident()
            with self._lock:
                if me in self._scopes:
                    raise Refuse('scope_busy')
                nonce = secrets.token_hex(16)
                self._scopes[me] = [permit, False, nonce]   # [permit, consumed_by_grant, owner nonce]
            return nonce

        def close_scope(self):
            with self._lock:
                self._scopes.pop(threading.get_ident(), None)

        def grant(self, tool, perm, seconds):
            cap = super().grant(tool, perm, seconds)
            if cap is not None and tool == TOOL:
                permit = owner = None
                with self._lock:
                    sc = self._scopes.get(threading.get_ident())   # only the scope OWNED by this grant's caller
                    if sc and not sc[1]:
                        permit, owner = sc[0], (threading.get_ident(), sc[2])
                    if sc:
                        sc[1] = True                   # single-use: one capability per owned scope
                    self.caps[cap]['sale_permit'] = permit   # None => this capability can never sign
                    self.caps[cap]['sale_owner'] = owner
            return cap

        def _refuse(self, why):
            self.refusals.append(why)
            raise PermissionError('sale_guard:' + why)

        def do(self, req):
            c = self.caps.get(req.get('cap'))
            if c is None or c.get('tool') != TOOL:
                return super().do(req)                 # normal SDK delegation for every other tool
            p = c.get('sale_permit')
            if not isinstance(p, Permit):
                self._refuse('no_owned_scope')
            if req.get('op') != 'sign_jwt' or req.get('role') != 'shop':
                self._refuse('op_not_allowed')
            if not clock() < p.deadline:
                self._refuse('deadline_expired')
            q = req.get('payload')
            want = {'id': p.shop, 'shop': p.shop, 'shop_url': p.shop_url, 'item': p.sku, 'price': p.price, 'task': p.task, 'currency': 'credits',
                    'unit': p.unit, 'claim': p.grade, 'warranty_hours': p.warranty_hours, 'private': True}   # r24
            keys = set(want) | {'iat', 'cert'}
            if not isinstance(q, dict) or set(q) != keys:
                self._refuse('payload_shape')
            if any(q[k] != v or type(q[k]) is not type(v) for k, v in want.items()):
                self._refuse('payload_terms')
            if mk.canon(q['cert']) != p.cert_canon:
                self._refuse('payload_cert')
            if not (isinstance(q['iat'], (int, float)) and q['iat'] < p.deadline):
                self._refuse('payload_iat')
            jwt = super().do(req)
            self.obligations.append({'task': p.task, 'shop_url': p.shop_url, 'owner_nonce': (c.get('sale_owner') or (0, None))[1], 'sku': p.sku, 'unit': p.unit, 'price': p.price,
                                     'jwt_sha256': hashlib.sha256(jwt.encode()).hexdigest()})
            return jwt

    _GUARDED.add(SaleGuardedSigner)
    return SaleGuardedSigner


def post_verify(jwt, shop_address, g, shop):
    q = mk.jwt_payload(jwt, shop_address)
    if not isinstance(q, dict):
        raise Refuse('jwt_signature_invalid')
    if q.get('unit') != g['unit'] or q.get('item') != g['sku'] or q.get('price') != g['price'] or q.get('claim') != g['grade']             or q.get('warranty_hours') != g.get('warranty_hours', 0):                                  # r24
        raise Refuse('jwt_terms_mismatch')
    if not verify_cert({'cert': q.get('cert'), 'unit': q['unit'], 'sku': q['item'], 'grade': q['claim']}, g['sku'], shop):
        raise Refuse('jwt_cert_rejected')
    return {'unit': q['unit'], 'item': q['item'], 'price': q['price'], 'claim': q['claim'],
            'jwt_sha256': hashlib.sha256(jwt.encode()).hexdigest()}


def native_sale(toolbox, root, inv, released, args, shop, shop_address, now, clearance=None, held=None, loyalty=False):
    """gate -> owned signer scope -> UNCHANGED Toolbox.call(generic_sku_checkout) -> post_verify.
    Refuses an unguarded signer. On post-sign mismatch NO JWT is returned; the signed obligation stays recorded
    (signer.obligations + native journal) and is never cleared."""
    signer = (getattr(toolbox, 'ctx', None) or {}).get('signer')
    if type(signer) not in _GUARDED:
        raise Refuse('unguarded_signer')
    g = gate(root, inv, released, args, shop, now, clearance=clearance, held=held, loyalty=loyalty)
    signer.open_scope(Permit(g, shop, (getattr(toolbox, 'ctx', None) or {}).get('shop_url')))
    try:
        out = toolbox.call(TOOL, args)
    finally:
        signer.close_scope()
    res = out.get('result') if out.get('ok') else None
    if not (isinstance(res, dict) and res.get('state') == 'completed'):
        raise Refuse('native_rejected:' + str((res or {}).get('reason') or out.get('error'))[:80])
    try:
        v = post_verify(res['data']['checkout_jwt'], shop_address, g, shop)
    except Refuse as e:
        raise Refuse('post_sign_mismatch_obligation_retained:' + str(e))
    return dict(v, gate={k: g[k] for k in g if k != 'cert'})


def _rel(v):
    out = {}
    for s in v or []:
        sku, unit = s.split(':', 1)
        out[sku] = unit
    return out


def readback(released, now=None):
    now = time.time() if now is None else now
    sys.path[:0] = [str(D)]
    import batch_cli
    status, out = batch_cli._rpc('GET', 'inventory')
    priv = HERE / 'private'
    priv.mkdir(exist_ok=True)
    (priv / 'readback_raw.json').write_text(json.dumps({'status': status, 'out': out, 'at': now}, ensure_ascii=False),
                                            encoding='utf-8')
    if status != 200 or not isinstance(out, dict) or out.get('ok') is not True:
        return {'ok': False, 'http': status, 'error': (out or {}).get('error')}
    units = []
    for u in out.get('units') or []:
        sku = u.get('sku')
        body = (u.get('cert') or {}).get('cert') or {}
        shop = body.get('shop')
        v = {'unit': u.get('unit'), 'sku': sku, 'grade': u.get('grade'), 'expires_at': u.get('expires_at'),
             'cert_body_keys': sorted(body), 'cert_crypto_verified': verify_cert(u, sku, shop), 'cert_shop': shop,
             'cert_grade': body.get('grade'), 'cert_grade_consistent': cert_grade_consistent(u),
             'released': released.get(sku) == u.get('unit')}
        try:
            v['price'] = price_facts(ROOT, sku, u.get('unit'), u.get('grade'), now)
        except Exception as e:
            v['price'] = {'error': type(e).__name__}
        try:
            gate(ROOT, out, released, {'task_id': 'preflight-readback', 'data': {'sku': sku}}, shop, now)
            v['gate'] = 'pass'
        except Refuse as e:
            v['gate'] = 'refused:' + str(e)
        units.append(v)
    return {'ok': True, 'http': status, 'now': now, 'unit_count': len(units), 'units': units,
            'anchor': derive_anchor(), 'payments_sent': 0, 'signatures': 0}


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['readback', 'start', 'rollback'])
    ap.add_argument('--release', action='append', default=[])
    ap.add_argument('--task')
    ap.add_argument('--out')
    a = ap.parse_args(argv)
    if a.cmd == 'rollback':
        before = json.loads((HERE / 'PROTECTED_BEFORE.json').read_text(encoding='utf-8'))
        now_h = protected_hashes()
        diff = sorted(k for k in before if before[k] != now_h.get(k))
        res = {'cmd': 'rollback', 'check_only': True, 'installed_nothing': True, 'protected_changed': diff}
        print(json.dumps(res))
        return 0 if not diff else 3
    r = readback(_rel(a.release))
    if a.cmd == 'start':
        u = next((x for x in r.get('units') or [] if x['released']), None)
        r = {'cmd': 'start', 'preflight_only': True, 'signatures': 0, 'task': a.task,
             'released_unit': u and u['unit'], 'gate': u and u['gate'], 'ok': bool(u and u['gate'] == 'pass')}
    if a.out:
        Path(a.out).write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding='utf-8')
    safe = r if a.cmd == 'start' else {'ok': r.get('ok'), 'http': r.get('http'), 'anchor': r.get('anchor'), 'units': [
        {k: x[k] for k in ('unit', 'sku', 'grade', 'cert_crypto_verified', 'cert_grade_consistent', 'released', 'gate')} for x in r.get('units') or []]}
    print(json.dumps(safe, ensure_ascii=False))
    return 0 if r.get('ok') else 2


if __name__ == '__main__':
    sys.exit(main())

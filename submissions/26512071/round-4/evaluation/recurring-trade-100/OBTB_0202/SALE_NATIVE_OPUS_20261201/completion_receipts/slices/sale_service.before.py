"""SERVICE_IMPLEMENT_20261201: executable existing-stock SALE SERVICE seam for ONE unit (STAGED - NOT DEPLOYED).
Closes the sale_service_compose.py blocker 'hold_maintenance.enable_sale_phase absent' WITHOUT editing the installed
hold_maintenance.py / SDK / native checkout: the HOLD wrappers stay installed and are only bypassed, per instance,
for one exact permit-bound sign_jwt of the activated SKU/unit, and only while a parent activation is valid.

Chain (all original code paths): public agent_app HTTP POST (HOLD app delegates POST to its .original_app only while
open) -> agent_app Agent.execute -> toolbox.handler('a2a') -> toolbox.call('sale_service', a) [instance seam on the
existing, initialised HOLD Toolbox] -> SaleRuntime.handle -> fresh authenticated GET inventory -> cost check ->
sale_native.native_sale (gate + owned scope) -> SDK Toolbox.run (class original, bypassing the HOLD instance denial)
-> original forge_runner subprocess -> HTTP Signer worker -> SaleGuardedSigner.do (permit) -> HoldBridge.do -> SDK
Signer.do sign_jwt. Every other op/tool/caller stays on the HOLD path (MaintenanceClosed).

Default HOLD: no activation file / invalid / expired / revoked => closed. Rollback is sticky per activation_id: the
`rollback` CLI (any process) writes REVOCATION.json; the loaded runtime re-reads it on every handle() and every
sign, and a watcher thread closes the loaded runtime and writes REVOCATION_ACK.json (readback) - rollback waits for
that ack. Server-owned obligation record SERVER_CAP_RECORD.jsonl is append-only and never cleared.

Cost: SDK fee contract = maroo.fees(price)['shop'] (shop pays fee; buyer pays the transfer gas). The SDK/market_kit
inventory contract defines NO storage-due field, so a fresh whole-shop due cannot be justified as an upper bound
for this unit's future storage => production cost mode is COST BLOCKED (DUE_CONTRACT_VERIFIED=False). The offline
fixture uses an explicit FIXTURE cost approval. Price: activation price must equal the REAL native price_reader
consumer output (sale_native.price_facts -> price_reader.state) on the activation's price root; production requires
price_source.kind == 'parent_fresh_official' (not yet performed by the parent => production start stays HOLD)."""
import hashlib
import json
import os
import sys
import threading
import time
import types
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import sale_native as sn  # noqa: E402  (sets SDK path)
import maroo  # noqa: E402
import market_kit as mk  # noqa: E402

SCHEMA = 'sale-service-activation-v1'
SKU, UNIT, GRADE = 'Ge7c7a1f6', 'u-dd53f4c44960', 'C'
SERVICE_TOOL = 'sale_service'
KNOWN_COST = 8757.175            # paid 7906 (7742 goods + 164 then-existing storage) + gas 851.175 (COST_PROOF)
MAX_TTL = 900
DUE_CONTRACT_VERIFIED = False    # SDK inventory has no documented storage-due field / unit allocation
DUE_KEYS = ('storage_due_credits', 'storage_due', 'due')
STATE_DIR = HERE / 'service_state'


def _jl(p):
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def _wj(p, obj):
    tmp = Path(str(p) + '.tmp%d' % os.getpid())
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(tmp, p)


def cost_check(inv, price, approval, mode):
    """Conservative allowance. Returns facts dict or raises Refuse."""
    fee = maroo.fees(price)['shop']
    if mode == 'fixture':
        if not (isinstance(approval, dict) and approval.get('kind') == 'FIXTURE_EXPLICIT_OFFLINE'):
            raise sn.Refuse('cost_fixture_approval_absent')
        return {'kind': 'FIXTURE_EXPLICIT_OFFLINE', 'shop_fee': fee, 'known_cost': KNOWN_COST,
                'net_before_storage': price - fee - KNOWN_COST, 'production_blocker': 'COST BLOCKED'}
    due = next((inv.get(k) for k in DUE_KEYS if isinstance(inv, dict) and type(inv.get(k)) in (int, float)), None)
    if not (isinstance(approval, dict) and approval.get('kind') == 'fresh_due_upper_bound'):
        raise sn.Refuse('cost_approval_absent')
    if not DUE_CONTRACT_VERIFIED:
        raise sn.Refuse('cost_blocked_sdk_due_contract_unverified')
    if due is None:
        raise sn.Refuse('cost_blocked_fresh_due_absent')
    net = price - fee - KNOWN_COST - due
    if not net > 0:
        raise sn.Refuse('cost_net_not_positive')
    return {'kind': 'fresh_due_upper_bound', 'shop_fee': fee, 'due_upper': due, 'net': net}


def validate_activation(a, mode, now):
    """Problems list ([] = valid). Pure check; never writes."""
    p = []
    if not isinstance(a, dict) or a.get('schema') != SCHEMA:
        return ['schema']
    if (a.get('sku'), a.get('unit'), a.get('grade')) != (SKU, UNIT, GRADE):
        p.append('not_the_one_unit')
    if not (isinstance(a.get('activation_id'), str) and len(a['activation_id']) >= 16):
        p.append('activation_id')
    if a.get('opened_by') != 'parent':
        p.append('not_parent_opened')
    if type(a.get('price')) is not int or a['price'] <= 0:
        p.append('price')
    if not (isinstance(a.get('shop_url'), str) and a['shop_url'].startswith(('https://', 'http://'))):
        p.append('shop_url')
    ca, na = a.get('created_at'), a.get('not_after')
    if not (type(ca) in (int, float) and type(na) in (int, float) and 0 < na - ca <= MAX_TTL and ca - 60 <= now < na):
        p.append('ttl')
    kind = (a.get('price_source') or {}).get('kind')
    if mode == 'fixture' and kind != 'FIXTURE':
        p.append('fixture_mode_requires_FIXTURE_price')
    if mode == 'production' and kind != 'parent_fresh_official':
        p.append('price_source_not_parent_fresh_official')
    if mode not in ('fixture', 'production'):
        p.append('mode')
    return p


class _NativeProxy:
    """What native_sale sees as the toolbox: the SAME initialised box ctx; call() runs only TOOL through the original
    SDK Toolbox.run (class function), bypassing the HOLD per-instance denial for this one call."""
    def __init__(self, box, sdk_toolbox):
        self.ctx, self._box, self._sdk, self.last = box.ctx, box, sdk_toolbox, None

    def call(self, name, args):
        if name != sn.TOOL:
            raise sn.Refuse('proxy_tool_not_allowed')
        self.last = self._sdk.run(self._box, name, 'call', args)
        return self.last


def service_signer_class(hold_signer, sdk_signer, runtime_ref):
    """guarded_signer_class over a HOLD bridge. The bridge is reached for TOOL caps ONLY after every permit check of
    SaleGuardedSigner.do passed; it then re-checks the runtime (activation/revocation readback) and calls the SDK
    Signer.do (looked up at call time). Everything else -> HOLD do (sign/sign_jwt refused)."""
    class HoldBridge(hold_signer):
        def do(self, req):
            c = self.caps.get(req.get('cap')) if isinstance(req, dict) else None
            rt = runtime_ref.get('rt')
            if (c is not None and c.get('tool') == sn.TOOL and isinstance(c.get('sale_permit'), sn.Permit)
                    and rt is not None and rt.permit_open(c['sale_permit'])):
                return sdk_signer.do(self, req)
            return super().do(req)
    return sn.guarded_signer_class(HoldBridge, clock=lambda: runtime_ref['rt'].clock() if runtime_ref.get('rt') else time.time())


class SaleRuntime:
    def __init__(self, box, sdk_toolbox, root, state_dir, mode, clock=time.time, shop=sn.SHOP if hasattr(sn, 'SHOP') else 'kimchyoungman',
                 poll=0.2):
        self.box, self.sdk_toolbox, self.root, self.dir = box, sdk_toolbox, Path(root), Path(state_dir)
        self.mode, self.clock, self.shop = mode, clock, shop
        self.dir.mkdir(parents=True, exist_ok=True)
        self._lock, self._inflight, self.refusals, self.closed = threading.Lock(), set(), [], False
        self.activation = None
        self._hold = {k: box.__dict__.get(k) for k in ('call', 'handler')}     # HOLD instance methods (restored on close)
        self._stop = threading.Event()
        self._watch = threading.Thread(target=self._watcher, args=(poll,), daemon=True)

    # --- activation / revocation readback
    def _revocation(self):
        try:
            return _jl(self.dir / 'REVOCATION.json')
        except (OSError, ValueError):
            return None

    def _revoked(self, aid):
        r = self._revocation()
        return isinstance(r, dict) and (r.get('activation_id') in (aid, '*'))

    def load(self):
        """Read the parent activation; open the instance seam only if valid. Returns problems ([] = open)."""
        try:
            a = _jl(self.dir / 'SALE_SERVICE_ACTIVATION.json')
        except (OSError, ValueError):
            return ['activation_absent']
        p = validate_activation(a, self.mode, self.clock())
        if not p and self._revoked(a['activation_id']):
            p = ['revoked']
        if not p and self.box.ctx.get('shop_url') != a['shop_url']:
            p = ['shop_url_changed']
        if p:
            return p
        self.activation = a
        rt = self

        def handler(self_, kind=None):
            return SERVICE_TOOL if kind == 'a2a' and rt.is_open() else (rt._hold['handler'] or (lambda *x: None))(kind)

        def call(self_, name, args):
            if name == SERVICE_TOOL and rt.is_open():
                return {'ok': True, 'result': rt.handle(args)}
            return rt._hold['call'](name, args) if rt._hold['call'] else rt.sdk_toolbox.call(self_, name, args)
        object.__setattr__(self.box, 'handler', types.MethodType(handler, self.box))
        object.__setattr__(self.box, 'call', types.MethodType(call, self.box))
        self._watch.start()
        return []

    def is_open(self):
        a = self.activation
        if self.closed or a is None:
            return False
        if self._revoked(a['activation_id']) or not self.clock() < a['not_after']:
            self.close('revoked_or_expired')
            return False
        return True

    def permit_open(self, permit):
        a = self.activation
        return (self.is_open() and permit.sku == a['sku'] and permit.unit == a['unit'] and permit.price == a['price']
                and permit.grade == a['grade'] and permit.shop_url == a['shop_url'])   # is_open: clock < not_after

    def close(self, why):
        with self._lock:
            if self.closed:
                return
            self.closed = True
            for k, f in self._hold.items():            # back to the HOLD instance methods
                if f is not None:
                    object.__setattr__(self.box, k, f)
                else:
                    self.box.__dict__.pop(k, None)
        r = self._revocation() or {}
        _wj(self.dir / 'REVOCATION_ACK.json', {'closed': True, 'why': why, 'runtime_pid': os.getpid(),
            'activation_id': (self.activation or {}).get('activation_id'), 'revocation_nonce': r.get('nonce'),
            'closed_at': time.time(), 'obligations_preserved': self.obligation_count()})
        self._stop.set()

    def _watcher(self, poll):
        while not self._stop.wait(poll):
            self.is_open()

    def obligation_count(self):
        try:
            with open(self.dir / 'SERVER_CAP_RECORD.jsonl', encoding='utf-8') as f:
                return sum(1 for ln in f if ln.strip())
        except OSError:
            return 0

    def _sold_units(self):
        try:
            with open(self.dir / 'SERVER_CAP_RECORD.jsonl', encoding='utf-8') as f:
                return {json.loads(ln)['unit']: json.loads(ln)['task'] for ln in f if ln.strip()}
        except OSError:
            return {}

    # --- the service
    def _refuse(self, why):
        self.refusals.append(why)
        return {'reply': 'sale refused: ' + why, 'state': 'rejected', 'data': {'refused': why}}

    def _inventory(self):
        ctx = self.box.ctx
        req = urllib.request.Request(ctx['market'].rstrip('/') + '/api/inventory',
                                     headers={'authorization': 'Bearer ' + ctx['tokens']['shop']})
        try:
            with urllib.request.urlopen(req, timeout=20) as f:
                return json.loads(f.read())
        except Exception:
            return None

    def handle(self, a):
        a = a if isinstance(a, dict) else {}
        d, task = a.get('data'), a.get('task_id')
        if not self.is_open():
            return self._refuse('closed')
        if not (isinstance(d, dict) and set(d) <= {'sku', 'qty'} and d.get('qty', 1) == 1):
            return self._refuse('args_not_strict')
        act = self.activation
        if d.get('sku') != act['sku']:
            return self._refuse('sku_not_activated')
        if self.box.ctx.get('shop_url') != act['shop_url']:
            return self._refuse('shop_url_changed')
        unit = act['unit']
        with self._lock:
            if unit in self._inflight:
                return self._refuse('unit_order_in_flight')
            self._inflight.add(unit)
        try:
            inv = self._inventory()                    # fresh, immediately pre-sale
            if not isinstance(inv, dict):
                return self._refuse('inventory_unavailable')
            mine = [u for u in inv.get('units') or [] if isinstance(u, dict) and u.get('unit') == unit]
            if not mine:
                return self._refuse('inventory_unit_absent')
            if mine[0].get('grade') != act['grade']:
                return self._refuse('grade_mismatch')
            sold = self._sold_units()
            if unit in sold and sold[unit] != task:
                return self._refuse('unit_already_obligated')
            try:
                cost = cost_check(inv, act['price'], act.get('cost_approval'), self.mode)
                pf = sn.price_facts(self.root, act['sku'], unit, act['grade'], self.clock())
                if pf['reader_mode'] != 'active' or pf['reader_price'] != act['price']:
                    return self._refuse('price_reader_disagrees')
                proxy = _NativeProxy(self.box, self.sdk_toolbox)
                v = sn.native_sale(proxy, self.root, inv, {act['sku']: unit},
                                   {'task_id': task, 'data': {'sku': act['sku']}}, self.shop,
                                   self.box.ctx['addresses']['shop'], self.clock())
            except sn.Refuse as e:
                return self._refuse(str(e))
            jwt = proxy.last['result']['data']['checkout_jwt']
            if hashlib.sha256(jwt.encode()).hexdigest() != v['jwt_sha256']:
                return self._refuse('jwt_readback_mismatch')
            if unit not in sold:
                with open(self.dir / 'SERVER_CAP_RECORD.jsonl', 'a', encoding='utf-8') as f:
                    f.write(json.dumps({'task': task, 'buyer_claim': a.get('claimed_from'), 'unit': unit,
                                        'sku': act['sku'], 'price': act['price'], 'shop_url': act['shop_url'],
                                        'activation_id': act['activation_id'], 'jwt_sha256': v['jwt_sha256'],
                                        'deadline': v['gate']['deadline'], 'cost': cost, 'mode': self.mode,
                                        'at': time.time()}) + '\n')
            return {'reply': 'checkout issued', 'state': 'completed',
                    'data': {'checkout_jwt': jwt, 'unit': unit, 'sku': act['sku'], 'price': act['price']}}
        finally:
            with self._lock:
                self._inflight.discard(unit)


def service_app(hold_app_factory, root, name, mind, box, public, runtime):
    """HOLD app; POST reaches the ORIGINAL agent_app only while the runtime is open."""
    hold = hold_app_factory(root, name, mind, box, public)
    orig = getattr(hold, 'original_app', None)

    async def app(scope, receive, send):
        if scope.get('type') == 'http' and scope.get('method') == 'POST' and orig is not None and runtime.is_open():
            return await orig(scope, receive, send)
        return await hold(scope, receive, send)
    return app


# --- CLI (parent). No keys, no network, no production writes outside --state-dir.
def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['start', 'rollback', 'status'])
    ap.add_argument('--state-dir', default=str(STATE_DIR))
    ap.add_argument('--mode', default='production', choices=['production', 'fixture'])
    ap.add_argument('--activation', help='parent-created activation JSON to install into --state-dir (start)')
    ap.add_argument('--activation-id', default='*')
    ap.add_argument('--wait', type=float, default=10.0)
    a = ap.parse_args(argv)
    sd = Path(a.state_dir)
    sd.mkdir(parents=True, exist_ok=True)
    if a.cmd == 'rollback':
        import secrets
        nonce = secrets.token_hex(8)
        _wj(sd / 'REVOCATION.json', {'activation_id': a.activation_id, 'nonce': nonce, 'pid': os.getpid(), 'at': time.time()})
        t0, ack = time.time(), None
        while time.time() - t0 < a.wait:
            try:
                ack = _jl(sd / 'REVOCATION_ACK.json')
            except (OSError, ValueError):
                ack = None
            if isinstance(ack, dict) and ack.get('revocation_nonce') == nonce and ack.get('closed') is True:
                break
            ack = None
            time.sleep(0.1)
        print(json.dumps({'cmd': 'rollback', 'revocation_written': True, 'rollback_pid': os.getpid(),
                          'runtime_ack': bool(ack), 'runtime_pid': (ack or {}).get('runtime_pid'),
                          'obligations_preserved': (ack or {}).get('obligations_preserved')}))
        return 0 if ack else 5        # 5 = written (sticky HOLD) but no loaded runtime acknowledged
    if a.cmd == 'status':
        print(json.dumps({'cmd': 'status', 'activation_present': (sd / 'SALE_SERVICE_ACTIVATION.json').exists(),
                          'revocation_present': (sd / 'REVOCATION.json').exists()}))
        return 0
    if not a.activation:
        print(json.dumps({'cmd': 'start', 'state': 'HOLD', 'problems': ['no_parent_activation']}))
        return 4
    try:
        act = _jl(a.activation)
    except (OSError, ValueError):
        print(json.dumps({'cmd': 'start', 'state': 'HOLD', 'problems': ['activation_unreadable']}))
        return 4
    p = validate_activation(act, a.mode, time.time())
    if a.mode == 'production':
        try:
            cost_check({}, act.get('price') if type(act.get('price')) is int else 1, act.get('cost_approval'), 'production')
        except sn.Refuse as e:
            p.append(str(e))
    if p:
        print(json.dumps({'cmd': 'start', 'state': 'HOLD', 'problems': p}))
        return 4
    _wj(sd / 'SALE_SERVICE_ACTIVATION.json', act)
    print(json.dumps({'cmd': 'start', 'state': 'ACTIVATION_INSTALLED', 'mode': a.mode, 'activation_id': act['activation_id'],
                      'note': 'a loaded SaleRuntime opens only on load(); no actor is started or changed by this CLI'}))
    return 0


if __name__ == '__main__':
    sys.exit(main())

"""Sell-phase admission, exact repair of SALE_REPAIR_INDEPENDENT_REJECTION.json:
  D1 REAL hold_maintenance.install on the actual agent_kit + narrow sale phase: admitted POST reaches the inner app,
     held/non-whitelisted SAME-SKU and acquisition stay 503; Signer.do sign_jwt only for the sale tool; pay denied.
  D2 certs are verified with the market public key (ephemeral fixture key); missing actual cost refuses.
  D3 actual SDK checkout (forge_runner + agent_kit.Signer ephemeral wallet + worker_shim FakeRPC) composed with the
     installed maintenance + sale phase: one admitted unit completes, held same-SKU unit refused.
  D4 single price binding: checkout registry price == native reader price (TTL-bounded), else refused.
Scratch copies only; production files are hash-checked unchanged; no key/JWT is printed."""
import asyncio
import base64
import hashlib
import json
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for p in (str(HERE), str(ROOT), str(ROOT.parents[2] / 'scripts' / 'round4')):
    if p not in sys.path:
        sys.path.insert(0, p)
import sell_phase as sp  # noqa: E402
import hold_maintenance as hm  # noqa: E402
import agent_kit  # noqa: E402
import maroo  # noqa: E402
import market_kit  # noqa: E402
from eth_account import Account  # noqa: E402
from eth_account.messages import encode_defunct  # noqa: E402

REG_REL = 'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json'
COPY = ['price_reader.py', 'adaptive_price_bounds.json', 'adaptive_price_proposal.json', 'price_snapshot.py',
        'price_snapshot_child.py', 'frozen/adaptive_price_refresh@4.logic.py',
        'evaluation/market-pricing-claude/SNAPSHOT_ACTIVATION.json', REG_REL]
PROTECTED = COPY + ['card.json', 'customer_desk.py', 'market_runtime.py', 'recurring_trade_runtime.py']
SHOP = 'kimchyoungman'


def _hashes():
    return {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in PROTECTED}


def signed(market, cert):
    return base64.b64encode(Account.sign_message(encode_defunct(primitive=market_kit.canon(cert)),
                                                 private_key=market.key).signature).decode()


def exact_cost(b):
    a = b.get('acquisition_wei')
    return a['value_wei'] // a['credit_wei'] if isinstance(a, dict) else int(b['all_in_cost_credits'])


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = _hashes()
        cls.tmp = tempfile.mkdtemp(prefix='sell_phase_')
        cls.root = Path(cls.tmp)
        for f in COPY:
            (cls.root / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / f, cls.root / f)
        cls.prop = json.loads((cls.root / 'adaptive_price_proposal.json').read_text(encoding='utf-8'))
        cls.bounds = json.loads((cls.root / 'adaptive_price_bounds.json').read_text(encoding='utf-8'))
        cls.now = cls.prop['generated_at'] + 30          # inside the proposal's own validity window
        cls.reader = sp.native_reader(cls.root)
        mode, prices = cls.reader[0](str(cls.root), cls.now, None)
        assert mode == 'active' and prices, (mode, prices)
        cls.prices = prices
        cls.skus = sorted(prices)
        cls.fact = [k for k in cls.skus if sp.exact_cost_credits(cls.bounds['skus'][k]) is not None]
        assert cls.fact, 'no SKU with exact acquisition facts'
        cls.market = Account.create()                    # ephemeral market cert key (fixture units only)
        # scratch registry aligned to the reader (the REAL registry drifts; see test_real_registry_drift_refused)
        reg = json.loads((cls.root / REG_REL).read_text(encoding='utf-8'))
        for k in cls.skus:
            reg['checkout_registry'].setdefault(k, {})['price_credits'] = prices[k]
        (cls.root / REG_REL).write_text(json.dumps(reg), encoding='utf-8')

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)
        assert _hashes() == cls.before, 'production files changed'

    def unit(self, sku, key=None, **over):
        b, e = self.bounds['skus'][sku], self.prop['prices'][sku]
        x = self.now + 86400 if b['kind'] == 'food' else None
        cert = {'unit': b['unit'], 'sku': sku, 'shop': SHOP, 'grade': e['grade'], 'kind': b['kind'], 'expires_at': x}
        u = {'sku': sku, 'unit': b['unit'], 'grade': e['grade'], 'kind': b['kind'], 'expires_at': x,
             'cost': exact_cost(b), 'cert': {'cert': cert, 'sig': signed(key or self.market, cert)}}
        u.update(over)
        return u

    def snap(self, *units):
        return {'fetched_at': self.now, 'units': list(units) or [self.unit(s) for s in self.skus]}

    def approval(self, **over):
        a = sp.approval_template(self.root, self.now)
        a.update(approved=True, parent_accepted_sell_phase=True, owner_message_id='1', skus=list(self.skus),
                 expires_at=self.now + 3600)
        a.update(over)
        return a

    def admit(self, a=None, s=None, **kw):
        kw.setdefault('market_address', self.market.address)
        return sp.admit(self.root, a or self.approval(), s or self.snap(), self.now, reader=self.reader, **kw)


class Admission(Base):
    def test_positive_real_reader_genuine_cert(self):
        r = self.admit()
        self.assertTrue(r['active'], r)
        self.assertEqual({k: v['price'] for k, v in r['admitted'].items()}, {k: self.prices[k] for k in self.fact})
        for k in set(self.skus) - set(self.fact):   # e.g. Ge7c7a1f6: registry has no exact acquisition facts
            self.assertEqual(r['refused'][k], 'no_exact_acquisition_facts')
        for v in r['admitted'].values():
            self.assertGreaterEqual(v['price'], v['floor'])
            self.assertEqual(v['price_source'], 'market_ai_native_reader')
            self.assertGreater(v['price_ttl_expires_at'], self.now)
        self.assertFalse(r['acquisitions_allowed'])
        self.assertEqual(r['spend_wei'], 0)

    def test_D2_old_bogus_fixture_refused(self):
        """Exact repro of the rejection: '0xsig' certs and no cost admitted Ge7c7a1f6/Gfb75cab6."""
        bogus = []
        for s in self.skus:
            u = self.unit(s)
            u['cert']['sig'] = '0xsig'
            u.pop('cost')
            bogus.append(u)
        r = self.admit(s=self.snap(*bogus))
        self.assertFalse(r['active'], r)
        self.assertEqual(r['admitted'], {})
        self.assertEqual({r['refused'][k] for k in self.fact}, {'cert_signature'})
        self.assertNotIn('Gfb75cab6', r['admitted'])
        self.assertNotIn('Ge7c7a1f6', r['admitted'])

    def test_D2_wrong_key_missing_cost_and_cost_mismatch(self):
        s = self.fact[0]
        cases = {'cert_signature': self.unit(s, key=Account.create()),
                 'cost_missing': self.unit(s, cost=None),
                 'cost_not_exact': self.unit(s, cost=exact_cost(self.bounds['skus'][s]) + 1)}
        nc = self.unit(s)
        nc.pop('cost')
        cases['cost_missing_key'] = nc
        for want, u in cases.items():
            r = self.admit(self.approval(skus=[s]), self.snap(u))
            self.assertEqual(r['refused'].get(s), want.replace('_key', ''), (want, r))
            self.assertFalse(r['active'])

    def test_D2_market_address_unavailable_fails_closed(self):
        r = sp.admit(self.root, self.approval(), self.snap(), self.now, reader=self.reader)  # scratch: no address
        self.assertFalse(r['active'])
        self.assertTrue(any(p.startswith('fail_closed:') for p in r['problems']), r)

    def test_D4_real_registry_drift_refused(self):
        real = json.loads((ROOT / REG_REL).read_text(encoding='utf-8'))['checkout_registry']
        tmp = Path(tempfile.mkdtemp(prefix='sp_reg_'))
        try:
            shutil.copytree(self.root, tmp, dirs_exist_ok=True)
            reg = json.loads((tmp / REG_REL).read_text(encoding='utf-8'))
            reg['checkout_registry'] = real
            (tmp / REG_REL).write_text(json.dumps(reg), encoding='utf-8')
            a = sp.approval_template(tmp, self.now)
            a.update(approved=True, parent_accepted_sell_phase=True, owner_message_id='1', skus=list(self.skus),
                     expires_at=self.now + 3600)
            r = sp.admit(tmp, a, self.snap(), self.now, reader=self.reader, market_address=self.market.address)
            for k in self.skus:
                want = real.get(k, {}).get('price_credits')
                if want != self.prices[k]:
                    self.assertTrue(r['refused'][k].startswith('registry_reader_price_mismatch'), r)
                    self.assertNotIn(k, r['admitted'])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_D4_ttl_expiry_refused(self):
        later = self.now + self.bounds['max_policy_age_seconds'] + 1
        a = self.approval(issued_at=later, expires_at=later + 60, skus=list(self.fact))
        r = sp.admit(self.root, a, dict(self.snap(), fetched_at=later), later, reader=self.reader,
                     market_address=self.market.address)
        self.assertFalse(r['active'])
        self.assertEqual(set(r['refused'].values()), {'no_validated_reader_price'})

    def test_template_is_inactive(self):
        r = sp.admit(self.root, sp.approval_template(self.root, self.now), self.snap(), self.now, reader=self.reader)
        self.assertFalse(r['active'])
        self.assertIn('not_parent_accepted', r['problems'])
        self.assertIn('skus', r['problems'])

    def test_maintenance_without_approval(self):
        for a in ({}, None, {'approved': True}):
            self.assertFalse(self.admit(a=a or {'x': 1})['active'])

    def test_nonce_reuse_and_persistence(self):
        a = self.approval()
        led = sp.NonceLedger(self.root / 'nonces.json')
        led.consume(a['nonce'])
        self.assertIn('nonce_reused', self.admit(a, consumed=led.consumed())['problems'])
        with self.assertRaises(sp.Refuse):
            led.consume(a['nonce'])
        (self.root / 'nonces.json.tmp').write_text('{"consumed": [', encoding='utf-8')  # crash leftover
        self.assertEqual(led.consumed(), {a['nonce']})

    def test_window_budget_pins(self):
        self.assertTrue(self.admit(self.approval(expires_at=self.now - 1))['problems'])
        self.assertTrue(self.admit(self.approval(expires_at=self.now + sp.MAX_WINDOW + 3600))['problems'])
        self.assertIn('budget_spend_must_be_zero', self.admit(self.approval(spend_wei=1))['problems'])
        self.assertIn('acquisitions_must_stay_denied', self.admit(self.approval(acquisitions_allowed=True))['problems'])
        a = self.approval()
        a['pins'] = dict(a['pins'], **{'price_reader.py': '0' * 64})
        self.assertIn('source_pins_stale_parent_rebind_required', self.admit(a)['problems'])

    def test_unit_negatives(self):
        s = self.fact[0]
        g = self.unit(s)['grade']
        other = {'A': 'B', 'B': 'C', 'C': 'A'}[g]
        cases = {'cert_missing': self.unit(s, cert=None),
                 'unit_mismatch_registry': self.unit(s, unit='u-other'),
                 'cert_grade_binding': self.unit(s, grade=other)}
        for want, u in cases.items():
            r = self.admit(self.approval(skus=[s]), self.snap(u))
            self.assertEqual(r['refused'].get(s), want, (want, r))

    def test_below_cost(self):
        s = self.fact[0]
        low = (lambda r, n, g: ('active', {s: 1}), self.reader[1])
        r = sp.admit(self.root, self.approval(skus=[s]), self.snap(), self.now, reader=low,
                     market_address=self.market.address)
        self.assertTrue(r['refused'][s].startswith('below_cost'))

    def test_post_allowed(self):
        adm = self.admit()['admitted']
        s = self.fact[0]
        ok = json.dumps({'method': 'message/send', 'params': {'sku': s}}).encode()
        self.assertEqual(sp.post_skus(ok, adm), {s})
        for bad in ({'method': 'supply/restock', 'params': {'sku': s}}, {'params': {'sku': 'G02f9f99c'}},
                    {'method': 'message/send'}, {'op': 'pay', 'sku': s},
                    {'params': {'sku': s, 'unit': 'u-held00000001'}}):
            self.assertIsNone(sp.post_skus(json.dumps(bad).encode(), adm), bad)
        self.assertIsNone(sp.post_skus(b'not json', adm))


async def _asgi(app, method, path, body=b''):
    out, sent = {}, [False]

    async def receive():
        if sent[0]:
            return {'type': 'http.disconnect'}
        sent[0] = True
        return {'type': 'http.request', 'body': body, 'more_body': False}

    async def send(m):
        if m['type'] == 'http.response.start':
            out['status'] = m['status']
        elif m['type'] == 'http.response.body':
            out['body'] = out.get('body', b'') + m.get('body', b'')
    await app({'type': 'http', 'method': method, 'path': path, 'headers': []}, receive, send)
    return out['status'], json.loads(out['body'] or b'null')


class MaintenanceComposition(Base):
    """D1: REAL hold_maintenance.install on the ACTUAL agent_kit module (inner factory is a counting stand-in for
    the SDK app body; the maintenance + sale-phase layers under test are the real installed ones)."""

    def setUp(self):
        import price_snapshot
        self.ps = price_snapshot
        self.orig = (agent_kit.Toolbox.__dict__['__init__'], agent_kit.Signer.__dict__['do'], agent_kit.agent_app,
                     price_snapshot.served_inventory, price_snapshot.propose)
        self.hits = []
        adm = self.admit()['admitted']
        self.adm = adm
        card = {'name': 'c', 'products': [{'sku': k, 'unit': v['unit'], 'price': v['price']} for k, v in adm.items()]
                + [{'sku': 'G02f9f99c', 'unit': 'u-e5500db82f4b', 'price': 14500}]}

        def inner_factory(*a, **kw):
            async def app(scope, receive, send):
                if scope['method'] == 'POST':
                    self.hits.append(json.loads((await receive())['body']))
                    out = {'jsonrpc': '2.0', 'result': {'inner': True}}
                else:
                    out = card
                await send({'type': 'http.response.start', 'status': 200, 'headers': []})
                await send({'type': 'http.response.body', 'body': json.dumps(out).encode()})
            return app
        agent_kit.agent_app = inner_factory
        self.hroot = Path(tempfile.mkdtemp(prefix='sp_hm_'))
        (self.hroot / 'card.json').write_text('{}', encoding='utf-8')
        ap = self.hroot.parent / (self.hroot.name + '.approval.json')
        a = hm.make_approval(self.hroot)
        a['parent_accepted'] = True
        ap.write_text(json.dumps(a), encoding='utf-8')
        self.ap = ap
        hm._INSTALL = None
        r = hm.install(agent_kit, self.hroot, ap)
        self.assertTrue(r['installed'], r)
        self.app = agent_kit.agent_app()
        self.wallet = maroo.Wallet.generate()
        self.signer = agent_kit.Signer({'shop': self.wallet}, self.hroot)

    def tearDown(self):
        self.signer.http.shutdown()
        self.signer.http.server_close()
        if hm._INSTALL is not None:
            hm._rollback(hm._INSTALL)
            hm._INSTALL = None
        agent_kit.agent_app = self.orig[2]
        shutil.rmtree(self.hroot, ignore_errors=True)
        self.ap.unlink(missing_ok=True)
        self.assertEqual(self.orig, (agent_kit.Toolbox.__dict__['__init__'], agent_kit.Signer.__dict__['do'],
                                     agent_kit.agent_app, self.ps.served_inventory, self.ps.propose))

    def post(self, obj):
        return asyncio.run(_asgi(self.app, 'POST', '/', json.dumps(obj).encode()))

    def enable(self, adm=None):
        return sp.enable_sale_phase(agent_kit, self.hroot, sp.SaleGate(self.adm if adm is None else adm,
                                                                       self.now + 3600, clock=lambda: self.now))

    def test_D1_before_repair_shape_still_503_without_sale_phase(self):
        s = self.fact[0]
        st, _ = self.post({'method': 'message/send', 'params': {'sku': s}})
        self.assertEqual((st, self.hits), (503, []))
        st, c = asyncio.run(_asgi(self.app, 'GET', hm.CARD_PATH))
        self.assertEqual(c['products'], [])

    def test_D1_admitted_post_reaches_inner_others_503(self):
        r = self.enable()
        self.assertTrue(r['enabled'], r)
        self.assertTrue(hm.install_ready(self.hroot))            # no guard identity broken
        s = self.fact[0]
        self.assertEqual(self.post({'method': 'message/send', 'params': {'sku': s}})[0], 200)
        self.assertEqual(len(self.hits), 1)
        held = self.post({'method': 'message/send', 'params': {'sku': s, 'unit': 'u-held00000001'}})
        acq = self.post({'method': 'supply/restock', 'params': {'sku': s}})
        other = self.post({'method': 'message/send', 'params': {'sku': 'G02f9f99c'}})
        self.assertEqual((held[0], acq[0], other[0], len(self.hits)), (503, 503, 503, 1))
        st, c = asyncio.run(_asgi(self.app, 'GET', hm.CARD_PATH))
        self.assertEqual({p['sku']: p['price'] for p in c['products']}, {k: v['price'] for k, v in self.adm.items()})

    def test_D1_foreign_hook_disables_sale_phase(self):
        self.enable()
        cur = agent_kit.Signer.__dict__['do']
        agent_kit.Signer.do = lambda self, req: 'foreign'
        try:
            self.assertFalse(hm.install_ready(self.hroot))
            self.assertEqual(self.post({'method': 'message/send', 'params': {'sku': self.fact[0]}})[0], 503)
            self.assertEqual(self.hits, [])
        finally:
            agent_kit.Signer.do = cur

    def test_D1_signer_boundary(self):
        perm = {'wallet': ['sign_jwt', 'pay'], 'identity': ['shop']}
        cap = self.signer.grant(sp.SALE_TOOL, perm, 60)
        other = self.signer.grant('restock_tool', perm, 60)
        jwt = {'cap': cap, 'op': 'sign_jwt', 'role': 'shop', 'payload': {'sub': 'x'}}
        with self.assertRaises(hm.MaintenanceClosed):
            self.signer.do(jwt)
        self.enable()
        self.assertIsInstance(self.signer.do(jwt), str)                       # value never printed
        with self.assertRaises(hm.MaintenanceClosed):
            self.signer.do(dict(jwt, cap=other))
        with self.assertRaises(hm.MaintenanceClosed):
            self.signer.do({'cap': cap, 'op': 'pay', 'role': 'shop', 'to': '0x' + '1' * 40, 'wei': 1,
                            'testing': True})
        sp.disable_sale_phase()
        with self.assertRaises(hm.MaintenanceClosed):
            self.signer.do(jwt)

    def test_D1_empty_or_expired_gate_refuses_enable(self):
        self.assertFalse(self.enable({})['enabled'])
        g = sp.SaleGate(self.adm, self.now - 1, clock=lambda: self.now)
        self.assertFalse(sp.enable_sale_phase(agent_kit, self.hroot, g)['enabled'])


import checkout_closure as cc  # noqa: E402
import test_checkout_closure as tcc  # noqa: E402

D3_EVIDENCE = {}


class SdkCheckoutComposed(tcc.Base):
    """D3: ACTUAL SDK checkout (real forge_runner guard + agent_kit.Signer ephemeral wallet + worker_shim FakeRPC
    inventory) after a REAL owner_batch purchase loop in a scratch root, composed with the REAL installed
    hold_maintenance + sale phase. Price comes only from the native market-AI reader. No production key/JWT."""

    def install_maintenance(self):
        import price_snapshot
        self.orig = (agent_kit.Toolbox.__dict__['__init__'], agent_kit.Signer.__dict__['do'], agent_kit.agent_app,
                     price_snapshot.served_inventory, price_snapshot.propose)
        hm._INSTALL = None
        a = hm.make_approval(self.root)
        a['parent_accepted'] = True
        ap = self.tmp / 'hm_approval.json'
        ap.write_text(json.dumps(a), encoding='utf-8')
        r = hm.install(agent_kit, self.root, ap)
        self.assertTrue(r['installed'], r)

    def tearDown(self):
        if hm._INSTALL is not None:
            hm._rollback(hm._INSTALL)
            hm._INSTALL = None
        super().tearDown()

    def admit_unit(self, u):
        now = time.time()
        a = sp.approval_template(self.root, now)
        a.update(approved=True, parent_accepted_sell_phase=True, owner_message_id='1', skus=[u['sku']],
                 expires_at=now + 600)
        return sp.admit(self.root, a, self.snap(u), now, market_address=self.market.address)

    def test_D3_one_unit_sdk_checkout_and_held_same_sku(self):
        u, native = self.closed_loop()
        self.approve_in_copy()
        self.install_maintenance()
        r = self.admit_unit(u)
        self.assertTrue(r['active'], r)
        self.assertEqual(r['admitted'][tcc.SKU]['price'], native['price'])        # market-AI native price only
        # NOTE (observed, reported unresolved): the direct owner one-off path (cc.run_toolbox: signer.grant +
        # forge_runner subprocess) uses no Toolbox instance and no sign op, so hold_maintenance alone does NOT gate
        # it; a maintenance-only call here reserved the unit. Public sale gating is agent_app POST + Toolbox (D1).
        closed = {'error': 'not_probed: maintenance-only direct run_toolbox would reserve the unit (ungated path)'}
        en = sp.enable_sale_phase(agent_kit, self.root, sp.SaleGate(r['admitted'], time.time() + 600))
        self.assertTrue(en['enabled'], en)
        out = self.oneoff('task-1', u, wd='tb1')
        self.assertEqual((out.get('result') or {}).get('state'), 'completed', out)
        self.assertEqual(out['payments_sent'], [])
        held = self.unit(uid='u-held0002cc')                                       # SAME SKU, not the receipt unit
        rh = self.admit_unit(held)
        self.assertEqual(rh['refused'].get(tcc.SKU), 'unit_mismatch_registry', rh)
        oh = self.oneoff('task-h', held, wd='tb2')
        self.assertEqual(oh.get('error'), 'inventory_unit_not_confirmed_receipt', oh)
        D3_EVIDENCE.update(
            native_price=native['price'], admitted=r['admitted'][tcc.SKU]['price'],
            maintenance_only_result=(closed.get('result') or closed.get('error')),
            sale_phase_state=out['result'].get('state'),
            checkout_jwt_sha256=hashlib.sha256(json.dumps((out['result'].get('data') or {}).get('checkout_jwt'))
                                               .encode()).hexdigest(),   # ephemeral fixture JWT never stored
            payments_sent=out['payments_sent'],
            held_admit=rh['refused'], held_checkout=oh.get('error'))
        out_path = Path(__file__).resolve().parent / 'SALE_EXACT' / 'd3_sdk_checkout_evidence.json'
        out_path.write_text(json.dumps(D3_EVIDENCE, indent=1, default=str), encoding='utf-8')


if __name__ == '__main__':
    unittest.main(verbosity=2)

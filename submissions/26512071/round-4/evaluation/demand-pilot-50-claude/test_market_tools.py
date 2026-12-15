"""Independent positive/negative audit of the ACTUAL market-forged tools safe_supply_demand@2 and
generic_sku_checkout@3: their exact on-disk logic.py runs against a fixture root inside the project, through the
real SDK forge_runner.Kit (testing=False) -> production DemandGuardedSigner -> official Signer.do -> maroo.pay with a
fake RPC, fake market HTTP and ephemeral keys. Permissions are the planned permission-only upgrade
(executor wallet [pay], issuer wallet [sign_jwt]); the tool bodies are byte-identical to the installed ones."""
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parents[2]/'scripts/round4')]
import agent_kit as kit
import forge_runner
import httpx
import maroo
import market_kit as mk
from eth_utils import keccak
import gas_budget_guard as gg
import demand_pilot_guard as dg

SUPPLIER, ISSUER = 'safe_supply_demand', 'generic_sku_checkout'
DEPS = ['tools/safe_supply_demand/logic.py', 'tools/generic_sku_checkout/logic.py',
        'evaluation/demand-pilot-50-claude/frozen-safe-supply-kimchi-v4.py',
        'evaluation/price-and-demand-claude/frozen-checkout-v9.py']
TOOL_SHA = {t: hashlib.sha256((ROOT/'tools'/t/'logic.py').read_bytes()).hexdigest() for t in (SUPPLIER, ISSUER)}
TO = '0x' + '44' * 20
GAS_EST, GAS_PRICE = 21000, 10**9
PERM_SUP = {'network': ['market.ourolabs.ai'], 'write': ['demand_supply_records'], 'identity': ['shop'],
            'wallet': ['pay'], 'pay_limit': 50000}
PERM_ISS = {'network': ['market.ourolabs.ai'], 'write': ['demand_checkout_records'], 'identity': ['shop'],
            'wallet': ['sign_jwt']}
SHOP = 'kimchyoungman'
JID = 'journal_demand_test_0001'


class FakeRpc:
    def __init__(self):
        self.raws, self.send_error = [], None

    def __call__(self, method, *params, timeout=20):
        if method == 'eth_estimateGas':
            return hex(GAS_EST)
        if method == 'eth_getTransactionCount':
            return hex(len(self.raws))
        if method == 'eth_gasPrice':
            return hex(GAS_PRICE)
        if method == 'eth_sendRawTransaction':
            if self.send_error:
                raise self.send_error
            raw = bytes.fromhex(params[0][2:])
            self.raws.append(raw)
            return '0x' + keccak(raw).hex()
        if method == 'eth_getTransactionReceipt':
            return {'status': '0x1'}
        raise AssertionError(method)


class R:
    def __init__(self, code, body):
        self.status_code, self.body = code, body

    def json(self):
        return self.body


class Market:
    """Fake market HTTP with the actual documented shapes (402 supply quote, credit_wei, inventory/catalog)."""
    def __init__(self):
        self.quotes, self.inventory, self.confirms, self.catalog = {}, [], [], []

    def get(self, url, headers=None, timeout=None):
        assert headers == {'authorization': 'Bearer tok'}, headers
        if url.endswith('/api/chain'):
            return R(200, {'credit_wei': 10**15})
        if url.endswith('/api/inventory'):
            return R(200, {'units': list(self.inventory)})
        if url.endswith('/api/catalog'):
            return R(200, {'items': list(self.catalog)})
        raise AssertionError(url)

    def post(self, url, headers=None, json=None, timeout=None):
        assert url.endswith('/api/supply')
        if 'quote' in json:
            self.confirms.append(json)
            q = self.quotes[json['quote']]
            self.inventory.append(dict(q['units'][0], unit='u-' + json['quote']))
            return R(200, {'confirmed': True})
        q = self.quotes.get(json['sku'])
        return R(402, q) if q else R(404, {'error': 'unknown sku'})


def quote(sku, goods=1000, storage=50, kind='goods', exp=None, **over):
    total = goods + storage
    q = dict(quote=sku, goods=goods, storage=storage, total=total,
             pay=dict(wei=str(total * 10**15), to=TO, data='0xab'),
             units=[dict(sku=sku, kind=kind, expires_at=exp)])
    q.update(over)
    return q


class Base(unittest.TestCase):
    def setUp(self):
        (HERE/'fixture-runs').mkdir(exist_ok=True)
        self.root = Path(tempfile.mkdtemp(dir=HERE/'fixture-runs'))
        self.addCleanup(shutil.rmtree, self.root, True)
        for rel in DEPS:                                   # full pinned dependency closure, byte-identical
            (self.root/rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT/rel, self.root/rel)
        for rel in DEPS:
            self.assertEqual((self.root/rel).read_bytes(), (ROOT/rel).read_bytes())
        self.keys = {'shop': maroo.Wallet.generate()}
        self.init_id = dg.DemandLedger(self.root).initialize()
        self.ready = {'G0000aaa1', 'G0000aaa2', 'G0000aaa3'}
        S = dg.demand_signer(gg.guarded_signer(kit.Signer), kit.Signer, {TOOL_SHA[SUPPLIER]},
                             lambda s: s in self.ready, self.init_id, lambda s: 3000 if s in self.ready else None)
        self.signer = S(self.keys, self.root)
        self.addCleanup(lambda: (self.signer.http.shutdown(), self.signer.http.server_close()))
        self.rpc, self.market = FakeRpc(), Market()
        self.signs = []
        do = self.signer.do
        def counted(req):
            out = do(req)                                  # only successful wallet operations are counted
            self.signs.append(req.get('op'))
            return out
        self.signer.do = counted
        for p in (patch.object(maroo, 'rpc', self.rpc), patch.object(kit, 'log', lambda *a: None),
                  patch.object(httpx, 'get', self.market.get), patch.object(httpx, 'post', self.market.post)):
            p.start()
            self.addCleanup(p.stop)

    def call(self, tool, perm, args):
        k = forge_runner.Kit({'signer': self.signer.url, 'cap': self.signer.grant(tool, perm, 30),
                              'market': 'https://market.ourolabs.ai', 'name': SHOP, 'shop_url': 'https://shop',
                              'tokens': {'shop': 'tok'}, 'entities': ['shop']}, perm, False)
        for w in perm.get('write') or []:                 # SDK guarded_open mkdirs a permitted write parent
            (self.root/w).mkdir(parents=True, exist_ok=True)
        ns = {'__name__': 'tool_' + tool}
        exec(compile((self.root/'tools'/tool/'logic.py').read_bytes(), tool, 'exec'), ns)
        cwd = os.getcwd()
        os.chdir(self.root)
        try:
            return ns['run'](args, k)
        finally:
            os.chdir(cwd)


class SupplierTests(Base):
    def setUp(self):
        super().setUp()                 # supplier@3 gate: accepted parent activation listing the SKU, before any I/O
        self.write_activation(['G0000aaa1', 'G0000aaa2', 'G0000aaa3'])

    def write_activation(self, skus, accepted=True):
        p = self.root/'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json'
        p.write_text(json.dumps(dict(schema='demand-pilot-parent-activation-v1', mandate_id=dg.MANDATE_ID,
                                     accepted=accepted, checkout_registry={s: {} for s in skus})), encoding='utf-8')

    def test_execute_without_accepted_activation_does_no_io(self):
        self.market.quotes['G0000aaa1'] = quote('G0000aaa1')
        posts = []
        orig = self.market.post
        self.market.post = lambda *a, **k: (posts.append(a), orig(*a, **k))[1]
        for acc, skus in ((False, ['G0000aaa1']), (True, ['G0000aaa2'])):
            self.write_activation(skus, acc)
            with patch.object(httpx, 'post', self.market.post):
                self.assertEqual(self.buy('G0000aaa1').get('reason'), 'activation_required')
        self.assertEqual((posts, self.rpc.raws), ([], []))
        self.assertFalse((self.root/dg.INTENT_DIR/'demand_supply_intent_G0000aaa1.json').exists())

    def buy(self, sku):
        return self.call(SUPPLIER, PERM_SUP, dict(sku=sku, qty=1, execute=True, mandate_id=dg.MANDATE_ID,
                                                  max_tokrw=50, go=True))

    def record(self, sku):
        return json.loads((self.root/dg.INTENT_DIR/f'demand_supply_intent_{sku}.json').read_text(encoding='utf-8'))

    def test_goods_positive_quote_pending_guard_pay_confirm_inventory_then_no_repay(self):
        self.market.quotes['G0000aaa1'] = quote('G0000aaa1')
        r = self.buy('G0000aaa1')
        self.assertEqual((r.get('ok'), r.get('state')), (True, 'SETTLED'), r)
        snap = dg.DemandLedger(self.root, expect_init_id=self.init_id).snapshot()
        self.assertEqual([(i['sku'], i['quote_id'], i['outcome']) for i in snap['intents']],
                         [('G0000aaa1', 'G0000aaa1', 'confirmed')])
        self.assertEqual(snap['spent_wei'], 1050 * 10**15 + GAS_EST * 12 // 10 * GAS_PRICE)
        self.assertEqual((len(self.rpc.raws), self.market.confirms[0]['tx_hash']),
                         (1, snap['intents'][0]['signed_hash']))
        self.assertEqual(self.record('G0000aaa1')['state'], 'SETTLED')
        r2 = self.buy('G0000aaa1')
        self.assertEqual((r2.get('reason'), len(self.rpc.raws)), ('already_reserved', 1))

    def test_food_float_expiry_positive_and_record_is_guard_contract(self):
        self.market.quotes['G0000aaa2'] = quote('G0000aaa2', kind='food', exp=time.time() + 7200.5)
        seen, orig = [], dg.read_intent
        with patch.object(dg, 'read_intent', lambda root, now=None: seen.append(orig(root, now)) or seen[-1]):
            self.assertEqual(self.buy('G0000aaa2').get('state'), 'SETTLED')
        self.assertEqual((seen[0].sku, seen[0].credits), ('G0000aaa2', 1050))    # guard read the pending record
        self.assertEqual(self.record('G0000aaa2')['mandate_id'], dg.MANDATE_ID)

    def test_quote_only_never_pays(self):
        self.market.quotes['G0000aaa1'] = quote('G0000aaa1')
        r = self.call(SUPPLIER, PERM_SUP, dict(sku='G0000aaa1'))
        self.assertEqual((r.get('mode'), self.rpc.raws, self.signs), ('quote_only', [], []))

    def test_counterexamples_never_pay(self):
        now = time.time()
        cases = {
            'food_bool_expiry': quote('G0000aaa1', kind='food', exp=True),
            'food_nan_expiry': quote('G0000aaa1', kind='food', exp=float('nan')),
            'food_expired': quote('G0000aaa1', kind='food', exp=now - 1),
            'goods_with_expiry': quote('G0000aaa1', exp=now + 999),
            'fees_not_in_total': quote('G0000aaa1', total=1000),
            'two_units': quote('G0000aaa1', units=[dict(sku='G0000aaa1', kind='goods', expires_at=None)] * 2),
            'wrong_unit_sku': quote('G0000aaa1', units=[dict(sku='G0000ffff', kind='goods', expires_at=None)]),
            'value_mismatch': quote('G0000aaa1', pay=dict(wei=str(9 * 10**18), to=TO, data='0xab')),
            'bad_data': quote('G0000aaa1', pay=dict(wei=str(1050 * 10**15), to=TO, data='zz')),
            'over_50': quote('G0000aaa1', goods=50001),
            'closed_window': quote('G0000aaa1', expires_at=int(now) - 1),
            'missing_quote_id': {k: v for k, v in quote('G0000aaa1').items() if k != 'quote'},
        }
        for name, q in cases.items():
            with self.subTest(name):
                self.market.quotes['G0000aaa1'] = q
                r = self.buy('G0000aaa1')
                self.assertFalse(r.get('ok'), (name, r))
        self.market.quotes.clear()
        self.assertFalse(self.buy('G0000aaa1').get('ok'))              # no quote (404)
        self.assertFalse(self.buy('../x').get('ok'))                  # invalid sku
        self.assertEqual((self.rpc.raws, [s for s in self.signs if s == 'pay']), ([], []))
        self.assertEqual(dg.DemandLedger(self.root, expect_init_id=self.init_id).snapshot()['intents'], [])

    def test_server_ttl_never_extended(self):
        start = int(time.time())
        self.market.quotes['G0000aaa1'] = quote('G0000aaa1', expires_at=start + 30)
        seen, orig = [], dg.read_intent
        with patch.object(dg, 'read_intent', lambda root, now=None: seen.append(orig(root, now)) or seen[-1]):
            self.assertEqual(self.buy('G0000aaa1').get('state'), 'SETTLED')
        self.assertEqual(seen[0].quote_expires_at, start + 30)          # server deadline kept, not extended
        self.market.quotes['G0000aaa2'] = quote('G0000aaa2', expires_at=start + 30.5)   # F1 fixed in @3: floored
        seen.clear()
        with patch.object(dg, 'read_intent', lambda root, now=None: seen.append(orig(root, now)) or seen[-1]):
            self.assertEqual(self.buy('G0000aaa2').get('state'), 'SETTLED')
        self.assertEqual(seen[0].quote_expires_at, start + 30)
        self.market.quotes['G0000aaa3'] = quote('G0000aaa3', expires_at=time.time() - 0.5)  # expired float
        self.assertFalse(self.buy('G0000aaa3').get('ok'))
        self.assertEqual(len(self.rpc.raws), 2)

    def test_unknown_persists_across_calls_and_processes_and_blocks_other_skus(self):
        self.market.quotes['G0000aaa1'] = quote('G0000aaa1')
        self.rpc.send_error = RuntimeError('rpc down')
        self.assertEqual(self.buy('G0000aaa1').get('reason'), 'payment_unknown')
        self.rpc.send_error = None
        self.assertEqual(self.buy('G0000aaa1').get('reason'), 'unresolved_liability')
        self.market.quotes['G0000aaa2'] = quote('G0000aaa2')
        self.assertFalse(self.buy('G0000aaa2').get('ok'))             # guard: earlier intent UNKNOWN
        out = subprocess.run([sys.executable, '-c', 'import sys;sys.path[:0]=[sys.argv[1]];import demand_pilot_guard '
                              'as dg;print(dg.DemandLedger(sys.argv[2]).snapshot()["unresolved"])',
                              str(ROOT), str(self.root)], capture_output=True, text=True)
        self.assertEqual(out.stdout.strip(), '[1]', out.stderr)
        self.assertEqual(self.rpc.raws, [])

    def test_profitable_q1_unprofitable_q2_at_signing_is_refused(self):
        self.market.quotes['G0000aaa1'] = quote('G0000aaa1')                       # q1: 1050 -> profitable
        self.assertEqual(self.call(SUPPLIER, PERM_SUP, dict(sku='G0000aaa1')).get('mode'), 'quote_only')
        self.market.quotes['G0000aaa1'] = quote('G0000aaa1', goods=2710, storage=50)  # q2 at execute: 2760
        self.assertFalse(self.buy('G0000aaa1').get('ok'))                          # 3000-240-2760-1 <= 0
        self.market.quotes['G0000aaa2'] = quote('G0000aaa2', goods=2709, storage=50)  # 2759 -> net 0 -> refused
        self.assertFalse(self.buy('G0000aaa2').get('ok'))
        self.assertEqual((self.rpc.raws, dg.DemandLedger(self.root, expect_init_id=self.init_id).snapshot()['intents']),
                         ([], []))
        # The executor's PAYMENT_PENDING records stay (never auto-released): the pilot HOLDS with concrete evidence.
        self.market.quotes['G0000aaa3'] = quote('G0000aaa3')
        self.assertFalse(self.buy('G0000aaa3').get('ok'))
        with self.assertRaises(gg.GuardRejected) as e:
            dg.read_intent(self.root)
        self.assertIn('found 3', str(e.exception))
        self.assertEqual(self.rpc.raws, [])

    def test_profit_positive_admission_at_signing(self):
        self.market.quotes['G0000aaa3'] = quote('G0000aaa3', goods=2708, storage=50)  # 2758 -> net +1 -> admitted
        self.assertEqual(self.buy('G0000aaa3').get('state'), 'SETTLED')
        self.assertEqual(len(self.rpc.raws), 1)

    def test_sku_without_accepted_checkout_is_refused_before_signing(self):
        self.market.quotes['G0000bbb1'] = quote('G0000bbb1')
        self.assertFalse(self.buy('G0000bbb1').get('ok'))
        self.assertEqual(self.rpc.raws, [])


def cert(sku, unit, grade, kind, exp, market_key):
    c = dict(expires_at=exp, grade=grade, kind=kind, shop=SHOP, sku=sku, supplied_at=1795596225, unit=unit)
    return dict(cert=c, sig=mk.b64url(market_key.sign(mk.canon(c))))


class IssuerTests(Base):
    SKU = 'G0000aaa1'

    def setUp(self):
        super().setUp()
        self.mkey = maroo.Wallet.generate()
        self.activate()
        (self.root/'demand_checkout_records').mkdir(exist_ok=True)
        self.journal(dict(schema='demand-checkout-journal-v1', sku=self.SKU, journal_id=JID, reservations={}))
        self.market.catalog = [dict(sku=self.SKU, list_price=14500), dict(sku='G0000aaa2', list_price=9000)]
        self.unit = dict(sku=self.SKU, unit='u-1', grade='C', kind='goods', expires_at=None,
                         cert=cert(self.SKU, 'u-1', 'A', 'goods', None, self.mkey))
        self.market.inventory = [self.unit]

    def activate(self, **entry):
        reg = {self.SKU: dict(dict(tool=ISSUER, logic_sha256=TOOL_SHA[ISSUER], price_credits=3000, journal_id=JID,
                                   kind='goods'), **entry)}
        p = self.root/'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json'
        p.write_text(json.dumps(dict(schema='demand-pilot-parent-activation-v1', accepted=True,
                                     checkout_registry=reg)), encoding='utf-8')

    def journal(self, st, sku=None):
        (self.root/'demand_checkout_records'/f'{sku or self.SKU}.json').write_text(json.dumps(st), encoding='utf-8')

    def checkout(self, task='t1', **data):
        return self.call(ISSUER, PERM_ISS, dict(task_id=task, data=dict(dict(sku=self.SKU, qty=1), **data)))

    def test_goods_positive_real_jwt_current_grade_unmodified_cert_private_and_retry(self):
        r = self.checkout()
        self.assertEqual(r.get('state'), 'completed', r)
        tok = r['data']['checkout_jwt']
        self.assertEqual(json.loads(mk.unb64url(tok.split('.')[0])), {'alg': 'EIP191', 'typ': 'JWT'})
        p = mk.jwt_payload(tok, self.keys['shop'].address)               # actual SDK verification
        self.assertIsNotNone(p)
        self.assertEqual((p['item'], p['price'], p['unit'], p['claim'], p['private'], p['currency']),
                         (self.SKU, 3000, 'u-1', 'C', True, 'credits'))
        self.assertEqual(p['cert'], self.unit['cert'])                    # original cert A preserved, claim C
        self.assertEqual(self.checkout()['data']['checkout_jwt'], tok)  # same-task retry: same JWT
        self.assertEqual(self.signs.count('sign_jwt'), 1)
        self.assertEqual(self.checkout(task='t2').get('reason'), 'unit_reserved')
        self.assertEqual(self.signs.count('sign_jwt'), 1)

    def test_food_finite_positive(self):
        self.activate(kind='food')
        exp = time.time() + 86400.5
        self.market.inventory = [dict(self.unit, kind='food', expires_at=exp,
                                      cert=cert(self.SKU, 'u-1', 'B', 'food', int(exp), self.mkey))]
        self.assertEqual(self.checkout(use_within_hours=2).get('state'), 'completed')
        self.assertEqual(self.checkout(task='t9', use_within_hours=48).get('reason'), 'invalid_use_within_hours')

    def test_rejections_sign_nothing(self):
        bad = [
            ('kind_mismatch', lambda: self.activate(kind='food'), {}),
            ('self_hash', lambda: self.activate(logic_sha256='0' * 64), {}),
            ('price_bool', lambda: self.activate(price_credits=True), {}),
            ('extra_key', lambda: self.activate(extra=1), {}),
            ('not_accepted', lambda: (self.root/'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json')
             .write_text('{"accepted": false, "checkout_registry": {}}'), {}),
            ('dup_keys', lambda: (self.root/'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json')
             .write_text('{"accepted": true, "accepted": true, "checkout_registry": {}}'), {}),
            ('missing_journal', lambda: (self.root/'demand_checkout_records'/f'{self.SKU}.json').unlink(), {}),
            ('corrupt_journal', lambda: (self.root/'demand_checkout_records'/f'{self.SKU}.json').write_text('{'), {}),
            ('journal_id', lambda: self.journal(dict(schema='demand-checkout-journal-v1', sku=self.SKU,
                                                     journal_id='x' * 16, reservations={})), {}),
            ('wrong_cert_unit', lambda: self.market.inventory.__setitem__(0, dict(
                self.unit, cert=cert(self.SKU, 'u-2', 'A', 'goods', None, self.mkey))), {}),
            ('foreign_shop_cert', lambda: self.market.inventory.__setitem__(0, dict(
                self.unit, cert=dict(self.unit['cert'], cert=dict(self.unit['cert']['cert'], shop='other')))), {}),
            ('bad_grade', lambda: self.market.inventory.__setitem__(0, dict(self.unit, grade='D')), {}),
            ('goods_with_expiry', lambda: self.market.inventory.__setitem__(0, dict(self.unit, expires_at=9e9)), {}),
            ('price_claim', lambda: None, dict(price=2999)),
            ('grade_claim', lambda: None, dict(claim='A')),
            ('qty2', lambda: None, dict(qty=2)),
            ('g02_route', lambda: None, dict(sku='G02f9f99c')),
        ]
        for name, mutate, data in bad:
            with self.subTest(name):
                self.setUp()
                mutate()
                r = self.checkout(**data)
                self.assertNotEqual(r.get('state'), 'completed', (name, r))
                self.assertEqual(self.signs.count('sign_jwt'), 0, name)

    def test_testing_kit_and_wallet_empty_source_version_sign_nothing(self):
        k = forge_runner.Kit({'market': 'x', 'name': SHOP, 'tokens': {'shop': 'tok'}}, PERM_ISS, True)
        ns = {}
        exec(compile((self.root/'tools'/ISSUER/'logic.py').read_bytes(), ISSUER, 'exec'), ns)
        self.assertEqual(ns['run']({'task_id': 't', 'data': {'sku': self.SKU}}, k)['reason'], 'testing_not_allowed')
        r = self.call(ISSUER, dict(PERM_ISS, wallet=[]), dict(task_id='t1', data=dict(sku=self.SKU, qty=1)))
        self.assertNotEqual(r.get('state'), 'completed')                  # installed SOURCE perms cannot sign
        self.assertEqual(self.signs.count('sign_jwt'), 0)



class InitializerProducerConsumerTests(Base):
    """activate_demand.accept (owned producer) -> generic_sku_checkout@3 + load_activation (consumers), real data."""
    def setUp(self):
        super().setUp()
        for f in ('demand_pilot_guard.py', 'demand_pilot.py'):
            shutil.copyfile(ROOT/f, self.root/f)
        sys.path.insert(0, str(HERE))
        import activate_demand as ad
        self.ad = ad
        self.args = (self.root, SUPPLIER, ISSUER, ['G0000aaa1:goods:3000'], self.init_id,
                     hashlib.sha256((ROOT/'demand_pilot_guard.py').read_bytes()).hexdigest(),
                     hashlib.sha256((ROOT/'demand_pilot.py').read_bytes()).hexdigest())

    def test_accept_feeds_issuer_and_loader_then_refuses_reaccept(self):
        a = self.ad.accept(*self.args, reviewed=dict(TOOL_SHA))
        e = a['checkout_registry']['G0000aaa1']
        self.assertEqual(set(e), {'tool', 'logic_sha256', 'price_credits', 'journal_id', 'kind'})
        import demand_pilot as dp
        act = dp.load_activation(self.root)
        self.assertIsNotNone(act)
        self.assertTrue(dp.checkout_ready(self.root, act)('G0000aaa1'))
        self.market.catalog = [dict(sku='G0000aaa1', list_price=14500)]
        self.market.inventory = [dict(sku='G0000aaa1', unit='u-7', grade='B', kind='goods', expires_at=None,
                                      cert=cert('G0000aaa1', 'u-7', 'B', 'goods', None, maroo.Wallet.generate()))]
        r = self.call(ISSUER, PERM_ISS, dict(task_id='t1', data=dict(sku='G0000aaa1', qty=1)))
        self.assertEqual(mk.jwt_payload(r['data']['checkout_jwt'], self.keys['shop'].address)['price'], 3000)
        with self.assertRaises(SystemExit):
            self.ad.accept(*self.args, reviewed=dict(TOOL_SHA))         # never re-accept / re-init journal

    def test_accept_refusals_write_nothing(self):
        for entries, reviewed in ((['G02f9f99c:food:7500'], TOOL_SHA), (['G0000aaa1:goods:0'], TOOL_SHA),
                                  (['G0000aaa1:goods:3000'] * 2, TOOL_SHA), (['a:b:c'], TOOL_SHA),
                                  (['G0000aaa1:goods:3000'], {SUPPLIER: TOOL_SHA[SUPPLIER], ISSUER: '0' * 64}),
                                  ([f'G0000aaa{i}:goods:1' for i in range(1, 5)], TOOL_SHA)):
            with self.subTest(entries=entries), self.assertRaises(SystemExit):
                self.ad.accept(*self.args[:3], entries, *self.args[4:], reviewed=dict(reviewed))
        self.assertFalse((self.root/'demand_checkout_records').exists())
        self.assertFalse((self.root/'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json').exists())


if __name__ == '__main__':
    unittest.main()

"""Independent test of the market-forged kimchi_customer_checkout (tools/ source, executed unchanged) consuming
the shared price_reader over a proposal made by the real snapshot pipeline. Ephemeral eth_account key signs;
market HTTP is served from fixtures inside this test process only; temp cwd; no live effects."""
import base64
import importlib.util
import json
import os
import shutil
import sys
import unittest

import httpx
from eth_account import Account
from eth_account.messages import encode_defunct

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import test_price_consumers as C      # noqa: E402
import price_snapshot as ps           # noqa: E402

TOOL = os.path.join(ROOT, 'tools', 'kimchi_customer_checkout', 'logic.py')
V9 = 'evaluation/price-and-demand-claude/frozen-checkout-v9.py'
UNIT = 'u-e5500db82f4b'


class Kit:
    testing, market, name, shop_url = False, 'https://market.test', 'kimchyoungman', 'https://shop.test'

    def __init__(self):
        self.acct, self.signed = Account.create(), []

    def token(self, role):
        return 'tok'

    def sign_jwt(self, payload, role):
        self.signed.append(payload)
        body = json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()
        sig = self.acct.sign_message(encode_defunct(body)).signature.hex()
        return base64.urlsafe_b64encode(body).decode() + '.' + sig


class Checkout(C.Consumers):
    def setUp(self):
        super().setUp()
        os.makedirs(os.path.join(self.root, os.path.dirname(V9)), exist_ok=True)
        for f in (V9, 'price_reader.py'):
            shutil.copy(os.path.join(ROOT, f), os.path.join(self.root, f))
        with open(os.path.join(self.root, 'kimchi_price_policy.json'), 'w', encoding='utf-8') as f:
            json.dump({'schema': 'kimchi-price-policy-v1', 'sku': 'G02f9f99c', 'currency': 'credits', 'price': 7500,
                       'owner_request': 'fixture'}, f)
        self.inv = C.T.inventory()
        self.cwd = os.getcwd()
        os.chdir(self.root)
        self.real_get = httpx.get
        httpx.get = self.get
        spec = importlib.util.spec_from_file_location('forged_kimchi_checkout', TOOL)
        self.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.tool)

    def tearDown(self):
        httpx.get = self.real_get
        os.chdir(self.cwd)
        super().tearDown()

    def get(self, url, **kw):
        class R:
            status_code = 200

            def __init__(s, body):
                s.body = body

            def json(s):
                return json.loads(json.dumps(s.body))
        if url.endswith('/api/inventory'):
            return R(self.inv)
        return R({'items': [{'sku': u['sku'], 'name': u['name'], 'list_price': u['list_price']} for u in self.inv['units']]})

    def buy(self, task, **data):
        kit = Kit()
        out = self.tool.run({'task_id': task, 'data': dict({'sku': 'G02f9f99c', 'qty': 1}, **data)}, kit)
        return out, kit.signed

    def test_staging_signs_legacy_policy_price(self):
        self.good()
        self.activate(accepted=False)
        out, signed = self.buy('t1')
        self.assertEqual(out['state'], 'completed', out)
        self.assertEqual((signed[0]['price'], signed[0]['unit'], signed[0]['claim'], signed[0]['private']),
                         (7500, UNIT, 'C', True))

    def test_active_signs_same_real_proposal_price_then_exact_legacy_retry(self):
        self.good()
        self.activate(accepted=False)
        old, _ = self.buy('legacy', price=7500)
        self.activate()
        retry, signed = self.buy('legacy', price=7500)                 # byte-identical old JWT, no new signature
        self.assertEqual((retry, signed), (old, []))
        out, signed = self.buy('t2')
        self.assertEqual(out['state'], 'rejected')                      # unit already reserved by legacy task
        st = json.load(open('kimchi_checkout_state_v1.json', encoding='utf-8'))
        st['reservations'].clear()
        json.dump(st, open('kimchi_checkout_state_v1.json', 'w', encoding='utf-8'))
        out, signed = self.buy('t3')
        self.assertEqual((out['state'], signed[0]['price']), ('completed', 7300))

    def test_zero_sign_cases(self):
        self.good()
        self.activate()
        self.assertEqual(self.buy('r', price=7500)[1], [])               # reprice mismatch needs fresh consent
        for u in self.inv['units']:
            if u['unit'] == UNIT:
                u['grade'] = 'B'
        self.assertEqual(self.buy('g')[1], [])                         # grade changed since proposal
        for u in self.inv['units']:
            if u['unit'] == UNIT:
                u['grade'] = 'C'
        self.rewrite(lambda r: r['raw_native_output']['prices']['G02f9f99c'].update(price=7400))
        self.assertEqual(self.buy('c')[1], [])                         # corrupt/self-reported proposal
        os.unlink(ps.ACTIVATION)
        self.assertEqual(self.buy('m')[1], [])                         # missing activation: no 7500/20000 revert
        with open(ps.ACTIVATION, 'w') as f:
            f.write('{bad')
        self.assertEqual(self.buy('x')[1], [])

    def test_stale_proposal_zero_sign(self):
        self.good()
        self.activate()
        self.rewrite(lambda r: r.update(generated_at=r['generated_at'] - 4000))
        self.assertEqual(self.buy('s')[1], [])


if __name__ == '__main__':
    unittest.main()


GEN = 'tools/generic_sku_checkout/logic.py'
GEN_V6 = 'tools/.deprecated/generic_sku_checkout@6/logic.py'
TISSUE_UNIT = 'u-dd53f4c44960'


class Generic(Checkout):
    """Market-forged generic_sku_checkout v8 (wrapper of its own archived v6) for the C tissue SKU."""
    def setUp(self):
        super().setUp()
        for f in (GEN, GEN_V6):
            os.makedirs(os.path.dirname(f), exist_ok=True)
            shutil.copy(os.path.join(ROOT, f), f)
        os.makedirs('evaluation/demand-pilot-50-claude', exist_ok=True)
        with open('evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json', 'w') as f:
            json.dump({'accepted': True, 'checkout_registry': {C.TI: {
                'tool': 'generic_sku_checkout', 'logic_sha256': ps.sha_file(GEN), 'price_credits': 20000,
                'journal_id': 'fixture-journal-0001', 'kind': 'goods'}}}, f)
        # Match the actual parent initializer: a new-SKU issuer never creates its own authority journal.
        os.makedirs('demand_checkout_records', exist_ok=True)
        with open('demand_checkout_records/%s.json' % C.TI, 'w') as f:
            json.dump({'schema': 'demand-checkout-journal-v1', 'sku': C.TI,
                       'journal_id': 'fixture-journal-0001', 'reservations': {}}, f)
        spec = importlib.util.spec_from_file_location('forged_generic', os.path.join(ROOT, GEN))
        self.gen = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.gen)

    def sell(self, task, **data):
        kit = Kit()
        out = self.gen.run({'task_id': task, 'data': dict({'sku': C.TI, 'qty': 1}, **data)}, kit)
        return out, kit.signed

    def test_tissue_staging_active_retry_and_zero_sign(self):
        self.good()
        self.activate(accepted=False)
        old, signed = self.sell('legacy-t', price=20000)
        self.assertEqual((old.get('state'), signed[0]['price'], signed[0]['unit'], signed[0]['claim']),
                         ('completed', 20000, TISSUE_UNIT, 'C'), old)
        self.activate()
        self.assertEqual(self.sell('legacy-t', price=20000), (old, []))        # exact legacy JWT retry
        self.assertEqual(self.sell('reprice', price=20000)[1], [])             # stale ask needs fresh consent
        # Fresh unencumbered synthetic fixture, preserving the mandatory journal identity/schema.
        path = 'demand_checkout_records/%s.json' % C.TI
        with open(path) as f:
            st = json.load(f)
        st['reservations'].clear()
        with open(path, 'w') as f:
            json.dump(st, f)
        out, signed = self.sell('t-new')
        self.assertEqual((out.get('state'), signed[0]['price']), ('completed', 9692), out)
        os.unlink(ps.ACTIVATION)
        self.assertEqual(self.sell('t-closed')[1], [])

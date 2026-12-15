"""Producer -> consumer wiring: activate_demand.accept (owned initializer) -> customer_desk.routes/production_desk
(owned receiver) -> ACTUAL generic_sku_checkout@3 via the real SDK Kit -> production signer -> real EIP191 JWT ->
fresh post-sign delivery check. G02 keeps its fixed tool/journal/7500 policy. Fixture root inside the project."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_market_tools import Base, ROOT, HERE, ISSUER, SUPPLIER, PERM_ISS, TOOL_SHA, SHOP, cert, maroo, mk
import customer_desk as cd

SKU = 'G0000aaa1'
G02 = 'G02f9f99c'


class Model:
    def __init__(self, out):
        self.out, self.calls = out, []

    def complete(self, messages, max_tokens=None, timeout=None):
        self.calls.append(json.loads(messages[-1]['content'])['FACTS'])
        return json.dumps(self.out)


class DeskRouteTests(Base):
    def setUp(self):
        super().setUp()
        for f in ('demand_pilot_guard.py', 'demand_pilot.py', 'kimchi_price_policy.json'):
            shutil.copyfile(ROOT/f, self.root/f)
        sys.path.insert(0, str(HERE))
        import activate_demand as ad
        self.activation = ad.accept(self.root, SUPPLIER, ISSUER, [f'{SKU}:goods:3000'], self.init_id,
                                    hashlib.sha256((ROOT/'demand_pilot_guard.py').read_bytes()).hexdigest(),
                                    hashlib.sha256((ROOT/'demand_pilot.py').read_bytes()).hexdigest(),
                                    reviewed=dict(TOOL_SHA))
        self.mkey = maroo.Wallet.generate()
        self.market.catalog = [dict(sku=SKU, name='테스트 상품', list_price=14500, kind='goods'),
                               dict(sku=G02, name='총각김치', list_price=14500, kind='food')]
        self.unit = dict(sku=SKU, unit='u-new', grade='C', kind='goods', expires_at=None,
                         cert=cert(SKU, 'u-new', 'A', 'goods', None, self.mkey))
        exp = int(time.time()) + 86400
        self.g02 = dict(sku=G02, unit='u-g02', grade='C', kind='food', expires_at=exp,
                        cert=cert(G02, 'u-g02', None, 'food', exp, self.mkey))
        self.market.inventory = [self.unit, self.g02]
        self.calls, self.after_call = [], None
        test = self

        class Toolbox:
            ctx = {'tokens': {'shop': 'tok'}, 'market': 'https://market.ourolabs.ai'}
            root = self.root

            def call(self, name, args):
                test.calls.append(name)
                res = test.call(name, PERM_ISS, args)
                if test.after_call:
                    test.after_call()
                return {'ok': True, 'result': res}
        self.toolbox = Toolbox()

    def desk(self, out):
        if hasattr(self.toolbox, '_desk'):
            del self.toolbox._desk                  # production_desk caches per toolbox
        model = Model(out)
        cd._model_factory[:] = [lambda: model]
        self.addCleanup(cd._model_factory.clear)
        return cd.production_desk(self.toolbox, log=lambda *a: None), model

    def offers(self):
        d, m = self.desk({'reply': '안내드립니다.'})
        d.handle({'task_id': 't0', 'text': '재고 있나요?'})
        return {o['sku']: o for o in m.calls[0]}

    def test_routes_from_accepted_registry_and_g02_unchanged(self):
        r, prices = cd.routes(self.root)
        self.assertEqual((r[SKU][0], prices), (ISSUER, {SKU: 3000}))
        self.assertEqual(r[G02][0], 'kimchi_customer_checkout')
        o = self.offers()
        self.assertEqual((o[SKU]['price'], o[SKU]['grade'], o[SKU]['checkout_available'], o[SKU]['remaining_hours']),
                         (3000, 'C', True, None))
        self.assertEqual((o[G02]['price'], o[G02]['checkout_available']), (7500, True))

    def test_genuine_buyer_gets_real_jws_from_generic_tool(self):
        d, _ = self.desk({'reply': '구매 진행합니다.', 'checkout': 'u-new'})
        out = d.handle({'task_id': 'buy-1', 'text': '이걸로 1개 살게요',
                        'data': {'sku': SKU, 'price': 3000, 'qty': 1, 'claim': 'C'}})
        self.assertEqual(out['state'], 'completed', out)
        p = mk.jwt_payload(out['data']['checkout_jwt'], self.keys['shop'].address)
        self.assertEqual((p['item'], p['price'], p['claim'], p['unit'], p['private']), (SKU, 3000, 'C', 'u-new', True))
        self.assertEqual((self.calls, self.signs.count('sign_jwt')), ([ISSUER], 1))
        self.assertFalse(self.offers()[SKU]['checkout_available'])      # now reserved in the generic journal

    def test_nonpurchase_and_unconfirmed_terms_sign_nothing(self):
        for out, data in (({'reply': '이 상품입니다.', 'offer': 'u-new'}, None),
                          ({'reply': '진행', 'checkout': 'u-new'}, {'sku': SKU, 'price': 14500, 'qty': 1, 'claim': 'C'}),
                          ({'reply': '진행', 'checkout': 'u-new'}, {'sku': SKU, 'price': 3000, 'qty': 1, 'claim': 'A'})):
            with self.subTest(out=out, data=data):
                d, _ = self.desk(out)
                self.assertNotEqual(d.handle({'task_id': 'x', 'text': '?', 'data': data})['state'], 'completed')
                if hasattr(self.toolbox, '_desk'):
                    del self.toolbox._desk
        self.assertEqual((self.calls, self.signs), ([], []))

    def test_grade_change_after_sign_holds_delivery(self):
        self.after_call = lambda: self.market.inventory.__setitem__(0, dict(self.unit, grade='D'))
        d, _ = self.desk({'reply': '진행', 'checkout': 'u-new'})
        out = d.handle({'task_id': 'buy-2', 'text': '구매', 'data': {'sku': SKU, 'price': 3000, 'qty': 1, 'claim': 'C'}})
        self.assertEqual((out['state'], out['data'].get('checkout_withheld')), ('input_required', 'grade_changed'))
        self.assertNotIn('checkout_jwt', out['data'])

    def test_no_activation_or_bad_journal_or_hash_drift_means_g02_only(self):
        p = self.root/'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json'
        good = p.read_text(encoding='utf-8')
        jf = self.root/'demand_checkout_records'/f'{SKU}.json'
        jgood = jf.read_text(encoding='utf-8')
        for name, mutate in (('not_accepted', lambda: p.write_text(good.replace('"accepted": true', '"accepted": false'))),
                             ('corrupt_journal', lambda: jf.write_text('{')),
                             ('journal_id', lambda: jf.write_text(jgood.replace('dj_', 'xx_'))),
                             ('issuer_drift', lambda: (self.root/'tools'/ISSUER/'logic.py').write_bytes(b'# changed\n'))):
            with self.subTest(name):
                mutate()
                r, prices = cd.routes(self.root)
                self.assertEqual((set(r), prices), ({G02}, {}))
                o = self.offers()
                if hasattr(self.toolbox, '_desk'):
                    del self.toolbox._desk
                self.assertFalse(o[SKU]['checkout_available'])
                self.assertEqual(o[G02]['price'], 7500)
                p.write_text(good)
                jf.write_text(jgood)
                shutil.copyfile(ROOT/'tools'/ISSUER/'logic.py', self.root/'tools'/ISSUER/'logic.py')


if __name__ == '__main__':
    unittest.main()

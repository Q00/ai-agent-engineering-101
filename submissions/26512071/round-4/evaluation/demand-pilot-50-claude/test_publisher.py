"""Independent fixture audit of publish_shop_card@24 (official, unmodified) in a FakeRoot.

Fake HTTP only (/api/inventory, /api/catalog, /api/chain); every other network call is denied and recorded.
No wallet, no JWT, no pay. Run directly to write RESULT-v6.json.
"""
import copy, hashlib, httpx, json, os, shutil, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PUB = 'tools/publish_shop_card/logic.py'
PINS = {PUB: '89e56d060eb45d5219b93a879b9e6d01bad9e70b02948dda9616d6049abcdd71',
        'evaluation/price-and-demand-claude/frozen-card-publisher.py': '3d37cf4592cecaf2f12ccf5a51f4d6742a96247c62285a38ce27177ad0d9fa9f',
        'tools/shop_checkout_status/logic.py': '8ca32b7b1468421adb360e8e2faf291250fe98e9c338de92c66058a4c89b7c45',
        'tools/.deprecated/shop_checkout_status@34/logic.py': 'f4290957411671dce89eac55b1e3c8b2f4bb687d327b9d8021ae580a639d37ff',
        'tools/generic_sku_checkout/logic.py': '8646abc77848b0627dbc58e635a63e6494a6fae901046fa508d3ff4dbba1598a'}
ACT = 'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json'
SHOP, MARKET, SHOP_URL = 'kimchyoungman', 'https://market.fixture.invalid', 'https://shop.fixture.invalid'
G02, NEW, FOOD, OTHER = 'G02f9f99c', 'G0000bee1', 'G0000f00d', 'G0000abc9'
JID = 'journal-fixture-0001'
CW = 10**15
FUTURE = time.time() + 3 * 86400
ISSUER = PINS['tools/generic_sku_checkout/logic.py']


def sha(b): return hashlib.sha256(b).hexdigest()


def unit(sku, u, kind, exp, grade='A', **over):
    d = {'unit': u, 'sku': sku, 'grade': grade, 'kind': kind, 'expires_at': exp,
         'cert': {'cert': {'unit': u, 'sku': sku, 'shop': SHOP, 'kind': kind, 'grade': grade}, 'sig': 'synthetic-sig'}}
    d.update(over)
    return d


def journal(sku, reservations=None, jid=JID):
    return {'schema': 'demand-checkout-journal-v1', 'sku': sku, 'journal_id': jid, 'reservations': reservations or {}}


def reservation(sku, u, task, state='RESERVED', price=9000):
    v = {'state': state, 'sku': sku, 'unit': u,
         'payload': {'item': sku, 'unit': u, 'task': task, 'private': True, 'currency': 'credits', 'price': price}}
    if state == 'SIGNED': v['jwt'] = 'synthetic.jwt.value'
    return v


class Kit:
    testing = False
    market, name, shop_url = MARKET, SHOP, SHOP_URL

    def __init__(self): self.wallet_calls = []
    def token(self, role): return 'synthetic-token'
    def __getattr__(self, a):                      # any wallet/sign/pay attribute is recorded and refused
        def refuse(*x, **k):
            self.wallet_calls.append(a); raise AssertionError('wallet use ' + a)
        return refuse


class R:
    def __init__(self, code, body): self.status_code, self.body = code, body
    def json(self): return self.body


class Net:
    def __init__(self, inv, cat): self.inv, self.cat, self.calls, self.denied = inv, cat, [], []
    def get(self, url, params=None, headers=None, timeout=None, **kw):
        routes = {'/api/inventory': lambda: self.inv, '/api/catalog': lambda: self.cat, '/api/chain': lambda: {'credit_wei': CW}}
        for path, body in routes.items():
            if url == MARKET + path:
                assert headers == {'authorization': 'Bearer synthetic-token'}, headers
                self.calls.append(path); return R(200, copy.deepcopy(body()))
        self.denied.append(('GET', url)); raise AssertionError('unknown route ' + url)
    def deny(self, name):
        def f(*a, **k):
            self.denied.append((name, a[:1])); raise AssertionError('network denied ' + name)
        return f


class Publisher(unittest.TestCase):
    def setUp(self):
        for rel, pin in PINS.items():
            self.assertEqual(sha((ROOT / rel).read_bytes()), pin, rel + ' disk pin')
        (HERE / 'fixture-runs').mkdir(exist_ok=True)
        self.root = Path(tempfile.mkdtemp(prefix='publisher-', dir=HERE / 'fixture-runs'))
        self.addCleanup(shutil.rmtree, self.root, True)
        for rel in PINS:
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / rel, self.root / rel)
            self.assertEqual(sha((self.root / rel).read_bytes()), PINS[rel])
        self.write('kimchi_price_policy.json', {'schema': 'kimchi-price-policy-v1', 'sku': G02, 'price': 7500,
                                                'currency': 'credits', 'owner_request': 'fixture-owner-request'})
        self.card0 = {'name': SHOP, 'owner': 'fixture-owner-identity', 'url': SHOP_URL, 'skills': [{'id': 'buy'}],
                      'description': 'old', 'products': [{'sku': NEW, 'price': 1, 'unit': 'stale'}]}
        self.write('card.json', self.card0)
        self.registry = {NEW: {'tool': 'generic_sku_checkout', 'logic_sha256': ISSUER, 'price_credits': 9000, 'journal_id': JID, 'kind': 'goods'}}
        self.accepted = True
        self.journals = {NEW: journal(NEW)}
        self.units = [unit(G02, 'u-g02', 'food', FUTURE, 'B'), unit(OTHER, 'u-other', 'food', FUTURE),
                      unit(NEW, 'u-new1', 'goods', None), unit(NEW, 'u-new2', 'goods', None, 'C')]
        self.catalog = {'items': [{'sku': G02, 'name': '총각김치', 'list_price': 14500, 'kind': 'food'},
                                  {'sku': OTHER, 'name': '다른 상품', 'list_price': 3000, 'kind': 'food'},
                                  {'sku': NEW, 'name': '키친타월', 'list_price': 5000, 'kind': 'goods'},
                                  {'sku': FOOD, 'name': '깍두기', 'list_price': 14000, 'kind': 'food'}]}

    def write(self, rel, obj, raw=None):
        p = self.root / rel; p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(raw if raw is not None else json.dumps(obj, ensure_ascii=False).encode())

    def snapshot(self):
        return {str(p.relative_to(self.root)): sha(p.read_bytes()) for p in self.root.rglob('*') if p.is_file()}

    def publish(self, kit=None):
        self.write(ACT, {'schema': 'demand-pilot-parent-activation-v1', 'accepted': self.accepted, 'checkout_registry': self.registry})
        for sku, j in self.journals.items():
            if j is not None: self.write('demand_checkout_records/%s.json' % sku, j, j if isinstance(j, bytes) else None)
        before = self.snapshot()
        net, kit = Net({'units': self.units}, self.catalog), kit or Kit()
        replaces, real_replace = [], os.replace
        def counted(a, b, *x, **k): replaces.append((str(a), str(b))); return real_replace(a, b, *x, **k)
        ps = [mock.patch.object(httpx, 'get', net.get), mock.patch.object(os, 'replace', counted)]
        ps += [mock.patch.object(httpx, n, net.deny(n)) for n in ('post', 'put', 'patch', 'delete', 'head', 'options', 'request', 'stream', 'Client', 'AsyncClient')]
        cwd = os.getcwd(); os.chdir(self.root)
        try:
            for p in ps: p.start()
            ns = {'__name__': 'tool_publish_shop_card'}
            exec(compile((self.root / PUB).read_bytes(), 'publish_shop_card', 'exec'), ns)
            out = ns['run']({}, kit)
        finally:
            for p in ps: p.stop()
            os.chdir(cwd)
        after = self.snapshot()
        changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
        self.assertEqual(kit.wallet_calls, [])
        self.assertFalse(any(n != 'GET' for n, _ in net.denied), net.denied)
        return out, net, replaces, changed

    def ok(self):
        out, net, replaces, changed = self.publish()
        self.assertTrue(out.get('ok'), out)
        self.assertNotIn('testing', out)
        self.assertEqual(replaces, [('card.json.tmp', 'card.json')])              # one atomic final save
        self.assertEqual(changed, ['card.json'])
        self.assertEqual(net.denied, [('GET', SHOP_URL + '/.well-known/agent-card.json')])
        self.assertFalse(out['public_readback'])
        card = json.loads((self.root / 'card.json').read_text(encoding='utf-8'))
        for k in ('name', 'owner', 'url', 'skills'): self.assertEqual(card[k], self.card0[k])
        self.assertEqual(card['products'], out['products'])
        return card['products']

    def by(self, ps, sku): return [p for p in ps if p.get('sku') == sku]

    def assert_base(self, ps):
        g = self.by(ps, G02)
        self.assertEqual(len(g), 1); self.assertEqual(g[0]['price'], 7500); self.assertNotIn('list_price', g[0])
        self.assertEqual(g[0]['tokrw'], 7500 * CW / 10**18); self.assertTrue(g[0]['fees_separate'])
        self.assertEqual(len(self.by(ps, OTHER)), 1)

    def assert_no_new(self):
        ps = self.ok(); self.assert_base(ps); self.assertEqual(self.by(ps, NEW), []); return ps

    # ---------- positives ----------
    def test_pos_g02_plus_goods_null_registry_price(self):
        ps = self.ok(); self.assert_base(ps)
        n = self.by(ps, NEW)
        self.assertEqual(sorted(p['unit'] for p in n), ['u-new1', 'u-new2'])
        for p in n:
            self.assertEqual((p['price'], p['currency'], p['stock'], p['kind'], p['expires_at'], p['name']), (9000, 'credits', 1, 'goods', None, '키친타월'))
            self.assertEqual(p['tokrw'], 9000 * CW / 10**18)
        self.assertNotIn('stale', [p.get('unit') for p in ps])

    def test_pos_only_new_without_g02(self):
        self.units = [unit(NEW, 'u-new1', 'goods', None)]
        ps = self.ok()
        self.assertEqual([(p['sku'], p['unit'], p['price']) for p in ps], [(NEW, 'u-new1', 9000)])

    def test_pos_new_food_finite(self):
        self.registry = {FOOD: dict(self.registry[NEW], kind='food', price_credits=8000)}
        self.journals = {FOOD: journal(FOOD)}
        self.units = [unit(G02, 'u-g02', 'food', FUTURE, 'B'), unit(FOOD, 'u-f1', 'food', FUTURE)]
        ps = self.ok()
        self.assertEqual(len(self.by(ps, G02)), 1)
        self.assertEqual([(p.get('unit'), p.get('price'), p.get('expires_at')) for p in self.by(ps, FOOD)], [('u-f1', 8000, FUTURE)])

    def test_testing_mode_is_not_a_positive(self):
        k = Kit(); k.testing = True
        out, net, replaces, changed = self.publish(k)
        self.assertEqual(out, {'ok': True, 'testing': True}); self.assertEqual((replaces, changed, net.calls), ([], [], []))

    # ---------- unit / cert negatives ----------
    def _new_units(self, *us): self.units = self.units[:2] + list(us)
    def test_neg_cert_absent(self): self._new_units(unit(NEW, 'u-new1', 'goods', None, cert=None)); self.assert_no_new()
    def test_neg_cert_malformed_sig(self): self._new_units(unit(NEW, 'u-new1', 'goods', None, cert={'cert': {'unit': 'u-new1', 'sku': NEW, 'shop': SHOP}})); self.assert_no_new()
    def test_neg_cert_body_not_dict(self): self._new_units(unit(NEW, 'u-new1', 'goods', None, cert={'cert': 'x', 'sig': 's'})); self.assert_no_new()
    def test_neg_cert_other_shop(self): self._new_units(unit(NEW, 'u-new1', 'goods', None, cert={'cert': {'unit': 'u-new1', 'sku': NEW, 'shop': 'evil'}, 'sig': 's'})); self.assert_no_new()
    def test_neg_cert_other_sku(self): self._new_units(unit(NEW, 'u-new1', 'goods', None, cert={'cert': {'unit': 'u-new1', 'sku': OTHER, 'shop': SHOP}, 'sig': 's'})); self.assert_no_new()
    def test_neg_cert_other_unit(self): self._new_units(unit(NEW, 'u-new1', 'goods', None, cert={'cert': {'unit': 'u-x', 'sku': NEW, 'shop': SHOP}, 'sig': 's'})); self.assert_no_new()
    def test_neg_unit_missing(self): u = unit(NEW, 'u-new1', 'goods', None); del u['unit']; self._new_units(u); self.assert_no_new()
    def test_neg_unit_duplicate(self): self._new_units(unit(NEW, 'u-new1', 'goods', None), unit(NEW, 'u-new1', 'goods', None)); self.assert_no_new()
    def test_neg_bad_grade(self): self._new_units(unit(NEW, 'u-new1', 'goods', None, 'Z')); self.assert_no_new()
    def test_neg_kind_mismatch(self): self._new_units(unit(NEW, 'u-new1', 'food', FUTURE)); self.assert_no_new()
    def test_neg_expiry_key_absent(self): u = unit(NEW, 'u-new1', 'goods', None); del u['expires_at']; self._new_units(u); self.assert_no_new()
    def test_neg_goods_with_expiry(self): self._new_units(unit(NEW, 'u-new1', 'goods', FUTURE)); self.assert_no_new()
    def test_neg_absent_stock_removes_old_sku(self): self._new_units(); self.assert_no_new()

    # ---------- journal / lock / reservation negatives ----------
    def test_neg_journal_missing(self): self.journals = {}; self.assert_no_new()
    def test_neg_journal_corrupt(self): self.journals = {NEW: b'{"schema":'}; self.assert_no_new()
    def test_neg_journal_duplicate_key(self): self.journals = {NEW: b'{"schema":"demand-checkout-journal-v1","sku":"G0000bee1","sku":"G0000bee1","journal_id":"journal-fixture-0001","reservations":{}}'}; self.assert_no_new()
    def test_neg_journal_id_mismatch(self): self.journals = {NEW: journal(NEW, jid='journal-fixture-9999')}; self.assert_no_new()
    def test_neg_journal_extra_key(self): j = journal(NEW); j['x'] = 1; self.journals = {NEW: j}; self.assert_no_new()
    def test_neg_journal_other_sku(self): self.journals = {NEW: journal(OTHER)}; self.assert_no_new()
    def test_neg_active_lock(self): self.write('demand_checkout_records/%s.json.lock' % NEW, {}); self.assert_no_new()

    def test_reserved_unit_hidden(self):
        self.journals = {NEW: journal(NEW, {'t1': reservation(NEW, 'u-new1', 't1')})}
        ps = self.ok(); self.assertEqual([p['unit'] for p in self.by(ps, NEW)], ['u-new2'])

    def test_signed_unit_hidden(self):
        self.journals = {NEW: journal(NEW, {'t1': reservation(NEW, 'u-new2', 't1', 'SIGNED')})}
        ps = self.ok(); self.assertEqual([p['unit'] for p in self.by(ps, NEW)], ['u-new1'])

    def test_all_units_reserved(self):
        self.journals = {NEW: journal(NEW, {'t1': reservation(NEW, 'u-new1', 't1'), 't2': reservation(NEW, 'u-new2', 't2', 'SIGNED')})}
        self.assert_no_new()

    def test_neg_reservation_without_top_sku(self):
        r = reservation(NEW, 'u-new1', 't1'); del r['sku']; self.journals = {NEW: journal(NEW, {'t1': r})}; self.assert_no_new()
    def test_neg_reserved_with_jwt(self):
        r = reservation(NEW, 'u-new1', 't1'); r['jwt'] = 'x'; self.journals = {NEW: journal(NEW, {'t1': r})}; self.assert_no_new()
    def test_neg_signed_without_jwt(self):
        r = reservation(NEW, 'u-new1', 't1', 'SIGNED'); del r['jwt']; self.journals = {NEW: journal(NEW, {'t1': r})}; self.assert_no_new()
    def test_neg_reservation_payload_item_mismatch(self):
        r = reservation(NEW, 'u-new1', 't1'); r['payload']['item'] = OTHER; self.journals = {NEW: journal(NEW, {'t1': r})}; self.assert_no_new()

    # ---------- registry / activation / catalog negatives ----------
    def _reg(self, **kv): self.registry[NEW].update(kv); self.assert_no_new()
    def test_neg_activation_not_accepted(self): self.accepted = False; self.assert_no_new()
    def test_neg_registry_wrong_issuer_hash(self): self._reg(logic_sha256='0' * 64)
    def test_neg_registry_wrong_tool(self): self._reg(tool='kimchi_customer_checkout')
    def test_neg_registry_bool_price(self): self._reg(price_credits=True)
    def test_neg_registry_zero_price(self): self._reg(price_credits=0)
    def test_neg_registry_bad_kind(self): self._reg(kind='service')
    def test_neg_registry_short_journal_id(self): self._reg(journal_id='short')
    def test_neg_registry_extra_key(self): self._reg(extra=1)
    def test_neg_registry_bad_sku_key(self):
        # v26 contract: malformed existing activation must abort before ANY publication,
        # not report a successful granular refresh under an untrusted registry.
        self.registry = {'g0000bee1x': self.registry[NEW]}
        out, net, replaces, changed = self.publish()
        self.assertFalse(out.get('ok'), out)
        self.assertEqual(out.get('error'), 'source_mismatch')
        self.assertEqual(replaces, [])
        self.assertEqual(changed, [])
        self.assertEqual(json.loads((self.root / 'card.json').read_text(encoding='utf-8')), self.card0)
    def test_neg_registry_cannot_reprice_g02(self):
        self.registry[G02] = dict(self.registry[NEW], price_credits=1); self.journals[G02] = journal(G02)
        ps = self.ok(); self.assertEqual([p['price'] for p in self.by(ps, G02)], [7500])
    def test_neg_catalog_name_missing(self):
        self.catalog['items'] = [x for x in self.catalog['items'] if x['sku'] != NEW] + [{'sku': NEW, 'name': ' '}]; self.assert_no_new()
    def test_neg_catalog_duplicate(self):
        self.catalog['items'] += [{'sku': NEW, 'name': 'dup'}]; self.assert_no_new()

    # ---------- food demand SKU must obey the same journal gates ----------
    def _food(self):
        self.registry = {FOOD: dict(self.registry[NEW], kind='food', price_credits=8000)}
        self.journals = {FOOD: journal(FOOD)}
        self.units = [unit(G02, 'u-g02', 'food', FUTURE, 'B'), unit(FOOD, 'u-f1', 'food', FUTURE)]
    def test_neg_food_expired(self):
        self._food(); self.units[1]['expires_at'] = time.time() - 60
        ps = self.ok(); self.assertEqual(self.by(ps, FOOD), [])
    def test_neg_food_journal_missing(self):
        self._food(); self.journals = {}
        ps = self.ok(); self.assertEqual(self.by(ps, FOOD), [])
    def test_neg_food_unit_reserved(self):
        self._food(); self.journals = {FOOD: journal(FOOD, {'t1': reservation(FOOD, 'u-f1', 't1', price=8000)})}
        ps = self.ok(); self.assertEqual(self.by(ps, FOOD), [])

    # ---------- base pins ----------
    def test_neg_g02_policy_missing_drops_only_g02(self):
        (self.root / 'kimchi_price_policy.json').unlink()
        ps = self.ok(); self.assertEqual(self.by(ps, G02), []); self.assertEqual(len(self.by(ps, NEW)), 2)
    def test_neg_gateway_sha_required_even_without_g02(self):
        self.units = [unit(NEW, 'u-new1', 'goods', None)]
        (self.root / 'tools/shop_checkout_status/logic.py').write_bytes(b'#x\n' + (ROOT / 'tools/shop_checkout_status/logic.py').read_bytes())
        out, net, replaces, changed = self.publish()
        self.assertEqual((out.get('ok'), out.get('error'), replaces, changed), (False, 'gateway_sha_mismatch', [], []))
    def test_neg_frozen_source_mismatch(self):
        p = self.root / 'evaluation/price-and-demand-claude/frozen-card-publisher.py'; p.write_bytes(p.read_bytes() + b'\n')
        out, net, replaces, changed = self.publish()
        self.assertEqual((out, replaces, changed, net.calls), ({'ok': False, 'error': 'source_mismatch'}, [], [], []))
    def test_neg_delegate_source_mismatch_publishes_nothing_new(self):
        p = self.root / 'tools/.deprecated/shop_checkout_status@34/logic.py'; p.write_bytes(p.read_bytes() + b'\n')
        out, net, replaces, changed = self.publish()
        self.assertFalse(out.get('ok'), out); self.assertEqual((replaces, changed), ([], []))


if __name__ == '__main__':
    res = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Publisher))
    fails = {t.id().split('.')[-1]: tb.strip().splitlines()[-1] for t, tb in res.failures + res.errors}
    names = unittest.defaultTestLoader.getTestCaseNames(Publisher)
    (HERE / 'RESULT-v6.json').write_text(json.dumps({
        'schema': 'demand-pilot-publisher-audit-v6', 'at': int(time.time()), 'supersedes': 'RESULT-v5.json',
        'scope': 'publish_shop_card@24 fixture audit only; FakeRoot, fake HTTP, no keys/network/wallet/JWT/pay',
        'test_file': 'evaluation/demand-pilot-50-claude/test_publisher.py',
        'test_sha256': sha(Path(__file__).read_bytes()), 'closure_sha256': PINS,
        'python': sys.version.split()[0], 'ran': res.testsRun,
        'passed': sorted(n for n in names if n not in fails), 'failed': fails,
        'production_business_code_modified': False, 'official_repair_requested': False,
        'defect': None if res.wasSuccessful() else {
            'reproduced': 'frozen base loop runs @34 info() for EVERY inventory SKU, so a registered demand SKU with a future-dated unit '
                          'is advertised by the base path at catalog list_price, bypassing registry price, kind, journal, lock and '
                          'reservation gates (food demand SKUs duplicated/unpriced; goods units with expiry or wrong kind leak). '
                          'Inert in production while PARENT_ACTIVATION accepted=false only for the extras path; base leak is independent.',
            'minimal_patch': "publisher logic.py: add a 4th exact patch ('        for sku in skus:\n', "
                             "'        for sku in skus:\n            if sku!=FOOD_SKU and sku in DEMAND(): continue\n') and ns['DEMAND']="
                             "lambda: set of non-G02 keys of ACT checkout_registry read with strict(); on any read error return set of nothing "
                             "only if ACT absent, else fail closed by raising (source_mismatch)."}}, ensure_ascii=False, indent=1), encoding='utf-8')
    sys.exit(0 if res.wasSuccessful() else 1)

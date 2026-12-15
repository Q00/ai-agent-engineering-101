"""Independent owner tests: price policy 7500 through the owned desk and the agent-forged checkout@10.

Runs the INSTALLED tools/kimchi_customer_checkout/logic.py in a temp cwd holding only its declared
dependency closure (policy + frozen v9), with a fake market and an ephemeral EIP191 signer. No live state,
no network, no real key."""
import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import customer_desk as cd

from eth_account import Account
from eth_account.messages import encode_defunct

TOOL = ROOT / 'tools/kimchi_customer_checkout/logic.py'
FROZEN = 'evaluation/price-and-demand-claude/frozen-checkout-v9.py'
POLICY = json.loads((ROOT / 'kimchi_price_policy.json').read_text(encoding='utf-8'))
NOW = 1795600000
CERT = {'cert': {'unit': 'u-fix', 'sku': 'G02f9f99c', 'shop': 'kimchyoungman', 'grade': None}, 'sig': '0xabc'}
UNIT = {'unit': 'u-fix', 'sku': 'G02f9f99c', 'kind': 'food', 'grade': 'C', 'expires_at': NOW + 86400, 'cert': CERT}
CATALOG = [{'sku': 'G02f9f99c', 'name': '한상궁김치 총각김치 2kg', 'list_price': 14500},
           {'sku': 'G0026722f', 'name': '키친타올 걸이 홀더', 'list_price': 4500}]


def b64(o):
    return base64.urlsafe_b64encode(json.dumps(o, separators=(',', ':')).encode()).rstrip(b'=').decode()


class Resp:
    def __init__(self, body):
        self.status_code, self.body = 200, body

    def json(self):
        return json.loads(json.dumps(self.body))


def fake_httpx():
    m = types.SimpleNamespace(calls=[])

    def get(url, **kw):
        m.calls.append(url)
        return Resp({'units': [UNIT]} if url.endswith('/api/inventory') else {'items': CATALOG})
    m.get = get
    return m


class Kit:
    testing = False
    market, name, shop_url = 'http://fake-market', 'kimchyoungman', 'https://fake-shop'

    def __init__(self):
        self.acct, self.signed = Account.create(), 0

    def token(self, role):
        return 'fake-' + role

    def sign_jwt(self, payload, role):
        self.signed += 1
        msg = b64({'alg': 'EIP191', 'typ': 'JWT'}) + '.' + b64(payload)
        return msg + '.' + self.acct.sign_message(encode_defunct(text=msg)).signature.hex()


def load_tool():
    ns = {}
    exec(compile(TOOL.read_text(encoding='utf-8'), str(TOOL), 'exec'), ns)
    ns['httpx'] = fake_httpx()
    return ns


class Sandbox(unittest.TestCase):
    def setUp(self):
        self.old = os.getcwd()
        self.d = tempfile.mkdtemp()
        (Path(self.d) / FROZEN).parent.mkdir(parents=True)
        shutil.copy(ROOT / FROZEN, Path(self.d) / FROZEN)
        shutil.copy(ROOT / 'kimchi_price_policy.json', Path(self.d) / 'kimchi_price_policy.json')
        os.chdir(self.d)
        self.ns, self.kit = load_tool(), Kit()

    def tearDown(self):
        os.chdir(self.old)
        shutil.rmtree(self.d, ignore_errors=True)

    def call(self, task, **data):
        return self.ns['run']({'task_id': task, 'data': dict({'sku': 'G02f9f99c', 'qty': 1}, **data)}, self.kit)

    def state(self):
        p = Path('kimchi_checkout_state_v1.json')
        return p.read_bytes() if p.exists() else None


class CheckoutV10(Sandbox):
    def test_new_checkout_signs_policy_7500_private_current_grade(self):
        r = self.call('t1', price=7500, claim='C', grade='C')
        jwt = r['data']['checkout_jwt']
        q = cd.jwt_payload(jwt)
        self.assertEqual((q['price'], q['private'], q['claim'], q['warranty_hours'], q['cert'], q['currency']),
                         (7500, True, 'C', 0, CERT, 'credits'))
        head, body, sig = jwt.split('.')
        self.assertEqual(Account.recover_message(encode_defunct(text=head + '.' + body), signature=sig),
                         self.kit.acct.address)
        o = {'unit': 'u-fix', 'sku': 'G02f9f99c', 'price': 7500, 'grade': 'C'}
        rec = json.loads(self.state())['reservations']['t1']
        self.assertIsNone(cd.verify_issued(jwt, o, rec, UNIT, NOW))

    def test_retry_exact_and_restart_one_signature(self):
        a = self.call('t1', price=7500)['data']['checkout_jwt']
        self.ns = load_tool()                       # fresh module = restart
        b = self.call('t1', price=7500)['data']['checkout_jwt']
        self.assertEqual((a, self.kit.signed), (b, 1))
        self.assertEqual(self.call('t2', price=7500)['reason'], 'unit_reserved')

    def test_old_catalog_price_offered_is_zero_authority(self):
        self.assertEqual(self.call('t1', price=14500)['reason'], 'price_mismatch')
        self.assertEqual((self.state(), self.kit.signed), (None, 0))

    def test_claim_mismatch_zero_authority(self):
        self.assertEqual(self.call('t1', price=7500, claim='A')['reason'], 'claim_mismatch')
        self.assertEqual((self.state(), self.kit.signed), (None, 0))

    def test_missing_or_corrupt_policy_never_falls_back_to_catalog(self):
        bad = [None, '{not json', dict(POLICY, price=True), dict(POLICY, price='7500'), dict(POLICY, price=0),
               dict(POLICY, sku='G0026722f'), dict(POLICY, schema='x'), dict(POLICY, owner_request='')]
        for b in bad:
            p = Path('kimchi_price_policy.json')
            if b is None:
                p.unlink(missing_ok=True)
            else:
                p.write_text(b if isinstance(b, str) else json.dumps(b), encoding='utf-8')
            for data in ({}, {'price': 14500}):
                r = self.call('t-bad', **data)
                self.assertEqual(r['state'], 'rejected', (b, data))
        self.assertEqual((self.state(), self.kit.signed), (None, 0))

    def test_frozen_source_tamper_and_testing_kit_hold(self):
        Path(FROZEN).write_bytes(Path(FROZEN).read_bytes() + b'\n#x')
        self.assertEqual(self.call('t1', price=7500)['reason'], 'source_mismatch')
        k = Kit()
        k.testing = True
        self.assertEqual(self.ns['run']({'task_id': 't', 'data': {}}, k)['reason'], 'testing_not_allowed')
        self.assertEqual(self.kit.signed + k.signed, 0)

    def test_legacy_signed_14500_kept_byte_identical_and_encumbered(self):
        legacy = Kit().sign_jwt({'item': 'G02f9f99c', 'unit': 'u-fix', 'price': 14500, 'claim': 'C', 'cert': CERT,
                                 'currency': 'credits', 'warranty_hours': 0, 'task': 'old'}, 'shop')
        st = {'schema': 'kimchi-checkout-v1', 'reservations': {'old': {
            'state': 'SIGNED', 'unit': 'u-fix', 'sku': 'G02f9f99c', 'jwt': legacy, 'payload': cd.jwt_payload(legacy)}}}
        Path('kimchi_checkout_state_v1.json').write_text(json.dumps(st), encoding='utf-8')
        before = self.state()
        self.assertEqual(self.call('old')['data']['checkout_jwt'], legacy)          # v9 public retry: same bytes
        self.assertEqual(self.call('old', price=14500)['reason'], 'price_mismatch')
        self.assertEqual(self.call('new', price=7500)['reason'], 'unit_reserved')
        self.assertEqual((self.state(), self.kit.signed), (before, 0))
        o = {'unit': 'u-fix', 'sku': 'G02f9f99c', 'price': 7500, 'grade': 'C'}     # desk never delivers it as 7500
        self.assertEqual(cd.verify_issued(legacy, o, st['reservations']['old'], UNIT, NOW), 'terms_mismatch')

    def test_cross_process_one_signature(self):
        script = Path('race.py')
        script.write_text(
            'import sys,json\nsys.path.insert(0,%r)\nimport test_price_policy as t\nns=t.load_tool()\n'
            'r=ns["run"]({"task_id":sys.argv[1],"data":{"sku":"G02f9f99c","qty":1,"price":7500}},t.Kit())\n'
            'print(json.dumps(r.get("reason") or "signed"))\n' % str(Path(__file__).resolve().parent), encoding='utf-8')
        ps = [subprocess.Popen([sys.executable, str(script), 'race%d' % i], stdout=subprocess.PIPE, text=True)
              for i in range(3)]
        out = sorted(json.loads(p.communicate(timeout=120)[0].strip().splitlines()[-1]) for p in ps)
        self.assertEqual(out.count('signed'), 1, out)
        self.assertEqual(len(json.loads(self.state())['reservations']), 1)


class DeskPolicy(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_live_policy_is_strict_7500(self):
        self.assertEqual(cd.load_price_policy(ROOT), {'G02f9f99c': 7500})

    def test_missing_corrupt_policy_fail_closed(self):
        with self.assertRaises(RuntimeError):
            cd.load_price_policy(self.d)
        for b in ('{', json.dumps(dict(POLICY, price=True)), json.dumps(dict(POLICY, price=7500.0)),
                  json.dumps(dict(POLICY, sku='G0026722f')), json.dumps(dict(POLICY, owner_request=None))):
            (self.d / cd.PRICE_POLICY).write_text(b, encoding='utf-8')
            with self.assertRaises(RuntimeError):
                cd.load_price_policy(self.d)

    def test_snapshot_policy_vs_legacy_fixture_pricing(self):
        inv = {'units': [UNIT]}
        self.assertEqual(cd.snapshot(inv, CATALOG, set(), NOW, {'G02f9f99c': 7500})[0]['price'], 7500)
        self.assertEqual(cd.snapshot(inv, CATALOG, set(), NOW)[0]['price'], 14500)   # isolated legacy fixtures
        self.assertEqual(cd.snapshot(inv, CATALOG, set(), NOW, {}), [])               # no policy price -> no offer

    def test_old_14500_quote_needs_fresh_confirmation(self):
        o = cd.snapshot({'units': [UNIT]}, CATALOG, set(), NOW, {'G02f9f99c': 7500})[0]
        old = [{'you': 'x', 'data': {'offer': {'unit': 'u-fix', 'sku': 'G02f9f99c', 'price': 14500, 'grade': 'C'}}}]
        self.assertFalse(cd.confirmed(o, old, {'sku': 'G02f9f99c', 'price': 14500, 'claim': 'C'}))
        self.assertTrue(cd.confirmed(o, old, {'sku': 'G02f9f99c', 'price': 7500, 'claim': 'C'}))
        self.assertIn('7500 credits', cd.terms_line(o))


if __name__ == '__main__':
    unittest.main()

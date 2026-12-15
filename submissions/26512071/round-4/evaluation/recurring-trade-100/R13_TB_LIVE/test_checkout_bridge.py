"""checkout_bridge tests: copied ROOT subset + fixture owner-batch DB + temp Ed25519 keys + FakeRPC.
The positive end-to-end test executes the ACTUAL tools/generic_sku_checkout/logic.py -> @6 -> frozen v9 sources
(pinned) with a FakeKit whose sign_jwt is a real EdDSA signer; no network, production files hash-checked unchanged."""
import base64
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import checkout_bridge as cb

ROOT = cb.ROOT
SKU = 'Gabc12345'
SHOP = 'kimchyoungman'
NAME = '테스트 상품 (fixture)'
COPY = list(cb.PINS) + [cb.BOUNDS_REL, cb.CHECKOUT_ACTIVATION_REL, cb.SNAPSHOT_ACTIVATION_REL,
                        'adaptive_price_proposal.json', 'price_snapshot_child.py',
                        'demand_checkout_records/Ge7c7a1f6.json', 'demand_checkout_records/Gee21123c.json',
                        'demand_checkout_records/Gfb75cab6.json']
CAPTURE = ROOT / 'evaluation/demand-pilot-50-claude/FINAL-AUTH-INVENTORY-READ-response.json'


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b'=').decode()


def prod_hashes():
    return {r: hashlib.sha256((ROOT / r).read_bytes()).hexdigest() for r in COPY}


PROD_BEFORE = prod_hashes()


class FakeKit:
    testing = False
    market = 'http://fake-market'
    name = SHOP
    shop_url = 'http://fake-shop'

    def __init__(self, key):
        self.key = key

    def token(self, ident):
        return 'fixture-token'

    def sign_jwt(self, payload, ident):
        h = b64u(json.dumps({'alg': 'EdDSA', 'typ': 'JWT'}).encode())
        p = b64u(json.dumps(payload, sort_keys=True).encode())
        return f'{h}.{p}.' + b64u(self.key.sign(f'{h}.{p}'.encode()))


class FakeResp:
    def __init__(self, obj):
        self.status_code, self._o = 200, obj

    def json(self):
        return self._o


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='cbridge-'))
        for r in COPY:
            (self.tmp / r).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / r, self.tmp / r)
        self.market_key = Ed25519PrivateKey.generate()
        self.shop_key = Ed25519PrivateKey.generate()
        self.now = time.time()
        self.db = self.tmp / 'batch.sqlite3'
        self.make_db()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make_db(self, resale=12000, credits=7000, outcome='confirmed', revoked=False, facts_name=NAME, sku=SKU):
        if self.db.exists():
            self.db.unlink()
        con = sqlite3.connect(self.db)
        con.executescript('''create table batch_amendment(id integer primary key, version text);
            create table batch_revocations(id integer primary key);
            create table batch_decisions(id integer primary key, sku text, decision blob);
            create table batch_units(id integer primary key, decision_id integer, sku text, quote_id text,
              credits text, max_gas_wei text, total_wei text, status text, signed_hash text);
            create table batch_outcomes(intent_id integer primary key, status text, tx_hash text, facts blob);''')
        con.execute('insert into batch_amendment values (1, ?)', (cb.BATCH_SCHEMA_VERSION,))
        if revoked:
            con.execute('insert into batch_revocations values (1)')
        d = {'schema': 'owner-batch-market-decision-v1', 'sku': sku, 'resale_credits': resale,
             'customer_conditions': {'grade': None, 'max_credits': None, 'min_life_s': None}}
        con.execute('insert into batch_decisions values (1, ?, ?)', (sku, cb.canon(d)))
        mg = 1021410000000000000
        con.execute('insert into batch_units values (1, 1, ?, ?, ?, ?, ?, ?, ?)',
                    (sku, 'q-fixture01', str(credits), str(mg), str(credits * cb.CREDIT_WEI + mg), 'signed', '0xab'))
        facts = {'gas_used': 94575, 'effective_gas_price_wei': 9000000000000, 'block_number': 1, 'unit': 'u-fix1'}
        if facts_name is not None:
            facts['name'] = facts_name
        con.execute('insert into batch_outcomes values (1, ?, ?, ?)', (outcome, '0xab', cb.canon(facts)))
        con.commit()
        con.close()

    def unit(self, grade='B', cert_grade=None, kind='goods', expires_at=None, cost=7000, name=NAME, unit='u-fix1'):
        cert = {'unit': unit, 'sku': SKU, 'shop': SHOP, 'kind': kind, 'supplied_at': int(self.now) - 100,
                'expires_at': expires_at, 'grade': grade if cert_grade is None else cert_grade}
        sig = base64.b64encode(self.market_key.sign(cb.canon(cert))).decode()
        # same field set as the captured real unit (FINAL-AUTH-INVENTORY-READ-response.json)
        return {'unit': unit, 'sku': SKU, 'name': name, 'category': 'fixture', 'list_price': 99999, 'kind': kind,
                'cost': cost, 'supplied_at': int(self.now) - 90, 'expires_at': expires_at, 'grade': grade,
                'cert': {'cert': cert, 'sig': sig}}

    def snap(self, *units, fetched_at=None):
        return {'units': list(units), 'fetched_at': self.now if fetched_at is None else fetched_at}

    def verifier(self, cert, sig):
        try:
            self.market_key.public_key().verify(base64.b64decode(sig), cb.canon(cert))
            return True
        except Exception:
            return False

    def inspect(self, snap, **kw):
        kw.setdefault('db_path', self.db)
        kw.setdefault('cert_verifier', self.verifier)
        kw.setdefault('shop', SHOP)
        return cb.inspect_ready(SKU, snap, root=self.tmp, now=self.now, **kw)

    def apply(self, snap, ins, **kw):
        kw.setdefault('db_path', self.db)
        kw.setdefault('cert_verifier', self.verifier)
        kw.setdefault('shop', SHOP)
        return cb.apply_after_confirm(SKU, snap, root=self.tmp, inspected=ins, now=self.now, **kw)


class Positive(Base):
    def test_inspect_then_apply_then_real_generic_checkout_signs(self):
        s = self.snap(self.unit())
        ins = self.inspect(s)
        self.assertTrue(ins['ready'], ins['reason'])
        self.assertFalse(ins['registered'])
        self.assertEqual(ins['plan']['observed']['cert_signature'], 'verified')
        self.assertEqual(ins['plan']['price_register']['entry']['price_credits'], 12000)
        c = ins['plan']['cost_register']['entry']
        self.assertEqual((c['all_in_cost_credits'], c['cost_upper_bound_credits']), (7852, 8022))
        r = self.apply(s, ins)
        self.assertTrue(r['applied'], r)
        self.assertTrue(r['journal_created'])
        self.assertEqual(r['price_reader_mode_after'], 'closed')     # structural bounds pin, reported honestly
        # simulate the PARENT re-pin step in the copy only (staging), then run the real checkout source
        sa = self.tmp / cb.SNAPSHOT_ACTIVATION_REL
        a = json.loads(sa.read_text(encoding='utf-8'))
        a.update(accepted=False, generation_only=True,
                 original_bounds_sha256=hashlib.sha256((self.tmp / cb.BOUNDS_REL).read_bytes()).hexdigest())
        sa.write_text(json.dumps(a), encoding='utf-8')
        inv = {'units': [self.unit()]}
        cat = {'items': [{'sku': SKU, 'list_price': 99999}]}

        def get(url, **kw):
            return FakeResp(inv if url.endswith('/api/inventory') else cat)
        kit = FakeKit(self.shop_key)
        src = (self.tmp / cb.WRAPPER_REL).read_bytes()
        ns = {'__name__': 'wrapper'}
        cwd = os.getcwd()
        os.chdir(self.tmp)
        try:
            exec(compile(src, cb.WRAPPER_REL, 'exec'), ns, ns)
            with mock.patch('httpx.get', side_effect=get):
                out1 = ns['run']({'task_id': 'task-1', 'data': {'sku': SKU}}, kit)
                retry = ns['run']({'task_id': 'task-1', 'data': {'sku': SKU}}, kit)
                other = ns['run']({'task_id': 'task-2', 'data': {'sku': SKU}}, kit)
        finally:
            os.chdir(cwd)
        self.assertEqual(out1.get('state'), 'completed', out1)
        jwt = out1['data']['checkout_jwt']
        h, p, sg = jwt.split('.')
        self.shop_key.public_key().verify(base64.urlsafe_b64decode(sg + '=='), f'{h}.{p}'.encode())
        payload = json.loads(base64.urlsafe_b64decode(p + '=='))
        self.assertEqual((payload['item'], payload['price'], payload['unit'], payload['claim']),
                         (SKU, 12000, 'u-fix1', 'B'))
        self.assertEqual(payload['cert'], inv['units'][0]['cert'])
        self.assertEqual(retry['data']['checkout_jwt'], jwt)                   # retry returns the same signed hold
        self.assertEqual(other, {'state': 'rejected', 'reason': 'unit_reserved'})  # signed hold negative
        # re-apply (retry) is idempotent and never rewrites the signed hold
        j = json.loads((self.tmp / cb.JOURNAL_DIR / f'{SKU}.json').read_text(encoding='utf-8'))
        self.assertEqual(j['reservations']['task-1']['state'], 'SIGNED')
        r2 = self.apply(s, ins)
        self.assertTrue(r2['applied'], r2)
        self.assertFalse(r2['journal_created'])
        j2 = json.loads((self.tmp / cb.JOURNAL_DIR / f'{SKU}.json').read_text(encoding='utf-8'))
        self.assertEqual(j2, j)

    def test_food_unit_with_future_expiry(self):
        x = self.now + 86400
        self.assertTrue(self.inspect(self.snap(self.unit(kind='food', expires_at=x)))['ready'])

    def test_cli_inspect_and_apply_on_copy(self):
        sp = self.tmp / 'snap.json'
        sp.write_text(json.dumps(self.snap(self.unit())), encoding='utf-8')
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
        base = [sys.executable, str(cb.HERE / 'checkout_bridge.py')]
        common = ['--sku', SKU, '--snapshot', str(sp), '--db', str(self.db), '--target-root', str(self.tmp),
                  '--shop', SHOP]
        p = subprocess.run(base + ['inspect'] + common, capture_output=True, env=env)
        self.assertEqual(p.returncode, 0, p.stdout.decode('utf-8', 'replace'))
        ip = self.tmp / 'ins.json'
        ip.write_bytes(p.stdout)
        q = subprocess.run(base + ['apply'] + common + ['--inspected', str(ip)], capture_output=True, env=env)
        self.assertEqual(q.returncode, 0, q.stdout.decode('utf-8', 'replace'))
        self.assertTrue(json.loads(q.stdout)['applied'])


class Negative(Base):
    def reason(self, snap, **kw):
        r = self.inspect(snap, **kw)
        self.assertFalse(r['ready'])
        return r['reason']

    def test_expired_food(self):
        self.assertEqual(self.reason(self.snap(self.unit(kind='food', expires_at=self.now - 1))), 'expired')

    def test_grade_changed_since_cert(self):
        self.assertEqual(self.reason(self.snap(self.unit(grade='C', cert_grade='B'))), 'grade_changed_since_cert')

    def test_grade_changed_between_inspect_and_apply(self):
        ins = self.inspect(self.snap(self.unit(grade='B')))
        r = self.apply(self.snap(self.unit(grade='C')), ins)
        self.assertEqual((r['applied'], r['reason']), (False, 'changed_since_inspect:grade'))
        self.assertFalse((self.tmp / cb.JOURNAL_DIR / f'{SKU}.json').exists())

    def test_below_cost(self):
        self.make_db(resale=7000)
        self.assertTrue(self.reason(self.snap(self.unit())).startswith('below_cost'))

    def test_wrong_name(self):
        self.assertEqual(self.reason(self.snap(self.unit(name='다른 상품'))), 'name_mismatch')

    def test_name_unverified_fails_closed(self):
        self.make_db(facts_name=None)
        self.assertEqual(self.reason(self.snap(self.unit())), 'name_mismatch')

    def test_cost_mismatch(self):
        self.assertEqual(self.reason(self.snap(self.unit(cost=6999))), 'cost_mismatch')

    def test_register_mismatch(self):
        b = json.loads((self.tmp / cb.BOUNDS_REL).read_text(encoding='utf-8'))
        b['skus'][SKU] = {'unit': 'u-other', 'all_in_cost_credits': 1, 'ceiling_credits': 2, 'kind': 'goods',
                          'offered_warranty_hours': 0}
        (self.tmp / cb.BOUNDS_REL).write_text(json.dumps(b), encoding='utf-8')
        self.assertEqual(self.reason(self.snap(self.unit())), 'register_mismatch:cost')

    def test_unknown_unit(self):
        self.assertEqual(self.reason(self.snap()), 'unit_unknown')

    def test_tampered_cert_rejected(self):
        u = self.unit()
        u['cert']['cert']['grade'] = 'A'
        u['grade'] = 'A'
        self.assertEqual(self.reason(self.snap(u)), 'cert_signature_rejected')

    def test_unconfirmed_purchase(self):
        self.make_db(outcome='unknown')
        self.assertEqual(self.reason(self.snap(self.unit())), 'no_confirmed_owner_batch_purchase_for_sku')

    def test_caller_sku_without_batch_decision(self):
        self.make_db(sku='Gddd00000')
        self.assertEqual(self.reason(self.snap(self.unit())), 'no_confirmed_owner_batch_purchase_for_sku')

    def test_amendment_revoked(self):
        self.make_db(revoked=True)
        self.assertEqual(self.reason(self.snap(self.unit())), 'owner_batch_amendment_revoked')

    def test_stale_snapshot(self):
        self.assertEqual(self.reason(self.snap(self.unit(), fetched_at=self.now - 3600)), 'snapshot_stale_or_undated')

    def test_source_pin_drift(self):
        p = self.tmp / cb.GENERIC6_REL
        p.write_bytes(p.read_bytes() + b'\n')
        self.assertTrue(self.reason(self.snap(self.unit())).startswith('source_mismatch'))

    def test_live_root_refused_without_flags(self):
        r = cb.apply_after_confirm(SKU, {}, root=ROOT, inspected={'ready': True})
        self.assertFalse(r['applied'])

    def test_kimchi_sku_excluded(self):
        r = cb.inspect_ready('G02f9f99c', {}, root=self.tmp, db_path=self.db)
        self.assertEqual(r['reason'], 'invalid_sku')


class ReadOnly(unittest.TestCase):
    def test_plan_existing_old4_and_production_untouched(self):
        p = cb.plan_existing(ROOT, CAPTURE)
        self.assertEqual(set(p), {'G02f9f99c', 'Ge7c7a1f6', 'Gee21123c', 'Gfb75cab6'})
        self.assertTrue(p['Ge7c7a1f6']['price_register'] and p['Ge7c7a1f6']['journal'])
        self.assertIn('STALE_CAPTURE', p['Ge7c7a1f6']['captured_inventory']['label'])
        self.assertTrue(all(v['ok'] for v in cb.source_pins(ROOT).values()))

    @classmethod
    def tearDownClass(cls):
        assert prod_hashes() == PROD_BEFORE, 'production files changed'


if __name__ == '__main__':
    unittest.main(verbosity=2)

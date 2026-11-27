"""checkout_closure tests. Temp ROOT copy + REAL owner_batch.batch_ddl lifecycle (install -> lease -> nonce ->
record_decision -> run_batch with explicit fixture kit) + UNCHANGED native v4 producer + ACTUAL generic_sku_checkout
source under the REAL forge_runner guard (agent_kit.Signer, ephemeral maroo key, worker_shim FakeRPC inventory).
No real JWT/wallet/network; production files hash-checked unchanged."""
import base64
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import checkout_bridge as cb
import checkout_closure as cc
import test_owner_batch as tob
import owner_batch as ob

sys.path.insert(0, str(cc.SCRIPTS))
import agent_kit  # noqa: E402
import maroo  # noqa: E402
import market_kit  # noqa: E402
from eth_account import Account  # noqa: E402
from eth_account.messages import encode_defunct  # noqa: E402

ROOT = cb.ROOT
SKU, OTHER = 'Gabc12345', 'Gdef67890'
NAME = '클로저 테스트 상품 (fixture)'
CREDITS, MAX_GAS = 7000, 10 ** 14
COPY = sorted(set(list(cb.PINS) + [
    cb.BOUNDS_REL, cb.CHECKOUT_ACTIVATION_REL, cb.SNAPSHOT_ACTIVATION_REL, 'adaptive_price_proposal.json',
    'price_snapshot_child.py', 'tools/generic_sku_checkout/test.py', cc.MARKET_ADDRESS_REL,
    'demand_checkout_records/Ge7c7a1f6.json', 'demand_checkout_records/Gee21123c.json',
    'demand_checkout_records/Gfb75cab6.json']))
CAPTURE = ROOT / 'evaluation/demand-pilot-50-claude/FINAL-AUTH-INVENTORY-READ-response.json'
PROD = COPY + [str(CAPTURE.relative_to(ROOT)), 'tools/generic_sku_checkout/permission.yml']


def prod_hashes():
    return {r: hashlib.sha256((ROOT / r).read_bytes()).hexdigest() for r in PROD}


PROD_BEFORE = prod_hashes()
HERE = Path(__file__).resolve().parent


def tree_hashes(root):
    return {str(x.relative_to(root)): hashlib.sha256(x.read_bytes()).hexdigest()
            for x in sorted(Path(root).rglob('*')) if x.is_file() and '__pycache__' not in x.parts
            and x.name != cc.LOCK}


def child(code, *args, wait=True):
    cmd = [sys.executable, '-c', 'import sys; sys.path.insert(0, %r)\n' % str(HERE) + code] + [str(a) for a in args]
    if wait:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=120, cwd=str(HERE))
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=str(HERE))


class Kit:
    fixture = True

    def __init__(self, sku, unit):
        self.sku, self.unit, self.n = sku, unit, 0

    def quote(self, sku):
        self.n += 1
        return dict(qid=f'q-close-{self.n}', total=CREDITS, deadline=int(time.time()) + 60, address='0x' + 'a' * 40,
                    chain_id=1, nonce=100 + self.n, unit=dict(sku=sku, unit=self.unit['unit'], kind='goods',
                                                              grade=self.unit['grade'], expires_at=None))

    pays = 0

    def pay(self, qid):
        Kit.pays += 1
        return '0x' + hashlib.sha256(qid.encode()).hexdigest()

    def confirm(self, qid):
        return dict(qid=qid, unit=self.unit['unit'], sku=self.sku, grade=self.unit['grade'], expires_at=None,
                    cost=CREDITS, name=NAME)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='cclose-'))
        self.root = self.tmp / 'root'
        for r in COPY:
            (self.root / r).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / r, self.root / r)
        self.now = time.time()
        self.market = Account.create()            # ephemeral market cert key (fixture units only)
        self.shop = maroo.Wallet.generate()       # ephemeral SDK signing key
        self.signer = agent_kit.Signer({'shop': self.shop}, self.root)
        self.dbp = self.tmp / 'r.sqlite3'
        self.con = tob.make_db(self.dbp)
        ob.install(self.con, tob.INIT, {'owner': '1575881874717548565', 'accepted': True}, self.now,
                   anchor=tob.ANCHOR)
        ob.open_lease(self.con, 'L1', 10, self.now, 3600)
        self.log = {}

    def tearDown(self):
        self.signer.http.shutdown()
        self.signer.http.server_close()
        self.con.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def unit(self, sku=SKU, uid='u-close0001aa', grade='B'):
        cert = {'unit': uid, 'sku': sku, 'shop': cc.SHOP, 'kind': 'goods', 'supplied_at': int(self.now) - 100,
                'expires_at': None, 'grade': grade}
        sig = base64.b64encode(Account.sign_message(encode_defunct(primitive=market_kit.canon(cert)),
                                                    private_key=self.market.key).signature).decode()
        return {'unit': uid, 'sku': sku, 'name': NAME, 'category': 'fixture', 'list_price': 99999, 'kind': 'goods',
                'cost': CREDITS, 'supplied_at': int(self.now) - 90, 'expires_at': None, 'grade': grade,
                'cert': {'cert': cert, 'sig': sig}}

    def snap(self, *units):
        return {'units': list(units), 'fetched_at': time.time()}

    def native_preview(self, u):
        """Native v4 price for this exact fixture cost, run on a SCRATCH copy (never chosen by the test)."""
        scratch = self.tmp / 'scratch'
        shutil.copytree(self.root, scratch)
        all_in, upper, acq = cb._cost({'facts': {}, 'credits': CREDITS, 'total_wei': CREDITS * cb.CREDIT_WEI + MAX_GAS,
                                       'quote_id': 'preview', 'tx_hash': 'preview', 'max_gas_wei': MAX_GAS})
        b = cb._strict_load(scratch / cb.BOUNDS_REL)
        b['skus'][u['sku']] = {'acquisition_wei': acq, 'all_in_cost_credits': all_in, 'ceiling_credits': 10 ** 7,
                               'cost_upper_bound_credits': upper, 'kind': 'goods', 'offered_warranty_hours': 0,
                               'unit': u['unit']}
        cb._atomic_json(scratch / cb.BOUNDS_REL, b)
        rec = cc.native_price(scratch, self.snap(u), int(time.time()))
        shutil.rmtree(scratch)
        return rec['prices'][u['sku']]

    def purchase(self, u, resale):
        """REAL run_batch: pre-pay readiness = inspect_pre_purchase; post-confirm readiness = confirmed_apply."""
        n = ob.issue_nonce(self.con, 'L1', tob.CAT, tob.DEM, self.now)
        did = ob.record_decision(self.con, tob.decision('L1', n, sku=u['sku'], resale_credits=resale,
                                                        proposed_purchase_qty=1), self.now)

        def ready(sku, facts):
            if facts is None:
                self.log['pre'] = cc.inspect_pre_purchase(sku, root=self.root, db_path=self.dbp)
                return True if self.log['pre']['ready'] else self.log['pre']['reason']
            self.log['post'] = cc.confirmed_apply(sku, self.snap(u), root=self.root, db_path=self.dbp,
                                                  now=time.time(), market_address=self.market.address)
            return True if self.log['post']['applied'] else self.log['post']['reason']
        Kit.pays = 0
        try:
            return ob.run_batch(self.con, Kit(u['sku'], u), did, gas_reserve_credits=1, max_gas_wei=MAX_GAS,
                                fresh_budget=lambda: dict(fresh=True, remaining_wei=ob.CAP_WEI), readiness=ready,
                                clock=time.time)
        except ob.Halt as e:
            return str(e)

    def approve_in_copy(self):
        """Simulates the PARENT approval flip, in the temp copy only."""
        sp = self.root / cb.SNAPSHOT_ACTIVATION_REL
        a = cb._strict_load(sp)
        a.update(accepted=True, generation_only=False)
        sp.write_text(json.dumps(a), encoding='utf-8')

    def inv_file(self, *units):
        p = self.tmp / 'inv.json'
        p.write_text(json.dumps({'units': list(units)}), encoding='utf-8')
        return p

    def oneoff(self, task, u, sku=SKU, wd='tb'):
        return cc.run_owner_oneoff(self.root, self.dbp, task, {'sku': sku, 'qty': 1}, workdir=self.tmp / wd,
                                   signer=self.signer, shop_address=self.shop.address,
                                   inventory_path=self.inv_file(u))

    def journal(self, sku=SKU):
        return (self.root / cb.JOURNAL_DIR / f'{sku}.json').read_bytes()

    def closed_loop(self):
        u = self.unit()
        native = self.native_preview(u)
        r = self.purchase(u, native['price'])
        self.assertIsInstance(r, list, (r, self.log))
        return u, native


class Positive(Base):
    def test_native_price_issuance_generic_checkout_sdk_sandbox(self):
        u, native = self.closed_loop()
        pre, post = self.log['pre'], self.log['post']
        self.assertTrue(pre['ready'], pre)
        self.assertEqual(pre['route'], 'owner_oneoff_adapter_after_confirm')
        self.assertTrue(post['applied'], post)
        self.assertEqual((post['native_price'], post['price_credits']), (native['price'], native['price']))
        self.assertNotEqual(post['native_price'], 12000)
        self.assertEqual((post['approval'], post['price_reader_mode_after']), (False, 'staging'))
        self.approve_in_copy()
        _, activation = cb._floor_fn(self.root)
        self.assertEqual(activation(str(self.root))[0], 'active')
        out = self.oneoff('task-1', u)
        self.assertEqual(out['payments_sent'], [])
        self.assertTrue(out['ok'], out)
        res = out['result']
        self.assertEqual(res.get('state'), 'completed', res)
        jwt = res['data']['checkout_jwt']
        pay = market_kit.jwt_payload(jwt, self.shop.address)          # sealed by the ephemeral SDK shop key
        self.assertEqual((pay['item'], pay['price'], pay['unit'], pay['claim']),
                         (SKU, native['price'], u['unit'], u['grade']))
        self.assertEqual(pay['cert'], u['cert'])                       # original cert preserved exactly
        self.assertTrue(cc.verify_cert(pay['cert']['cert'], pay['cert']['sig'], self.market.address))
        j1 = self.journal()
        again = self.oneoff('task-1', u, wd='tb2')
        self.assertEqual(again['raw_line'], out['raw_line'])            # unchanged JWT on retry
        self.assertEqual(self.journal(), j1)
        other = self.oneoff('task-2', u, wd='tb3')
        self.assertEqual(other['result'], {'state': 'rejected', 'reason': 'unit_reserved'})
        self.assertEqual(json.loads(self.journal())['reservations']['task-1']['state'], 'SIGNED')
        # official tool permission untouched; toolbox differs only by the DB-approved trio
        self.assertEqual(out['toolbox']['official_permission_sha256'], cb.PINS[cb.PERMISSION_REL])
        self.assertEqual(out['toolbox']['added_write'], [f'demand_checkout_records/{SKU}.json',
                                                         f'demand_checkout_records/{SKU}.json.tmp',
                                                         f'demand_checkout_records/{SKU}.json.lock'])
        self.assertEqual(cb.sha((self.root / cb.PERMISSION_REL).read_bytes()), cb.PINS[cb.PERMISSION_REL])
        print('\nCLOSED-LOOP native', native['price'], native['basis'], 'jwt.price', pay['price'])


class Negative(Base):
    def test_price_mismatch_12000_refused_and_restored(self):
        u = self.unit()
        before = {r: (self.root / r).read_bytes() for r in (cb.BOUNDS_REL, cb.CHECKOUT_ACTIVATION_REL,
                                                            cb.SNAPSHOT_ACTIVATION_REL)}
        r = self.purchase(u, 12000)
        self.assertIsInstance(r, str); self.assertIn('post', self.log, (r, self.log))
        self.assertTrue(self.log['post']['reason'].startswith('price_mismatch:native='), self.log['post'])
        self.assertEqual({k: (self.root / k).read_bytes() for k in before}, before)
        self.assertFalse((self.root / cb.JOURNAL_DIR / f'{SKU}.json').exists())

    def test_below_cost_refused(self):
        # 7200 is below the fee-inclusive floor: the REAL upstream quote gate rejects it BEFORE pay (exact reason),
        # so no pay happens, no post-confirm apply runs, and nothing is written
        before = tree_hashes(self.root)
        r = self.purchase(self.unit(), 7200)
        self.assertEqual(r, 'quote_gate:non_positive_net_or_below_cost', self.log)
        self.assertEqual(Kit.pays, 0)
        self.assertNotIn('post', self.log)
        self.assertEqual(self.con.execute('select count(*) from batch_outcomes').fetchone()[0], 0)
        self.assertFalse((self.root / cb.JOURNAL_DIR / f'{SKU}.json').exists())
        self.assertEqual(tree_hashes(self.root), before)

    def test_below_cost_halts_before_pay_in_real_quote_gate(self):
        self.assertEqual(self.purchase(self.unit(), 7000), 'quote_gate:non_positive_net_or_below_cost')

    def test_activation_tamper_blocks_signing(self):
        u, _ = self.closed_loop()
        self.approve_in_copy()
        sp = self.root / cb.SNAPSHOT_ACTIVATION_REL
        a = cb._strict_load(sp)
        a['original_bounds_sha256'] = '0' * 64
        sp.write_text(json.dumps(a), encoding='utf-8')
        j0 = self.journal()
        out = self.oneoff('task-t', u)
        self.assertEqual(out['result'], {'state': 'rejected', 'reason': 'price_unavailable'})
        self.assertEqual(self.journal(), j0)

    def test_wrong_journal_permission_denied_by_sandbox(self):
        u, _ = self.closed_loop()
        self.approve_in_copy()
        tb = cc.build_oneoff_toolbox(self.root, self.dbp, self.tmp / 'tbw')
        p = tb['tool_dir'] / 'permission.yml'
        p.write_text(p.read_text(encoding='utf-8').replace(f'{SKU}.json.tmp', 'G00000000.json.tmp'), encoding='utf-8')
        j0 = self.journal()
        out = cc.run_toolbox(tb['tool_dir'], self.root, {'task_id': 'task-w', 'data': {'sku': SKU, 'qty': 1}},
                             signer=self.signer, shop_address=self.shop.address, inventory_path=self.inv_file(u))
        self.assertEqual(out['result'], {'state': 'rejected', 'reason': 'checkout_failed'})
        self.assertEqual(self.journal(), j0)

    def test_wrong_sku_not_in_db_denied_by_sandbox(self):
        self.closed_loop()
        self.approve_in_copy()
        # OTHER is registered in the copy (registry + journal) but has NO owner-batch purchase in the DB
        a = cb._strict_load(self.root / cb.CHECKOUT_ACTIVATION_REL)
        e = dict(a['checkout_registry'][SKU], journal_id='ob_' + 'f' * 32)
        a['checkout_registry'][OTHER] = e
        cb._atomic_json(self.root / cb.CHECKOUT_ACTIVATION_REL, a)
        (self.root / cb.JOURNAL_DIR / f'{OTHER}.json').write_text(json.dumps(
            {'schema': cb.JOURNAL_SCHEMA, 'sku': OTHER, 'journal_id': e['journal_id'], 'reservations': {}}))
        j0 = self.journal(OTHER)
        self.assertEqual(cc.approved_new_sku(self.root, self.dbp), SKU)
        out = self.oneoff('task-x', self.unit(sku=OTHER, uid='u-other0002bb'), sku=OTHER)
        self.assertTrue(out['error'].startswith('caller_sku_conflicts_with_approved:'), out)
        self.assertEqual(self.journal(OTHER), j0)
        # the sandbox itself also denies it: private toolbox scoped to SKU, forced OTHER args
        tb = cc.build_oneoff_toolbox(self.root, self.dbp, self.tmp / 'tb-direct')
        self.assertEqual(tb['sku'], SKU)
        out = cc.run_toolbox(tb['tool_dir'], self.root, {'task_id': 'task-x', 'data': {'sku': OTHER, 'qty': 1}},
                             signer=self.signer, shop_address=self.shop.address,
                             inventory_path=self.inv_file(self.unit(sku=OTHER, uid='u-other0002bb')))
        self.assertNotEqual((out.get('result') or {}).get('state'), 'completed', out)
        self.assertEqual(self.journal(OTHER), j0)

    def test_pre_purchase_without_decision_and_live_root_refused(self):
        r = cc.inspect_pre_purchase(OTHER, root=self.root, db_path=self.dbp)
        self.assertEqual(r['reason'], 'no_market_ai_batch_decision_for_sku')
        self.assertFalse(cc.confirmed_apply(SKU, {}, root=ROOT, db_path=self.dbp, now=0,
                                            market_address='0x')['applied'])
        self.assertFalse(cc.run_owner_oneoff(ROOT, self.dbp, 't', {}, workdir=self.tmp, signer=None,
                                             shop_address=None, inventory_path=None)['ok'])

    def test_toolbox_refused_without_confirmed_purchase(self):
        with self.assertRaises(cc.Refuse):
            cc.build_oneoff_toolbox(self.root, self.dbp, self.tmp / 'tb0')


class KnownAndCert(unittest.TestCase):
    def test_real_cert_verified_with_actual_market_address(self):
        raw = CAPTURE.read_bytes()
        d = json.loads(raw)
        d = d.get('data', d)
        addr = cc.market_address(ROOT)
        for u in d['units']:
            c = u['cert']
            self.assertTrue(cc.verify_cert(c['cert'], c['sig'], addr), u['unit'])
            self.assertFalse(cc.verify_cert(dict(c['cert'], grade='A' if c['cert']['grade'] != 'A' else 'B'),
                                            c['sig'], addr))
            self.assertFalse(cc.verify_cert(c['cert'], c['sig'], addr, shop='other-shop'))
        self.assertEqual(CAPTURE.read_bytes(), raw)

    def test_known_four_pre_purchase_on_live_root_read_only(self):
        res = {s: cc.inspect_pre_purchase(s, root=ROOT) for s in cc.KNOWN}
        print('\nKNOWN4', json.dumps({s: (r['ready'], r['reason'], r.get('route')) for s, r in res.items()}))
        self.assertTrue(res[cc.KIMCHI]['reason'].startswith('kimchi_route_separate'))
        for s in cc.KNOWN[1:]:
            self.assertTrue(res[s]['ready'], res[s])
            self.assertNotIn('unit', json.dumps(res[s]['checks']))     # no captured unit consulted

    @classmethod
    def tearDownClass(cls):
        assert prod_hashes() == PROD_BEFORE, 'production files changed'


if __name__ == '__main__':
    unittest.main(verbosity=2)


class FinalDefects(Base):
    """CHECKOUT_FINAL_AUTHOR_BRIEF mandatory defects (fixtures only)."""

    def confirmed(self):
        u = self.unit()
        native = self.native_preview(u)
        n = ob.issue_nonce(self.con, 'L1', tob.CAT, tob.DEM, self.now)
        did = ob.record_decision(self.con, tob.decision('L1', n, sku=SKU, resale_credits=native['price'],
                                                        proposed_purchase_qty=1), self.now)
        r = ob.run_batch(self.con, Kit(SKU, u), did, gas_reserve_credits=1, max_gas_wei=MAX_GAS,
                         fresh_budget=lambda: dict(fresh=True, remaining_wei=ob.CAP_WEI),
                         readiness=lambda *a: True, clock=time.time)
        self.assertIsInstance(r, list)
        return u, native

    def apply(self, *units):
        return cc.confirmed_apply(SKU, self.snap(*units), root=self.root, db_path=self.dbp, now=time.time(),
                                  market_address=self.market.address)

    # (1) exact unit identity
    def test_valid_different_unit_same_sku_rejected_zero_writes(self):
        self.confirmed()
        wrong = self.unit(uid='u-wrong0002bb')          # validly market-signed, same SKU, NOT the purchased unit
        before = tree_hashes(self.root)
        r = self.apply(wrong)
        self.assertIs(r['applied'], False, r)
        self.assertEqual(r['reason'], 'unit_not_confirmed_purchase')
        self.assertEqual(tree_hashes(self.root), before)
        self.assertEqual(cc.txn_state(self.root), 'clean')

    def test_cost_or_grade_changed_on_confirmed_unit_rejected_zero_writes(self):
        u, _ = self.confirmed()
        before = tree_hashes(self.root)
        r = self.apply(dict(u, cost=CREDITS + 1))
        self.assertEqual((r['applied'], r['reason']), (False, 'cost_mismatch'))
        r = self.apply(self.unit(grade='A'))                # re-certified with another grade
        self.assertIs(r['applied'], False, r)
        self.assertEqual(r['reason'], 'confirmed_facts_identity_mismatch')
        self.assertEqual(tree_hashes(self.root), before)

    def test_multi_unit_snapshot_binds_exact_receipt_unit_or_fails_closed(self):
        # bridge selects the exact receipt unit; the UNCHANGED native v4 producer prices another same-SKU unit ->
        # native_unit_mismatch -> zero writes (never published under a different unit identity)
        u, _ = self.confirmed()
        before = tree_hashes(self.root)
        r = self.apply(self.unit(uid='u-wrong0002bb'), u)
        self.assertIs(r['applied'], False, r)
        self.assertIn('selected_unit_set_mismatch', r['reason'])   # exact SET check now fails closed earlier
        self.assertEqual(tree_hashes(self.root), before)
        r = self.apply(u)
        self.assertIs(r['applied'], True, r)
        self.assertEqual((r['unit'], r['published_via']), (u['unit'], 'txn_manifest+publish_pointer'))
        self.assertEqual(cc.txn_state(self.root), 'clean')

    def test_forged_cert_signature_still_rejected(self):
        u, _ = self.confirmed()
        forged = dict(u, cert=dict(u['cert'], sig=self.unit(uid='u-wrong0002bb')['cert']['sig']))
        before = tree_hashes(self.root)
        r = self.apply(forged)
        self.assertEqual((r['applied'], r['reason']), (False, 'cert_signature_rejected'))
        self.assertEqual(tree_hashes(self.root), before)

    # (2) caller without SKU
    def test_oneoff_without_sku_completes_with_db_derived_sku(self):
        u, native = self.closed_loop()
        self.approve_in_copy()
        out = cc.run_owner_oneoff(self.root, self.dbp, 'no-sku', {'qty': 1}, workdir=self.tmp / 'tb',
                                  signer=self.signer, shop_address=self.shop.address, inventory_path=self.inv_file(u))
        self.assertEqual((out.get('result') or {}).get('state'), 'completed', out)
        self.assertEqual(out['derived_sku'], SKU)

    def test_oneoff_rejects_conflicting_sku_path_and_unconfirmed_unit(self):
        u, _ = self.closed_loop()
        self.approve_in_copy()
        j0 = self.journal()
        kw = dict(signer=self.signer, shop_address=self.shop.address)
        out = cc.run_owner_oneoff(self.root, self.dbp, 't1', {'sku': OTHER, 'qty': 1}, workdir=self.tmp / 'a',
                                  inventory_path=self.inv_file(u), **kw)
        self.assertTrue(out['error'].startswith('caller_sku_conflicts_with_approved:'), out)
        out = cc.run_owner_oneoff(self.root, self.dbp, 't2', {'qty': 1, 'path': 'x.json'}, workdir=self.tmp / 'b',
                                  inventory_path=self.inv_file(u), **kw)
        self.assertEqual(out['error'], 'caller_path_or_permission_refused')
        out = cc.run_owner_oneoff(self.root, self.dbp, 't3', {'qty': 1}, workdir=self.tmp / 'c',
                                  inventory_path=self.inv_file(self.unit(uid='u-wrong0002bb')), **kw)
        self.assertEqual(out['error'], 'inventory_unit_not_confirmed_receipt')
        self.assertEqual(self.journal(), j0)

    # (3) multi-file crash safety + real OS process exclusion
    CRASH = """import checkout_closure as cc
root = sys.argv[1]
assert cc._OsLock(root).acquire()
cc._publish_locked(root, {'a.json': b'NEW-A', 'b.json': b'NEW-B', 'c/d.json': b'NEW-D'},
                   _crash_after=int(sys.argv[2]))
"""

    def crash_root(self):
        r = self.tmp / 'crash'
        (r / 'c').mkdir(parents=True)
        for rel in ('a.json', 'b.json', 'c/d.json'):
            (r / rel).write_bytes(b'OLD')
        return r

    def test_crash_between_file_writes_rolls_forward(self):
        r = self.crash_root()
        p = child(self.CRASH, r, 1)                       # dies after replacing a.json only
        self.assertEqual(p.returncode, 17, p.stderr)
        self.assertEqual([(r / x).read_bytes() for x in ('a.json', 'b.json', 'c/d.json')], [b'NEW-A', b'OLD', b'OLD'])
        self.assertEqual(cc.txn_state(r), 'committed')
        self.assertEqual(cc.reader_gate(r), 'closure_txn_incomplete:committed')    # readers/issuers fail closed
        self.assertEqual(cc.recover(r)['recovered'], 'rolled_forward')            # OS released the dead lock
        self.assertEqual([(r / x).read_bytes() for x in ('a.json', 'b.json', 'c/d.json')],
                         [b'NEW-A', b'NEW-B', b'NEW-D'])
        self.assertIsNone(cc.reader_gate(r))

    def test_crash_before_publish_pointer_discards(self):
        r = self.crash_root()
        p = child(self.CRASH, r, -1)
        self.assertEqual(p.returncode, 17, p.stderr)
        self.assertEqual(cc.txn_state(r), 'prepared')
        self.assertEqual(cc.reader_gate(r), 'closure_txn_incomplete:prepared')
        self.assertEqual(cc.recover(r)['recovered'], 'discarded_prepared')
        self.assertEqual({(r / x).read_bytes() for x in ('a.json', 'b.json', 'c/d.json')}, {b'OLD'})

    def test_two_os_processes_cannot_both_publish(self):
        u, _ = self.confirmed()
        hold = child("import checkout_closure as cc, time\nl = cc._OsLock(sys.argv[1])\n"
                     "print(l.acquire(), flush=True)\ntime.sleep(4)\n", self.root, wait=False)
        try:
            self.assertEqual(hold.stdout.readline().strip(), 'True')
            other = child("import checkout_closure as cc\nprint(cc._OsLock(sys.argv[1]).acquire(), "
                          "cc.reader_gate(sys.argv[1]))", self.root)
            self.assertEqual(other.stdout.split(), ['False', 'closure_lock_held'], other.stderr)
            before = tree_hashes(self.root)
            r = self.apply(u)
            self.assertEqual((r['applied'], r['reason']), (False, 'closure_lock_held'))
            self.assertEqual(tree_hashes(self.root), before)
        finally:
            hold.wait(timeout=30)
            hold.stdout.close()
            hold.stderr.close()
        r = self.apply(u)
        self.assertIs(r['applied'], True, r)

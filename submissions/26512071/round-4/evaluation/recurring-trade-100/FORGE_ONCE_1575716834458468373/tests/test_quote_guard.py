"""Owned tests for the native_quote_gate seam. Temp roots only (TASK/tmp), ephemeral keys, FakeRpc, fixture market;
no live writes, no real signer, no network, no forge. The executor in the worker tests is the TEST-ONLY seam harness
(tests/fixtures/seam_harness_logic.py.tmpl) wrapping the real archive5 bytes; it is the oracle for the official
market wrapper, never an installed tool."""
import hashlib, json, math, os, shutil, sqlite3, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
T = Path(__file__).resolve().parents[1]
E = T.parent
ROOT = E.parents[1]
SCRIPTS = ROOT.parents[2] / 'scripts/round4'
CAND = Path(os.environ.get('QG_CAND') or T / 'candidate')   # mutation runs only (tools/mutate_gate.py)
sys.path[:0] = [str(CAND), str(ROOT), str(E), str(SCRIPTS)]
import agent_kit as kit, forge_runner, maroo
import gas_budget_guard as gg
import recurring_trade_guard as rg
import recurring_trade_runtime as rt
import conditional_restock as cr
from test_recurring_trade_guard import FakeRpc

assert Path(rt.__file__).resolve().parent == CAND and Path(cr.__file__).resolve().parent == CAND
TMPL = (T / 'tests/fixtures/seam_harness_logic.py.tmpl').read_text(encoding='utf-8')
HELPER_SHA = hashlib.sha256((CAND / 'conditional_restock.py').read_bytes()).hexdigest()
HARNESS = TMPL.replace('@@HELPER_SHA@@', HELPER_SHA)
HARNESS_SHA = hashlib.sha256(HARNESS.encode('utf-8')).hexdigest()
V8 = ROOT / 'tools/safe_restock_100'
V8_SHA = hashlib.sha256((V8 / 'logic.py').read_bytes()).hexdigest()
A, B, C = rg.ELIGIBLE_SKUS_ORDERED
TO = '0x' + '44' * 20
DATA = '0xab'
PINNED = ['recurring_trade_guard.py', 'restock_price_integration.py']
OWNED = ['recurring_trade_runtime.py', 'demand_facts.py', 'market_runtime.py', 'conditional_restock.py']
LEASE_DEMAND = {'ids': {'d1': 'ops-1'}, 'prior': {A: None, B: None, C: None}}
DM = {'obs': ['d1'], 'sku': B, 'grade': 'A', 'max_credits': 9000, 'min_life_s': 3600}
OFFER = dict(goods=5800, storage=150, fees=40, forum_fees=10, to=TO, data=DATA, unit_grade='A', unit_kind='food')


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def mkroot(harness=HARNESS):
    (T / 'tmp').mkdir(exist_ok=True)
    d = Path(tempfile.mkdtemp(dir=T / 'tmp'))
    for f in PINNED:
        shutil.copy(ROOT / f, d / f)
    for f in OWNED:
        shutil.copy(CAND / f, d / f)
    (d / rt.STAGE).mkdir(parents=True)
    shutil.copy(ROOT / rt.STAGE / 'OWNER_APPROVAL.json', d / rt.STAGE / 'OWNER_APPROVAL.json')
    td = d / 'tools' / cr.NEW_TOOL
    td.mkdir(parents=True)
    (td / 'logic.py').write_bytes(harness.encode('utf-8'))
    perm = (V8 / 'permission.yml').read_text(encoding='utf-8').replace('name: safe_restock_100', 'name: ' + cr.NEW_TOOL)
    (td / 'permission.yml').write_text(perm, encoding='utf-8')
    (td / 'test.py').write_text("def test(run,kit):\n    assert run({},kit)['state']=='TEST_ONLY'\n", encoding='utf-8')
    shutil.copytree(ROOT / 'tools/.deprecated/safe_restock_100@5', d / 'tools/.deprecated/safe_restock_100@5')
    return d


def activation(d, init, **over):
    a = {'schema': rt.ACTIVATION_SCHEMA, 'mandate_id': rg.MANDATE_ID, 'accepted': True,
         'guard_sha256': sha(d / 'recurring_trade_guard.py'), 'runtime_sha256': sha(d / 'recurring_trade_runtime.py'),
         'demand_facts_sha256': sha(d / 'demand_facts.py'), 'market_runtime_sha256': sha(d / 'market_runtime.py'),
         'b1_sha256': sha(d / 'restock_price_integration.py'), 'executor_logic_sha256': [V8_SHA],
         'conditional_sha256': sha(d / 'conditional_restock.py'), 'conditional_logic_sha256': [HARNESS_SHA],
         'init_id': init}
    for k, v in over.items():
        if v is KeyError:
            a.pop(k)
        else:
            a[k] = v
    (d / rt.ACTIVATION).write_text(json.dumps(a), encoding='utf-8')


class Constants(unittest.TestCase):
    def test_stdlib_mirror_equals_guard(self):
        self.assertEqual(cr.MANDATE_ID, rg.MANDATE_ID)
        self.assertEqual(cr.ELIGIBLE_SKUS, rg.ELIGIBLE_SKUS)
        self.assertEqual(cr.MAX_CREDITS, rg.CAP_WEI // rg.CREDIT_WEI)
        self.assertEqual(cr.REVIEW_SECONDS, rg.REVIEW_SECONDS)
        self.assertEqual(cr.REVIEW_SECONDS, rt.LEASE_MAX_AGE)
        self.assertEqual(cr.QUOTE_TTL, rg.QUOTE_TTL)
        self.assertEqual(cr.PREINTENT_DIR, rg.PREINTENT_DIR)
        self.assertEqual((cr.LEASE, cr.LEASE_USED, cr.STAGE), (rt.LEASE, rt.LEASE_USED, rt.STAGE))
        self.assertEqual(cr.NEW_TOOL, rt.NEW_TOOL_DIR)

    def test_helper_imports_stdlib_only_under_isolated_python(self):
        code = ("import sys,json;ns={'__name__':'x'};exec(compile(open(sys.argv[1],'rb').read().decode(),'h','exec'),ns);"
                "print(json.dumps(sorted(m for m in sys.modules if 'recurring' in m or 'demand' in m)))")
        p = subprocess.run([sys.executable, '-I', '-c', code, str(CAND / 'conditional_restock.py')],
                           capture_output=True, text=True, cwd=T / 'tests')
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout), [])

    def test_harness_crlf_normalization_is_actual_crlf(self):
        raw = (ROOT / 'tools/.deprecated/safe_restock_100@5/logic.py').read_bytes()
        self.assertIn(b'\r\n', raw)
        ns = {}
        exec(compile(HARNESS.split('def run')[0].replace('import httpx', ''), 'h', 'exec'), ns)
        src = raw.decode().replace('\r\n', '\n')
        self.assertEqual((src.count(ns['OLD']), src.count(ns['A'])), (1, 1))
        self.assertEqual(raw.decode().replace('\\r\\n', '\\n').count(ns['A']), 0)   # the v2 defect: literal escapes


class GateBase(unittest.TestCase):
    """Direct helper calls with native-shaped variables (u/total/qid/deadline as the archive computes them)."""
    def setUp(self):
        self.root = mkroot()
        self.addCleanup(shutil.rmtree, self.root, True)
        (self.root / cr.PREINTENT_DIR).mkdir()
        self.now = time.time()
        self.lease_at = self.now - 5
        self.ticket()

    def ticket(self, prior=None, lease_prior=None, **over):
        t = cr.build_ticket({'sku': B, 'prior_settlement': prior}, DM,
                            {'ids': LEASE_DEMAND['ids'], 'prior': dict(LEASE_DEMAND['prior'], **{B: lease_prior})},
                            B + '.c1', lease_at=self.lease_at)
        t.update(over)
        tp = self.root / cr.TICKET
        tp.parent.mkdir(parents=True, exist_ok=True)
        tp.write_bytes(cr.canon(t))
        self.write_lease(ticket_sha256=hashlib.sha256(cr.canon(t)).hexdigest(), prior=lease_prior)
        (self.root / cr.LEASE_USED).write_text('', encoding='utf-8')
        return t

    def write_lease(self, prior=None, **kw):
        lease = dict({'at': self.lease_at, 'pid': 1,
                      'demand_first': {'ids': LEASE_DEMAND['ids'], 'prior': dict(LEASE_DEMAND['prior'], **{B: prior})}},
                     **kw)
        (self.root / cr.LEASE).write_text(json.dumps(lease, sort_keys=True), encoding='utf-8')

    def unit(self, **kw):
        return dict({'unit': 'u-new0000000', 'sku': B, 'kind': 'food', 'grade': 'A',
                     'expires_at': self.now + 86400 * 5}, **kw)

    def gate(self, N=1, prior=None, er=9000, u=None, total=6000, qid='q-1', deadline=None):
        return cr.native_quote_gate(B, N, prior, er, self.unit() if u is None else u, total, qid,
                                    int(self.now) + 100 if deadline is None else deadline, root=self.root)

    def records(self):
        return sorted(p.name for p in (self.root / cr.PREINTENT_DIR).iterdir())


class GatePositive(GateBase):
    def test_positive_writes_exclusive_record_bound_to_ticket(self):
        self.assertIsNone(self.gate())
        v = json.loads((self.root / cr.PREINTENT_DIR / f'demand_validation_{B}.c1.json').read_text())
        self.assertEqual(frozenset(v), cr.VALIDATION_KEYS)
        self.assertEqual((v['quote_id'], v['unit'], v['grade'], v['total'], v['expected_resale_credits']),
                         ('q-1', 'u-new0000000', 'A', 6000, 9000))
        self.assertEqual(v['ticket_sha256'], hashlib.sha256((self.root / cr.TICKET).read_bytes()).hexdigest())
        self.assertEqual(self.gate(qid='q-2'), 'validation_record_exists')       # x mode: never overwritten

    def test_nonfood_null_expiry_and_prior_bytes(self):
        self.ticket(prior='o-abc123', lease_prior='o-abc123')
        self.assertIsNone(self.gate(prior='o-abc123', u=self.unit(kind='goods', expires_at=None)))


class GateNegative(GateBase):
    def test_reject_matrix_writes_nothing(self):
        nan, inf = float('nan'), float('inf')
        cases = {
            'grade_unconfirmed_null': (dict(u=self.unit(grade=None)), 'grade_unconfirmed'),
            'grade_unconfirmed_empty': (dict(u=self.unit(grade='')), 'grade_unconfirmed'),
            'wrong_grade': (dict(u=self.unit(grade='B')), 'grade_mismatch'),
            'life_short': (dict(u=self.unit(expires_at=self.now + 3000)), 'remaining_life_short'),
            'expired_unit': (dict(u=self.unit(expires_at=self.now - 1)), 'remaining_life_short'),
            'expiry_bool': (dict(u=self.unit(expires_at=True)), 'expiry_malformed'),
            'expiry_nan': (dict(u=self.unit(expires_at=nan)), 'expiry_malformed'),
            'expiry_inf': (dict(u=self.unit(expires_at=inf)), 'expiry_malformed'),
            'expiry_str': (dict(u=self.unit(expires_at=str(self.now + 99999))), 'expiry_malformed'),
            'food_null_expiry': (dict(u=self.unit(expires_at=None)), 'expiry_malformed'),
            'nonfood_with_expiry': (dict(u=self.unit(kind='goods')), 'expiry_kind_mismatch'),
            'kind_missing': (dict(u=self.unit(kind=None)), 'kind_unknown'),
            'other_sku_unit': (dict(u=self.unit(sku=A)), 'quote_unit_mismatch'),
            'unit_id_bad': (dict(u=self.unit(unit='../x')), 'quote_unit_mismatch'),
            'unit_not_dict': (dict(u=['u-1']), 'quote_unit_mismatch'),
            'supplier_over_budget': (dict(total=9001, er=9500), 'over_budget'),
            'resale_over_budget': (dict(total=6000, er=9001), 'over_budget'),
            'total_bool': (dict(total=True), 'quote_total_malformed'),
            'er_float': (dict(er=9000.0), 'quote_total_malformed'),
            'qid_empty': (dict(qid=''), 'quote_id_malformed'),
            'qid_dict': (dict(qid={'quote': 'q-1'}), 'quote_id_malformed'),
            'deadline_past': (dict(deadline=int(self.now) - 1), 'quote_deadline_invalid'),
            'deadline_far': (dict(deadline=int(self.now) + 500), 'quote_deadline_invalid'),
            'deadline_float': (dict(deadline=self.now + 50.5), 'quote_deadline_invalid'),
            'bad_prior_native': (dict(prior='o-forged'), 'ticket_prior_mismatch'),
            'wrong_cycle': (dict(N=2), 'ticket_cycle_mismatch'),
            'cycle_bool': (dict(N=True), 'ticket_cycle_mismatch'),
        }
        for name, (kw, want) in cases.items():
            with self.subTest(name):
                self.assertEqual(self.gate(**kw), want)
                self.assertEqual(self.records(), [])

    def test_ticket_and_lease_failures(self):
        tp = self.root / cr.TICKET
        good = tp.read_bytes()
        checks = []
        tp.unlink()
        checks.append(('no_ticket', 'demand_ticket_missing'))
        self.assertEqual(self.gate(), 'demand_ticket_missing')
        tp.write_bytes(b'{not json')
        self.assertEqual(self.gate(), 'demand_ticket_malformed')
        tp.write_bytes(good + b' ')
        self.assertEqual(self.gate(), 'demand_ticket_noncanonical')
        t = json.loads(good)
        tp.write_bytes(cr.canon(dict(t, grade='B')))                     # canonical content tamper
        self.assertEqual(self.gate(u=self.unit(grade='B')), 'owner_lease_mismatch')
        tp.write_bytes(cr.canon(dict(t, max_credits=99999)))
        self.assertEqual(self.gate(total=20000, er=30000), 'owner_lease_mismatch')
        tp.write_bytes(cr.canon(dict(t, issued_at=t['issued_at'] - 500, not_after=t['not_after'] - 500)))
        self.assertEqual(self.gate(), 'ticket_time')                     # expired ticket
        tp.write_bytes(cr.canon(dict(t, extra=1)))
        self.assertEqual(self.gate(), 'ticket_schema')
        tp.write_bytes(good)
        self.write_lease(ticket_sha256=hashlib.sha256(good).hexdigest(), prior='o-other')
        self.assertEqual(self.gate(), 'owner_lease_mismatch')            # lease prior map disagrees
        self.write_lease(ticket_sha256=hashlib.sha256(good).hexdigest())
        (self.root / cr.LEASE_USED).unlink()
        self.assertEqual(self.gate(), 'owner_lease_mismatch')            # precheck slot not consumed
        (self.root / cr.LEASE_USED).write_text('')
        self.lease_at += 1
        self.write_lease(ticket_sha256=hashlib.sha256(good).hexdigest())
        self.assertEqual(self.gate(), 'owner_lease_mismatch')            # different lease instance
        (self.root / cr.LEASE).unlink()
        self.assertEqual(self.gate(), 'owner_lease_missing')
        self.assertEqual(self.records(), [])

    def test_stale_lease_and_halt(self):
        self.lease_at = self.now - cr.REVIEW_SECONDS - 1
        self.ticket()
        self.assertEqual(self.gate(), 'owner_lease_mismatch')
        self.lease_at = self.now - 5
        self.ticket()
        (self.root / cr.TICKET_DIR / f'HALT_{B}.c0.json').write_text('{}')
        self.assertEqual(self.gate(), 'same_quote_proof_halt')
        self.assertEqual(self.records(), [])


class Loader(unittest.TestCase):
    """Actual load_activation on temp roots: positive and missing/empty/mismatch dependency fixtures."""
    def setUp(self):
        self.root = mkroot()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.init_id = rg.RecurringLedger(self.root).initialize()

    def test_positive(self):
        activation(self.root, self.init_id)
        a = rt.load_activation(self.root)
        self.assertIsNotNone(a)
        self.assertEqual(a['conditional_logic_sha256'], [HARNESS_SHA])

    def test_dependency_fixtures_fail_closed(self):
        wl = self.root / 'tools' / cr.NEW_TOOL / 'logic.py'
        helper = self.root / 'conditional_restock.py'
        good_w, good_h = wl.read_bytes(), helper.read_bytes()
        cases = [
            ('wrapper_missing', lambda: wl.unlink(), {}),
            ('wrapper_empty', lambda: wl.write_bytes(b''), {}),
            ('wrapper_mismatch', lambda: wl.write_bytes(good_w + b'\n#x'), {}),
            ('helper_missing', lambda: helper.unlink(), {}),
            ('helper_empty', lambda: helper.write_bytes(b''), {}),
            ('helper_mismatch', lambda: helper.write_bytes(good_h + b'\n#x'), {}),
            ('pin_list_empty', lambda: None, {'conditional_logic_sha256': []}),
            ('pin_list_missing', lambda: None, {'conditional_logic_sha256': KeyError}),
            ('pin_malformed', lambda: None, {'conditional_logic_sha256': ['abc']}),
            ('helper_pin_missing', lambda: None, {'conditional_sha256': KeyError}),
        ]
        for name, mutate, over in cases:
            with self.subTest(name):
                activation(self.root, self.init_id, **over)        # pins computed from the good files first
                mutate()
                self.assertIsNone(rt.load_activation(self.root))
                wl.write_bytes(good_w)
                helper.write_bytes(good_h)
        activation(self.root, self.init_id)
        self.assertIsNotNone(rt.load_activation(self.root))


class Worker(unittest.TestCase):
    """Official forge_runner worker (worker_shim: only httpx replaced) + conditional/recurring signer + FakeRpc,
    driven through rt.conditional_call (precheck -> ticket -> worker -> retire -> same_quote_proof)."""
    def setUp(self):
        self.root = mkroot()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.init_id = rg.RecurringLedger(self.root).initialize()
        activation(self.root, self.init_id)
        us = lambda s, c, p: rt.unit_settled(self.root, s, c, p)
        rec = rg.recurring_signer(gg.guarded_signer(kit.Signer), kit.Signer, {V8_SHA}, self.init_id, us)
        S = cr.conditional_signer(rec, kit.Signer, {HARNESS_SHA}, us)
        self.key = maroo.Wallet.generate()                 # ephemeral; never a real key
        self.signer = S({'shop': self.key}, self.root)
        self.addCleanup(self.signer.http.server_close)
        self.addCleanup(self.signer.http.shutdown)
        self.rpc = FakeRpc()
        for p in (patch.object(maroo, 'rpc', self.rpc), patch.object(kit, 'log', lambda *a: None),
                  patch.object(rt, 'gas_reserve_credits', lambda r: 1),
                  patch.object(rt, 'journal_block', lambda r, s: None)):
            p.start()
            self.addCleanup(p.stop)
        self.perm = forge_runner.parse_permission((self.root / 'tools' / cr.NEW_TOOL / 'permission.yml')
                                                  .read_text(encoding='utf-8'))['permission']
        self.market = self.root / 'market.json'
        self.set_market()
        self.worker_runs = []

    def set_market(self, **offer):
        o = dict(OFFER, expires_at=int(time.time()) + 100, unit_expires_at=time.time() + 86400 * 5)
        o.update(offer)
        self.market.write_text(json.dumps({'inventory': [], 'credit_wei': rg.CREDIT_WEI, 'quotes': {}, 'confirmed': [],
                                           'log': [], 'offer': o}))

    def new_lease(self):
        for n in (rt.LEASE, rt.LEASE_USED):
            (self.root / n).unlink(missing_ok=True)
        (self.root / rt.LEASE).write_text(json.dumps({'at': time.time(), 'pid': 1, 'demand_first': LEASE_DEMAND}),
                                          encoding='utf-8')

    def base_call(self, name, args):
        if name != cr.NEW_TOOL:
            return {'ok': False, 'error': 'fixture: no other tool'}
        cap = self.signer.grant(name, self.perm, 120)
        req = {'args': args, 'market': 'https://market.ourolabs.ai', 'name': 'kimchyoungman', 'root': str(self.root),
               'shop_url': 'https://shop.test', 'entities': ['shop'], 'addresses': {'shop': self.key.address},
               'tokens': {'shop': 'fixture-token'}, 'signer': self.signer.url, 'cap': cap}
        try:
            p = subprocess.run([sys.executable, '-I', str(T / 'tests/worker_shim.py'), str(SCRIPTS),
                                str(self.root / 'tools' / name), 'call', str(self.market)], input=json.dumps(req),
                               capture_output=True, text=True, timeout=120, cwd=self.root, encoding='utf-8')
        finally:
            self.signer.revoke(cap)
        line = next((x for x in reversed(p.stdout.splitlines()) if x.startswith(forge_runner.MARK)), None)
        out = json.loads(line[len(forge_runner.MARK):]) if line else {'ok': False, 'error': p.stderr[-800:]}
        self.worker_runs.append(out)
        return out

    def call(self, dm=DM, **kw):
        self.new_lease()
        args = dict({'sku': B, 'qty': 1, 'execute': True, 'mandate_id': rg.MANDATE_ID, 'max_tokrw': 100, 'go': True,
                     'expected_resale_credits': 9000, 'gas_reserve_credits': 1, 'demand_match': dm,
                     'prior_settlement': None}, **kw)
        return rt.conditional_call(self.root, args, self.base_call, lambda *a: None, rpc=self.rpc,
                                   refresh=lambda r: None)

    def mk(self):
        return json.loads(self.market.read_text())

    def quote_issues(self):
        return sum(1 for e in self.mk()['log'] if e[:2] == ['POST', 'supply'] and 'quote' not in e[2])

    def test_positive_single_quote_chain_and_replay(self):
        out = self.call()
        r = out.get('result', {})
        print('WORKER_POSITIVE', json.dumps({k: out.get(k) for k in ('same_quote_proof',)}, ensure_ascii=False))
        self.assertEqual(r.get('state'), 'SETTLED', out)
        self.assertEqual(self.quote_issues(), 1)
        self.assertEqual(len(self.rpc.raws), 1)
        v = json.loads((self.root / cr.PREINTENT_DIR / f'demand_validation_{B}.c1.json').read_text())
        pre = json.loads((self.root / cr.PREINTENT_DIR / f'restock_intent_{B}.c1.json').read_text())
        con = sqlite3.connect(self.root / rg.DB_NAME) if (self.root / rg.DB_NAME).exists() else \
            rg.RecurringLedger(self.root).connect()
        con.row_factory = sqlite3.Row
        row = dict(con.execute('select * from intents where cycle_id=?', (B + '.c1',)).fetchone())
        con.close()
        mk = self.mk()
        self.assertEqual(len(mk['confirmed']), 1)
        ids = (v['quote_id'], pre['quote_id'], row['quote_id'], mk['confirmed'][0]['quote'], r['quote_id'])
        self.assertEqual(len(set(ids)), 1, ids)                    # validated == preintent == admitted == paid == confirmed
        proof = out['same_quote_proof']
        self.assertTrue(proof['same_quote'])
        self.assertEqual(proof['unit'], r['unit']['unit'])
        self.assertEqual(v['unit'], mk['quotes'][v['quote_id']]['unit']['unit'])  # fresh quoted unit
        self.assertEqual((v['grade'], v['kind']), ('A', 'food'))
        self.assertGreater(v['expires_at'] - v['validated_at'], DM['min_life_s'])
        total = sum(OFFER[k] for k in ('goods', 'storage', 'fees', 'forum_fees'))
        self.assertEqual((v['total'], pre['credits'], r['credits']), (total, total, total))
        self.assertEqual((row['to_addr'].lower(), int(row['value'])), (TO, total * rg.CREDIT_WEI))
        self.assertEqual((pre['to'], pre['data'], pre['wei']), (TO, DATA, str(total * rg.CREDIT_WEI)))
        self.assertEqual(mk['confirmed'][0]['tx_hash'].lower(), row_tx(self.root, B + '.c1'))
        self.assertFalse((self.root / cr.TICKET).exists())                    # one-shot ticket retired
        for _ in range(2):                                                    # replay twice: no new quote/pay
            o2 = self.call()
            self.assertNotEqual(o2.get('result', {}).get('state'), 'SETTLED')
        self.assertEqual(len(self.rpc.raws), 1)
        self.assertEqual(len(self.mk()['confirmed']), 1)
        self.assertEqual(rg.RecurringLedger(self.root).snapshot()['unresolved'], [])

    def assertZero(self, out, want, seeded=()):
        res = out.get('result') or {}
        got = res.get('reason') or out.get('error')
        self.assertIn(want, str(got), out)
        self.assertEqual(len(self.rpc.raws), 0)
        self.assertEqual(self.mk()['confirmed'], [])
        self.assertEqual(sorted(p.name for p in (self.root / cr.PREINTENT_DIR).glob('restock_intent_*')), sorted(seeded))
        self.assertEqual(sorted(p.name for p in (self.root / cr.PREINTENT_DIR).glob('demand_validation_*')), [])

    def test_negatives_zero_intent_zero_pay(self):
        cases = [
            ('wrong_grade', dict(unit_grade='B'), {}, 'grade_mismatch'),
            ('grade_unconfirmed', dict(unit_grade=None), {}, 'grade_unconfirmed'),
            ('life_short', dict(unit_expires_at=time.time() + 600), {}, 'remaining_life_short'),
            ('budget_supplier', dict(goods=9500), dict(expected_resale_credits=20000), 'over_budget'),
            ('budget_resale', {}, dict(expected_resale_credits=9001), 'over_budget'),
        ]
        for name, offer, args, want in cases:
            with self.subTest(name):
                self.set_market(**offer)
                self.assertZero(self.call(**args), want)
                self.assertEqual(self.quote_issues(), 1)                  # rejected at the authenticated quote

    def test_pre_quote_negatives(self):
        cases = [
            ('no_demand', dict(dm=None), 'demand_match_required'),
            ('unknown_obs', dict(dm=dict(DM, obs=['d9'])), 'unknown_observation'),
            ('bad_prior', dict(prior_settlement='o-forged'), 'prior_proof_mismatch'),
            ('missing_condition', dict(dm=dict(DM, grade=None)), 'demand_condition_required'),
        ]
        for name, kw, want in cases:
            with self.subTest(name):
                self.set_market()
                (self.root / rt.LEASE_USED).unlink(missing_ok=True)
                self.assertZero(self.call(**kw), want)
                self.assertEqual(self.quote_issues(), 0)
                self.assertEqual(self.worker_runs, [])

    def test_direct_worker_without_ticket_and_expired_ticket(self):
        self.new_lease()
        (self.root / rt.LEASE_USED).write_text('')
        (self.root / cr.PREINTENT_DIR).mkdir(exist_ok=True)
        args = {'sku': B, 'qty': 1, 'execute': True, 'mandate_id': rg.MANDATE_ID, 'max_tokrw': 100, 'go': True,
                'expected_resale_credits': 9000, 'gas_reserve_credits': 1}
        self.assertZero(self.base_call(cr.NEW_TOOL, args), 'demand_ticket_missing')
        lease = json.loads((self.root / rt.LEASE).read_text())
        t = cr.build_ticket({'sku': B, 'prior_settlement': None}, DM, LEASE_DEMAND, B + '.c1',
                            now=int(time.time()) - 200, lease_at=lease['at'])
        cr.write_ticket(self.root, t)
        lease['ticket_sha256'] = hashlib.sha256(cr.canon(t)).hexdigest()
        (self.root / rt.LEASE).write_text(json.dumps(lease))
        self.set_market()
        self.assertZero(self.base_call(cr.NEW_TOOL, args), 'ticket_time')

    def test_unknown_outcome_holds_before_quote(self):
        d = self.root / cr.PREINTENT_DIR
        d.mkdir(exist_ok=True)
        (d / f'restock_intent_{A}.c1.json').write_text('{}')
        (d / f'restock_result_{A}.c1.json').write_text(json.dumps({'state': 'PAYMENT_UNKNOWN'}))
        self.assertZero(self.call(), 'unresolved_outcome', seeded=[f'restock_intent_{A}.c1.json'])
        self.assertEqual(self.quote_issues(), 0)

    def test_malformed_pins_hold_before_network(self):
        wl = self.root / 'tools' / cr.NEW_TOOL / 'logic.py'
        for name, text, want in [
                ('helper_pin', HARNESS.replace(HELPER_SHA, '0' * 64), 'helper_hash_mismatch'),
                ('archive_pin', HARNESS.replace('bcb86da03c', '0000000000'), 'archive_hash_mismatch'),
                ('literal_escape_crlf', HARNESS.replace("replace('\\r\\n','\\n')", "replace('\\\\r\\\\n','\\\\n')"),
                 'deadline_anchor_mismatch')]:
            with self.subTest(name):
                self.assertNotEqual(text, HARNESS)
                wl.write_text(text, encoding='utf-8')
                self.new_lease()
                (self.root / rt.LEASE_USED).write_text('')
                (self.root / cr.PREINTENT_DIR).mkdir(exist_ok=True)
                out = self.base_call(cr.NEW_TOOL, {'sku': B, 'qty': 1, 'execute': True})
                self.assertEqual(out['result'], {'ok': False, 'state': 'HOLD', 'reason': want})
                self.assertEqual(self.mk()['log'], [])
                self.assertEqual(len(self.rpc.raws), 0)

    def test_tampered_helper_after_activation_refused_by_loader_and_worker(self):
        h = self.root / 'conditional_restock.py'
        h.write_bytes(h.read_bytes() + b'\n# tamper\n')
        self.assertIsNone(rt.load_activation(self.root))
        self.assertIn('parent_recurring_activation_required', str(self.call().get('error')))
        self.assertEqual(self.mk()['log'], [])
        self.assertEqual(len(self.rpc.raws), 0)


def row_tx(root, cycle):
    con = rg.RecurringLedger(root).connect()
    try:
        return con.execute('select o.tx_hash from intents i join outcomes o on o.intent_id=i.id where i.cycle_id=?',
                           (cycle,)).fetchone()[0].lower()
    finally:
        con.close()


if __name__ == '__main__':
    unittest.main(verbosity=2)

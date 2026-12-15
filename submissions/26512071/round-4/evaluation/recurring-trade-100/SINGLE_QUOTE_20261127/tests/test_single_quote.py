"""Owned tests for the single inside-call candidate. Temp roots only, ephemeral keys, FakeRpc, fixture market; no live
writes, no real signer, no network. The forged executor is the INSTALLED official snapshot, never owned source."""
import hashlib, json, shutil, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
T = Path(__file__).resolve().parents[1]
E = T.parent
ROOT = E.parents[1]
SCRIPTS = ROOT.parents[2] / 'scripts/round4'
CAND = T / 'candidate'
sys.path[:0] = [str(CAND), str(ROOT), str(E), str(SCRIPTS)]
import agent_kit as kit, forge_runner, maroo
import gas_budget_guard as gg
import recurring_trade_guard as rg
import recurring_trade_runtime as rt
import conditional_restock as cr
from test_recurring_trade_guard import FakeRpc

assert Path(rt.__file__).resolve().parent == CAND and Path(cr.__file__).resolve().parent == CAND
FORGED = T / 'installed_snapshot_v2'               # official forge v2 (correction), copied read-only
FORGED_SHA = hashlib.sha256((FORGED / 'logic.py').read_bytes()).hexdigest()
V8_SHA = hashlib.sha256((ROOT / 'tools/safe_restock_100/logic.py').read_bytes()).hexdigest()
A, B, C = rg.ELIGIBLE_SKUS_ORDERED
TO = '0x' + '44' * 20
PINNED = ['recurring_trade_guard.py', 'restock_price_integration.py']
OWNED = ['recurring_trade_runtime.py', 'demand_facts.py', 'market_runtime.py', 'conditional_restock.py']


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def mkroot():
    d = Path(tempfile.mkdtemp(dir=T / 'tmp'))
    for f in PINNED:
        shutil.copy(ROOT / f, d / f)
    for f in OWNED:
        shutil.copy(CAND / f, d / f)
    (d / rt.STAGE).mkdir(parents=True)
    shutil.copy(ROOT / rt.STAGE / 'OWNER_APPROVAL.json', d / rt.STAGE / 'OWNER_APPROVAL.json')
    (d / 'tools' / cr.NEW_TOOL).mkdir(parents=True)
    for f in ('logic.py', 'permission.yml', 'test.py'):
        shutil.copy(FORGED / f, d / 'tools' / cr.NEW_TOOL / f)
    shutil.copytree(ROOT / 'tools/.deprecated/safe_restock_100@5', d / 'tools/.deprecated/safe_restock_100@5')
    return d


def activation(d, init, **over):
    a = {'schema': rt.ACTIVATION_SCHEMA, 'mandate_id': rg.MANDATE_ID, 'accepted': True,
         'guard_sha256': sha(d / 'recurring_trade_guard.py'), 'runtime_sha256': sha(d / 'recurring_trade_runtime.py'),
         'demand_facts_sha256': sha(d / 'demand_facts.py'), 'market_runtime_sha256': sha(d / 'market_runtime.py'),
         'b1_sha256': sha(d / 'restock_price_integration.py'), 'executor_logic_sha256': [V8_SHA],
         'conditional_sha256': sha(d / 'conditional_restock.py'), 'conditional_logic_sha256': [FORGED_SHA],
         'init_id': init}
    for k, v in over.items():
        if v is KeyError:
            a.pop(k)
        else:
            a[k] = v
    (d / rt.ACTIVATION).write_text(json.dumps(a), encoding='utf-8')


class Base(unittest.TestCase):
    def setUp(self):
        (T / 'tmp').mkdir(exist_ok=True)
        self.root = mkroot()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.init_id = rg.RecurringLedger(self.root).initialize()


class PhaseFixture(Base):
    """Calls the ACTUAL candidate load_activation (no parallel classifier)."""
    def test_positive_all_pins(self):
        activation(self.root, self.init_id)
        self.assertIsNotNone(rt.load_activation(self.root))

    def test_negative_pins(self):
        for name, over in [('empty_logic_list', dict(conditional_logic_sha256=[])),
                           ('missing_logic', dict(conditional_logic_sha256=KeyError)),
                           ('missing_conditional_sha', dict(conditional_sha256=KeyError)),
                           ('mismatched_conditional_sha', dict(conditional_sha256='0' * 64)),
                           ('non_sha_logic', dict(conditional_logic_sha256=['x'])),
                           ('mismatched_runtime', dict(runtime_sha256='1' * 64)),
                           ('missing_demand_facts', dict(demand_facts_sha256=KeyError)),
                           ('wrong_init', dict(init_id='f' * 32))]:
            with self.subTest(name):
                activation(self.root, self.init_id, **over)
                self.assertIsNone(rt.load_activation(self.root), name)

    def test_edit_after_pin_fails_closed(self):
        activation(self.root, self.init_id)
        with open(self.root / 'conditional_restock.py', 'a', encoding='utf-8') as f:
            f.write('\n# drift\n')
        self.assertIsNone(rt.load_activation(self.root))


LEASE_DEMAND = {'ids': {'d1': 'ops-1'}, 'prior': {A: None, B: None, C: None}}
DM = {'obs': ['d1'], 'sku': B, 'grade': 'A', 'max_credits': 7000, 'min_life_s': 3600}


class Ticket(unittest.TestCase):
    def args(self, **kw):
        return dict({'sku': B, 'qty': 1, 'execute': True, 'prior_settlement': None}, **kw)

    def test_positive_exact_sku_literal(self):
        t = cr.build_ticket(self.args(), DM, LEASE_DEMAND, B + '.c1')
        self.assertEqual((t['sku'], t['cycle_id'], t['grade']), ('Gee21123c', 'Gee21123c.c1', 'A'))
        self.assertIsNone(cr.ticket_problem(t))

    def test_rejects_before_quote(self):
        cases = {
            'no_demand': (self.args(), None, LEASE_DEMAND, 'demand_match_required'),
            'missing_grade': (self.args(), dict(DM, grade=None), LEASE_DEMAND, 'demand_condition_required'),
            'missing_life': (self.args(), dict(DM, min_life_s=None), LEASE_DEMAND, 'demand_condition_required'),
            'missing_budget': (self.args(), dict(DM, max_credits=None), LEASE_DEMAND, 'demand_condition_required'),
            'unknown_obs': (self.args(), dict(DM, obs=['d9']), LEASE_DEMAND, 'unknown_observation'),
            'other_sku': (self.args(), dict(DM, sku=A), LEASE_DEMAND, 'sku_mismatch_no_substitute'),
            'v2_typo_sku': (self.args(sku='Ge21123c'), dict(DM, sku='Ge21123c'), LEASE_DEMAND, 'sku_mismatch_no_substitute'),
            'prior_wrong': (self.args(prior_settlement='o-typo'), DM, LEASE_DEMAND, 'prior_proof_mismatch'),
            'bool_budget': (self.args(), dict(DM, max_credits=True), LEASE_DEMAND, 'malformed_condition'),
            'negative_life': (self.args(), dict(DM, min_life_s=-1), LEASE_DEMAND, 'malformed_condition'),
            'nan_budget': (self.args(), dict(DM, max_credits=float('nan')), LEASE_DEMAND, 'malformed_condition'),
            'over_lifetime_cap': (self.args(), dict(DM, max_credits=cr.MAX_CREDITS + 1), LEASE_DEMAND, 'ticket_limits'),
            'no_transport': (self.args(), DM, None, 'no_transported_demand'),
            'extra_model_field': (self.args(), dict(DM, quote_id='q-1'), LEASE_DEMAND, 'model_asserted_fields_not_accepted'),
        }
        for name, (a, dm, ld, want) in cases.items():
            with self.subTest(name):
                with self.assertRaises(cr.Hold) as e:
                    cr.build_ticket(a, dm, ld, B + '.c1')
                self.assertEqual(str(e.exception), want)

    def test_ticket_time_and_schema(self):
        t = cr.build_ticket(self.args(), DM, LEASE_DEMAND, B + '.c1', now=1000)
        self.assertEqual(cr.ticket_problem(t, now=1121), 'ticket_time')
        self.assertEqual(cr.ticket_problem(dict(t, extra=1), now=1000), 'ticket_schema')
        self.assertEqual(cr.ticket_problem(dict(t, not_after=1200), now=1000), 'ticket_time')


class SignerBase(Base):
    def setUp(self):
        super().setUp()
        us = lambda s, c, p: rt.unit_settled(self.root, s, c, p)
        rec = rg.recurring_signer(gg.guarded_signer(kit.Signer), kit.Signer, {V8_SHA}, self.init_id, us)
        self.S = cr.conditional_signer(rec, kit.Signer, {FORGED_SHA}, us)
        self.key = maroo.Wallet.generate()                 # ephemeral; never a real key
        self.signer = self.S({'shop': self.key}, self.root)
        self.addCleanup(self.signer.http.server_close)
        self.addCleanup(self.signer.http.shutdown)
        self.rpc = FakeRpc()
        for p in (patch.object(maroo, 'rpc', self.rpc), patch.object(kit, 'log', lambda *a: None)):
            p.start()
            self.addCleanup(p.stop)
        self.perm = forge_runner.parse_permission((FORGED / 'permission.yml').read_text(encoding='utf-8'))['permission']

    def preintent(self, sku=A, seq=1, qid='q-1', credits=6000, exp=None):
        now = int(time.time())
        d = self.root / rg.PREINTENT_DIR
        d.mkdir(exist_ok=True)
        x = {'schema': rg.PREINTENT_SCHEMA, 'mandate_id': rg.MANDATE_ID, 'cycle_id': f'{sku}.c{seq}', 'sku': sku,
             'cycle_seq': seq, 'units': 1, 'quote_id': qid, 'credits': credits, 'wei': str(credits * rg.CREDIT_WEI),
             'to': TO, 'data': '0xab', 'quote_requested_at': now, 'quote_expires_at': exp or now + 100,
             'prior_settlement': None}
        (d / f'restock_intent_{sku}.c{seq}.json').write_text(json.dumps(x, separators=(',', ':')), encoding='utf-8')
        return x

    def pay(self, tool, credits=6000):
        cap = self.signer.grant(tool, self.perm, 120)
        try:
            return self.signer.do({'cap': cap, 'op': 'pay', 'role': 'shop', 'to': TO, 'wei': credits * rg.CREDIT_WEI,
                                   'data': '0xab'})
        finally:
            self.signer.revoke(cap)


class SignerRoute(SignerBase):
    def test_route_positive_same_ledger_then_replay_and_window_rejected(self):
        self.preintent()
        tx = self.pay(cr.NEW_TOOL)
        self.assertEqual(len(self.rpc.raws), 1)
        snap = rg.RecurringLedger(self.root).snapshot()
        self.assertEqual([(i['cycle_id'], i['outcome']) for i in snap['intents']], [(A + '.c1', 'confirmed')])
        con = rg.RecurringLedger(self.root).connect()
        self.assertEqual(con.execute('select quote_id, tool_sha256 from intents').fetchall(), [('q-1', FORGED_SHA)])
        con.close()
        self.assertTrue(tx.startswith('0x'))
        with self.assertRaises(Exception):
            self.pay(cr.NEW_TOOL)                             # no new pending intent: nothing signed
        self.assertEqual(len(self.rpc.raws), 1)

    def test_route_negatives_zero_raw(self):
        with self.assertRaises(Exception):
            self.pay(cr.NEW_TOOL)                             # no preintent
        self.preintent()
        with self.assertRaises(rg.GuardRejected):
            self.pay(rg.TOOL)                                 # old executor cannot pay in conditional mode
        with self.assertRaises(Exception):
            self.pay(cr.NEW_TOOL, credits=6001)               # tx != preintent
        (self.root / 'tools' / cr.NEW_TOOL / 'logic.py').write_text('def run(a,k):\n return 1\n', encoding='utf-8')
        with self.assertRaises(rg.GuardRejected):
            self.pay(cr.NEW_TOOL)                             # unapproved logic hash
        self.assertEqual(self.rpc.raws, [])

    def test_unknown_outcome_holds_next(self):
        self.preintent()
        with patch.object(rg.RecurringLedger, 'record_confirmed', side_effect=RuntimeError('unknown')):
            with self.assertRaises(RuntimeError):
                self.pay(cr.NEW_TOOL)
        self.preintent(sku=C, qid='q-2')
        n = len(self.rpc.raws)
        with self.assertRaises(rg.GuardRejected):
            self.pay(cr.NEW_TOOL)                             # earlier intent has no confirmed outcome
        self.assertEqual(len(self.rpc.raws), n)

    def test_live_gas_guard_alone_refuses_new_tool(self):
        S = gg.guarded_signer(kit.Signer)
        s = S({'shop': self.key}, self.root)
        self.addCleanup(s.http.server_close)
        self.addCleanup(s.http.shutdown)
        cap = s.grant(cr.NEW_TOOL, self.perm, 60)
        with self.assertRaises(gg.GuardRejected):
            s.do({'cap': cap, 'op': 'pay', 'role': 'shop', 'to': TO, 'wei': 1, 'data': ''})
        self.assertEqual(self.rpc.raws, [])

    def test_same_quote_proof_positive_and_mismatch_halts(self):
        self.preintent()
        tx = self.pay(cr.NEW_TOOL)
        t = cr.build_ticket({'sku': A, 'prior_settlement': None}, dict(DM, sku=A), LEASE_DEMAND, A + '.c1')
        sha_t = hashlib.sha256(cr.canon(t)).hexdigest()
        vp = self.root / rg.PREINTENT_DIR / f'demand_validation_{A}.c1.json'
        vp.write_text(json.dumps({'quote_id': 'q-1', 'unit': {'unit': 'u1'}, 'total': 6000, 'ticket_sha256': sha_t,
                                  'validated_at': 1}), encoding='utf-8')
        res = {'state': 'SETTLED', 'quote_id': 'q-1', 'tx_hash': tx, 'credits': 6000, 'unit': {'unit': 'u1'}}
        p = cr.same_quote_proof(self.root, A + '.c1', res, sha_t)
        self.assertEqual((p['validated_execute_quote_id'], p['paid_quote_id'], p['confirmed_quote_id'], p['same_quote']),
                         ('q-1', 'q-1', 'q-1', True))
        with self.assertRaises(cr.Hold) as e:
            cr.same_quote_proof(self.root, A + '.c1', dict(res, quote_id='q-2'), sha_t)
        self.assertEqual(str(e.exception), 'quote_id_chain_mismatch')
        self.assertTrue(cr.halted(self.root))
        with self.assertRaises(cr.Hold):
            cr.write_ticket(self.root, t)                     # HALT blocks every later ticket


class HookFlow(Base):
    def setUp(self):
        super().setUp()
        activation(self.root, self.init_id)
        (self.root / rt.LEASE).write_text(json.dumps({'at': time.time(), 'demand_first': LEASE_DEMAND}), encoding='utf-8')
        self.calls = []

    def base(self, name, args):
        tk = self.root / cr.TICKET
        self.calls.append((name, args, tk.read_bytes() if tk.exists() else None))
        return {'ok': True, 'result': {'ok': False, 'status': 'FAIL_CLOSED', 'reason': 'fixture'}}

    def args(self, **kw):
        return dict({'sku': B, 'qty': 1, 'execute': True, 'mandate_id': rg.MANDATE_ID, 'max_tokrw': 100, 'go': True,
                     'expected_resale_credits': 9000, 'gas_reserve_credits': 10 ** 9, 'demand_match': DM}, **kw)

    def test_ticket_visible_only_during_call_and_demand_match_stripped(self):
        with patch.object(rt, 'gas_reserve_credits', lambda r: 1), patch.object(rt, 'journal_block', lambda r, s: None):
            out = rt.call_hook(self.root, self.args(), self.base, lambda *a: None, tool=cr.NEW_TOOL)
        self.assertEqual(len(self.calls), 1, out)
        name, a, raw = self.calls[0]
        self.assertEqual(name, cr.NEW_TOOL)
        self.assertNotIn('demand_match', a)
        t = json.loads(raw)
        self.assertEqual((t['cycle_id'], t['grade'], t['max_credits']), (B + '.c1', 'A', 7000))
        self.assertFalse((self.root / cr.TICKET).exists())

    def test_refusals_never_call_executor(self):
        with patch.object(rt, 'gas_reserve_credits', lambda r: 1), patch.object(rt, 'journal_block', lambda r, s: None):
            r1 = rt.call_hook(self.root, self.args(demand_match=None), self.base, lambda *a: None, tool=cr.NEW_TOOL)
            r2 = rt.call_hook(self.root, self.args(), self.base, lambda *a: None, tool=rg.TOOL)
        self.assertEqual(r1['error'], 'recurring_demand:demand_match_required')
        self.assertIn('conditional_mode_requires', r2['error'])
        self.assertEqual(self.calls, [])


class ForgedWorkerVertical(SignerBase):
    """Official forge_runner worker (c2_worker_shim: only httpx replaced by the fixture market) running the INSTALLED
    forged v2 through the conditional signer. Expected: HOLD before any HTTP or payment."""
    def test_forged_v2_holds_before_network(self):
        market = self.root / 'market.json'
        market.write_text(json.dumps({'inventory': [], 'credit_wei': rg.CREDIT_WEI, 'quotes': {}, 'confirmed': [],
                                      'log': [], 'offer': dict(goods=5800, storage=150, fees=40, forum_fees=10, to=TO,
                                      data='0xab', expires_at=int(time.time()) + 100,
                                      unit_expires_at=time.time() + 86400 * 5)}))
        t = cr.build_ticket({'sku': B, 'prior_settlement': None}, DM, LEASE_DEMAND, B + '.c1')
        cr.write_ticket(self.root, t)
        cap = self.signer.grant(cr.NEW_TOOL, self.perm, 120)
        req = {'args': {'sku': B, 'qty': 1, 'execute': True, 'mandate_id': rg.MANDATE_ID, 'max_tokrw': 100, 'go': True,
                        'expected_resale_credits': 9000, 'gas_reserve_credits': 1},
               'market': 'https://market.ourolabs.ai', 'name': 'kimchyoungman', 'root': str(self.root),
               'shop_url': 'https://shop.test', 'entities': ['shop'], 'addresses': {'shop': self.key.address},
               'tokens': {'shop': 'fixture-token'}, 'signer': self.signer.url, 'cap': cap}
        try:
            p = subprocess.run([sys.executable, '-I', str(E / 'c2_worker_shim.py'), str(SCRIPTS),
                                str(self.root / 'tools' / cr.NEW_TOOL), 'call', str(market)], input=json.dumps(req),
                               capture_output=True, text=True, timeout=120, cwd=self.root, encoding='utf-8')
        finally:
            self.signer.revoke(cap)
        line = next(x for x in reversed(p.stdout.splitlines()) if x.startswith(forge_runner.MARK))
        out = json.loads(line[len(forge_runner.MARK):])
        print('FORGED_V2_WORKER', json.dumps(out, ensure_ascii=False))
        self.assertEqual(out['result'], {'ok': False, 'state': 'HOLD', 'reason': 'deadline_anchor_mismatch'})
        self.assertEqual(json.loads(market.read_text())['log'], [])
        self.assertEqual(self.rpc.raws, [])
        self.assertFalse((self.root / rg.PREINTENT_DIR).exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)

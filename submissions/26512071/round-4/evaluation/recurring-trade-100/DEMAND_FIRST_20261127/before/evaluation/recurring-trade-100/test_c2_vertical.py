"""C2 vertical: official forge_runner worker (unchanged ACL) running the INSTALLED native safe_restock_100 against a
fixture market, paying through the real recurring guard Signer (ephemeral key) + FakeRpc, then runtime evidence.
Real journals/facts are only COPIED into a temp root (hash-checked unchanged). No network, no live key, no activation."""
import hashlib, json, shutil, subprocess, sys, time, unittest, uuid
from pathlib import Path
from unittest.mock import patch
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCRIPTS = ROOT.parents[2] / 'scripts/round4'
sys.path[:0] = [str(HERE), str(ROOT), str(SCRIPTS)]
import agent_kit as kit, forge_runner, maroo
from eth_utils import keccak
import gas_budget_guard as gg
import recurring_trade_guard as rg
import recurring_trade_runtime as rt
import restock_price_integration as R
from test_recurring_trade_guard import FakeRpc

TOOL_DIR = ROOT / 'tools' / rg.TOOL
NATIVE_SHA = hashlib.sha256((TOOL_DIR / 'logic.py').read_bytes()).hexdigest()
A, B, C = rg.ELIGIBLE_SKUS_ORDERED                 # Ge7c7a1f6 (empty journal), Gee21123c, Gfb75cab6 (SIGNED sold)
TO = '0x' + '44' * 20
REAL = sorted((ROOT / 'demand_checkout_records').glob('*.json')) + sorted((HERE / 'facts').glob('*.json')) + \
    [HERE / 'VERIFIED_SOLD_UNITS.json', TOOL_DIR / 'logic.py', TOOL_DIR / 'permission.yml']
ARGS = dict(qty=1, execute=True, mandate_id=rg.MANDATE_ID, max_tokrw=100, go=True, expected_resale_credits=9000,
            gas_reserve_credits=1)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def real_rows(root):
    rows = [json.loads(p.read_text(encoding='utf-8'))[0] for p in sorted((Path(root) / 'facts').glob('o-*.json'))]
    public = [{'seq': x['seq'], 'kind': 'settle', 'round': 4, 'data': {'order': x['data']['order'],
               'shop': x['data']['shop'], 'sealed': x['sealed']}} for x in rows]
    public.append({'seq': 1, 'kind': 'settle', 'round': 4, 'data': {'order': 'o-0000000other', 'shop': 'other',
                                                                    'sealed': 'z'}})
    return rows, public


class Vertical(unittest.TestCase):
    def setUp(self):
        self.real_before = {str(p): sha(p) for p in REAL}
        self.root = HERE / 'fixture-runs' / ('c2-' + uuid.uuid4().hex)
        self.addCleanup(shutil.rmtree, self.root, True)
        shutil.copytree(TOOL_DIR, self.root / 'tools' / rg.TOOL)
        pinned = ROOT / 'tools/.deprecated/safe_restock_100@5'
        if pinned.exists():
            shutil.copytree(pinned, self.root / 'tools/.deprecated/safe_restock_100@5')
        shutil.copytree(ROOT / 'demand_checkout_records', self.root / 'demand_checkout_records')
        shutil.copytree(HERE / 'facts', self.root / 'facts')
        self.init_id = rg.RecurringLedger(self.root).initialize()
        self.Signer = rg.recurring_signer(gg.guarded_signer(kit.Signer), kit.Signer, {NATIVE_SHA}, self.init_id,
                                          lambda s, c, p: rt.unit_settled(self.root, s, c, p))
        self.key = maroo.Wallet.generate()
        self.signer = self.Signer({'shop': self.key}, self.root)
        self.addCleanup(self.signer.http.server_close)
        self.addCleanup(self.signer.http.shutdown)
        self.rpc = FakeRpc()
        for p in (patch.object(maroo, 'rpc', self.rpc), patch.object(kit, 'log', lambda *a: None)):
            p.start()
            self.addCleanup(p.stop)
        self.market = self.root / 'market.json'
        self.set_market(inventory=[], credit_wei=rg.CREDIT_WEI, quotes={}, confirmed=[], log=[],
                        offer=dict(goods=5800, storage=150, fees=40, forum_fees=10, to=TO, data='0xab',
                                   expires_at=int(time.time()) + 100, unit_expires_at=time.time() + 86400 * 5))

    def tearDown(self):
        self.assertEqual({str(p): sha(p) for p in REAL}, self.real_before, 'real journals/facts/tool never mutated')

    def set_market(self, **kw):
        s = json.loads(self.market.read_text()) if self.market.exists() else {}
        s.update(kw)
        self.market.write_text(json.dumps(s))

    def state(self):
        return json.loads(self.market.read_text())

    def worker(self, args, mode='call'):
        perm = forge_runner.parse_permission((self.root / 'tools' / rg.TOOL / 'permission.yml').read_text(
            encoding='utf-8'))['permission']
        cap = self.signer.grant(rg.TOOL, perm, 120)
        req = {'args': args, 'market': 'https://market.ourolabs.ai', 'name': 'kimchyoungman', 'root': str(self.root),
               'shop_url': 'https://shop.test', 'entities': ['shop'], 'addresses': {'shop': self.key.address},
               'tokens': {'shop': 'fixture-token'}, 'signer': self.signer.url, 'cap': cap}
        try:
            p = subprocess.run([sys.executable, '-I', str(HERE / 'c2_worker_shim.py'), str(SCRIPTS),
                                str(self.root / 'tools' / rg.TOOL), mode, str(self.market)], input=json.dumps(req),
                               capture_output=True, text=True, timeout=120, cwd=self.root, encoding='utf-8')
        finally:
            self.signer.revoke(cap)
        line = next((x for x in reversed(p.stdout.splitlines()) if x.startswith(forge_runner.MARK)), None)
        self.assertIsNotNone(line, p.stderr[-1500:])
        out = json.loads(line[len(forge_runner.MARK):])
        return out.get('result', out) if isinstance(out, dict) and 'result' in out else out

    def receipt_rpc(self, method, h):
        assert method == 'eth_getTransactionReceipt'
        return {'status': '0x1', 'transactionHash': h, 'blockNumber': '0x7b', 'gasUsed': hex(21000),
                'effectiveGasPrice': hex(10 ** 9)}

    # ------------------------------------------------------------------ positive pay flow
    def test_first_cycle_quote_pay_confirm_inventory_guard_evidence_then_same_cycle_no_double_pay(self):
        q = self.worker(dict(ARGS, sku=A, execute=False))
        self.assertEqual((q.get('ok'), q.get('state'), q.get('quote_id'), q.get('credits')), (True, 'QUOTED', 'q-1', 6000), q)
        self.assertEqual(self.rpc.raws, [])
        r = self.worker(dict(ARGS, sku=A))
        self.assertEqual(r.get('state'), 'SETTLED', r)
        self.assertEqual(len(self.rpc.raws), 1)
        self.assertEqual(r['tx_hash'], '0x' + keccak(self.rpc.raws[0]).hex())
        self.assertEqual(self.state()['confirmed'], [{'quote': 'q-2', 'tx_hash': r['tx_hash']}])   # actual key `quote`
        self.assertEqual(r['unit']['unit'], 'u-new0000001')
        snap = rg.RecurringLedger(self.root).snapshot()
        self.assertEqual([(i['cycle_id'], i['outcome']) for i in snap['intents']], [(f'{A}.c1', 'confirmed')])
        self.assertLessEqual(snap['spent_wei'], rg.CAP_WEI)
        ev = rt.acquisition_evidence(self.root, f'{A}.c1', self.receipt_rpc)
        self.assertEqual((ev['schema'], ev['sku'], ev['unit'], ev['value_wei']),
                         (R.EVIDENCE_SCHEMA, A, 'u-new0000001', 6000 * rg.CREDIT_WEI))
        self.assertEqual(ev['all_in_wei'], 6000 * rg.CREDIT_WEI + 21000 * 10 ** 9)
        for again in (dict(ARGS, sku=A), dict(ARGS, sku=A, prior_settlement='o-fake')):   # same-cycle replay
            self.assertFalse(self.worker(again).get('ok'))
        self.assertEqual(len(self.rpc.raws), 1)

    def test_closed_window_429_before_intent_no_liability(self):
        self.set_market(offer=None)
        r = self.worker(dict(ARGS, sku=A))
        self.assertEqual(r.get('status'), 'CLOSED', r)
        self.assertEqual(self.rpc.raws, [])
        self.assertFalse((self.root / 'restock_records').exists())

    def test_worker_acl_denies_writes_outside_restock_records_and_other_roles(self):
        (self.root / 'tools' / rg.TOOL / 'logic.py').write_text(
            "def run(a,k):\n o={}\n for n,f in (('journal',lambda:open('demand_checkout_records/Gee21123c.json','a')"
            ".write('x')),('buyer_pay',lambda:k.pay('0x'+'1'*40,1,role='buyer')),('rr',lambda:open("
            "'restock_records/x.json','w').write('1'))):\n  try:f();o[n]='ALLOWED'\n  except Exception as e:"
            "o[n]=type(e).__name__\n return o\n")
        (self.root / 'restock_records').mkdir()
        out = self.worker({})
        self.assertNotEqual(out.get('journal'), 'ALLOWED', out)
        self.assertNotEqual(out.get('buyer_pay'), 'ALLOWED', out)
        self.assertEqual(out.get('rr'), 'ALLOWED', out)
        self.assertEqual(self.rpc.raws, [])

    # ------------------------------------------------------------------ real SIGNED journals of sold units
    def test_real_signed_sold_unit_journal_does_not_block_new_stock(self):
        """Gee21123c's REAL journal keeps an uppercase SIGNED record for u-74c7fead8d43, an exactly verified sale
        (real sealed receipt + checkout hash). It must not block restocking that SKU."""
        rows, public = real_rows(self.root)
        recs = rt.refresh_sale_proofs(self.root, public, lambda s: [next(x for x in rows if x['seq'] == s)])
        self.assertEqual({(x['sku'], x['unit']) for x in recs}, {(B, 'u-74c7fead8d43'), (C, 'u-494435d25282')})
        self.assertIsNone(rt.journal_block(self.root, B))
        r = self.worker(dict(ARGS, sku=B))
        self.assertNotEqual(r.get('reason'), 'conflicting_offer', 'native2 blocks a verified sold SIGNED unit')
        self.assertEqual(r.get('state'), 'SETTLED', r)

    def test_unproven_signed_or_reserved_blocks_before_any_preintent(self):
        p = self.root / 'demand_checkout_records' / f'{A}.json'
        j = json.loads(p.read_text(encoding='utf-8'))
        for state in ('SIGNED', 'RESERVED'):
            j['reservations'] = {'t1': {'state': state, 'sku': A, 'unit': 'u-unsold00001', 'jwt': 'x', 'payload': {}}}
            p.write_text(json.dumps(j), encoding='utf-8')
            self.assertEqual(rt.journal_block(self.root, A), 'unresolved_checkout_reservation')
            self.assertFalse(self.worker(dict(ARGS, sku=A)).get('ok'))
        self.assertEqual(self.rpc.raws, [])
        self.assertFalse((self.root / 'restock_records').exists())

    # ------------------------------------------------------------------ sale-proof refresh + prompt
    def test_refresh_discovers_new_own_settlement_and_caches_per_order_immutably(self):
        rows, public = real_rows(self.root)
        fetched = []

        def sealed(seq):
            fetched.append(seq)
            return [next(x for x in rows if x['seq'] == seq)]
        got = rt.refresh_sale_proofs(self.root, public, sealed)
        self.assertEqual(sorted(fetched), sorted(x['seq'] for x in rows))           # own rows only
        self.assertEqual(sorted(g['order'] for g in got), sorted(x['data']['order'] for x in rows))
        d = self.root / rt.SOLD[1]
        before = {p.name: p.read_bytes() for p in d.glob('*.json')}
        fetched.clear()
        self.assertEqual(rt.refresh_sale_proofs(self.root, public, sealed), [])        # cached -> no refetch
        self.assertEqual(fetched, [])
        self.assertEqual({p.name: p.read_bytes() for p in d.glob('*.json')}, before)
        (d / f"{rows[0]['data']['order']}.json").unlink()                              # forged raw never replaces
        bad = [dict(rows[0], data=dict(rows[0]['data'], amount=1))]
        self.assertEqual(rt.refresh_sale_proofs(self.root, public, lambda s: bad), [])

    def test_prompt_fits_1500_with_every_mandatory_label_under_long_facts(self):
        facts = {'activated': True, 'gas_reserve_credits': 3, 'remaining_wei': str(10 ** 20), 'unresolved': [],
                 'skus': {s: {'next_cycle': 97, 'last_state': 'SETTLED', 'prior_sale_order': 'o-' + 'f' * 40,
                              'extra_history': ['x' * 200] * 20} for s in rg.ELIGIBLE_SKUS_ORDERED},
                 'noise': 'y' * 5000}
        text = rt.prompt(facts)
        self.assertLessEqual(len(text), 1500)
        for label in ('safe_restock_100', 'execute=true', 'mandate_id=recurring-procurement-100-v1', 'max_tokrw=100',
                      'go=true', 'qty=1', 'expected_resale_credits', 'gas_reserve_credits=3', 'prior_settlement',
                      'Never retry', 'o-' + 'f' * 40, A, B, C):
            self.assertIn(label, text)


if __name__ == '__main__':
    unittest.main()

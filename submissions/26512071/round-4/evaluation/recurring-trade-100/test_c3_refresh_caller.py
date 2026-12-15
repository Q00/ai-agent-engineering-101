"""C3: the ACTUAL review caller (rt.main 'review' -> review -> cli_collector -> collect_sales -> refresh_sale_proofs)
refreshes own sale proofs before any fact/model call, fails closed on unavailable reads, keeps cached proofs and real
journals byte-identical, and keeps per-SKU / next-same-SKU cycles exact. Temp roots only; real files hash-checked.
Synthetic sealed/journal rows below are TEST FIXTURES in a temp root, never written to the real root."""
import base64, hashlib, json, shutil, sys, unittest, uuid
from pathlib import Path
from types import ModuleType
from unittest.mock import patch
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT)]
import recurring_trade_guard as rg
import recurring_trade_runtime as rt

A, B, C = rg.ELIGIBLE_SKUS_ORDERED
REAL = sorted((ROOT / 'demand_checkout_records').glob('*.json')) + sorted((HERE / 'facts').glob('*.json')) + \
    [HERE / 'VERIFIED_SOLD_UNITS.json'] + sorted((HERE / 'sale_proofs').glob('*.json'))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def sale(root, sku, unit, order, seq, tag):
    """Fixture: SIGNED journal entry + sealed settle record that parent_sale_evidence.verify accepts."""
    jwt, salt = 'jwt-' + tag, 'salt-' + tag
    data = {'order': order, 'shop': rt.SHOP, 'sku': sku, 'item': sku, 'unit': unit, 'amount': 7000, 'claim': 'c-' + tag,
            'grade': 'A', 'checkout_hash': base64.urlsafe_b64encode(hashlib.sha256(jwt.encode()).digest()).decode().rstrip('=')}
    sealed = hashlib.sha256((salt + json.dumps(data, sort_keys=True, separators=(',', ':'), ensure_ascii=False)).encode()).hexdigest()
    jp = Path(root) / rt.JOURNALS / f'{sku}.json'
    j = json.loads(jp.read_text(encoding='utf-8')) if jp.exists() else {'reservations': {}}
    j['reservations']['t-' + tag] = {'state': 'SIGNED', 'unit': unit, 'jwt': jwt,
                                     'payload': {'item': sku, 'unit': unit, 'price': 7000, 'claim': 'c-' + tag}}
    jp.parent.mkdir(parents=True, exist_ok=True)
    jp.write_text(json.dumps(j), encoding='utf-8')
    rec = {'seq': seq, 'kind': 'settle', 'sealed': sealed, 'salt': salt, 'data': data}
    pub = {'seq': seq, 'kind': 'settle', 'round': 4, 'data': {'order': order, 'shop': rt.SHOP, 'sealed': sealed}}
    return rec, pub


def settle_cycle(root, sku, n, unit):
    d = Path(root) / rg.PREINTENT_DIR
    d.mkdir(parents=True, exist_ok=True)
    (d / f'restock_intent_{sku}.c{n}.json').write_text('{}', encoding='utf-8')
    (d / f'restock_result_{sku}.c{n}.json').write_text(json.dumps({'state': 'SETTLED', 'unit': {'unit': unit}}), 'utf-8')


class RefreshCaller(unittest.TestCase):
    def setUp(self):
        self.real_before = {str(p): sha(p) for p in REAL}
        self.root = HERE / 'fixture-runs' / ('c3-' + uuid.uuid4().hex)
        self.addCleanup(shutil.rmtree, self.root, True)
        shutil.copytree(ROOT / 'demand_checkout_records', self.root / rt.JOURNALS)
        st = self.root / rt.STAGE
        shutil.copytree(HERE / 'facts', st / 'facts')
        shutil.copy(HERE / 'VERIFIED_SOLD_UNITS.json', st / 'VERIFIED_SOLD_UNITS.json')
        if (HERE / 'sale_proofs').is_dir():
            shutil.copytree(HERE / 'sale_proofs', st / 'sale_proofs')
        self.sent = []
        op = ModuleType('operator_client')
        op.request = lambda path, body: self.sent.append(body) or {'ok': True}
        p = patch.dict(sys.modules, {'operator_client': op})
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        self.assertEqual({str(p): sha(p) for p in REAL}, self.real_before, 'real journals/facts/proofs mutated')

    def cli(self):
        rt.main(['review', '--root', str(self.root)])
        return json.loads(sorted((self.root / rt.REVIEWS).glob('*.json'))[-1].read_text(encoding='utf-8'))

    def test_cli_review_actually_invokes_refresh_before_facts(self):
        calls, order = [], []
        real_refresh, real_status = rt.refresh_sale_proofs, rt.status

        def spy(*a, **k):
            calls.append(len(a[1])); order.append('refresh')
            return real_refresh(*a, **k)
        with patch.object(rt, 'public_ledger_get', lambda *a: []), patch.object(rt, 'refresh_sale_proofs', spy), \
                patch.object(rt, 'status', lambda r: order.append('status') or real_status(r)):
            out = self.cli()
        self.assertEqual(calls, [0])
        self.assertEqual(order[:2], ['refresh', 'status'])
        self.assertEqual(out['sales'], {'public_rows': 0, 'new_proofs': []})
        self.assertEqual(out['outcome'], 'not_activated')                 # no parent activation in temp root

    def test_cli_fails_closed_when_public_ledger_unavailable(self):
        def down(*a):
            raise OSError('net')
        for get in (down, lambda *a: {'unexpected': 1}):
            with patch.object(rt, 'public_ledger_get', get), patch.object(rt, 'status', lambda r: self.fail('facts')):
                out = self.cli()
            self.assertEqual(out['outcome'], 'hold_sale_read_unavailable', out)
        self.assertEqual(self.sent, [])

    def test_cli_new_own_settlement_with_installed_fixed_order_reader_fails_closed(self):
        rec, pub = sale(self.root, A, 'u-newa0000001', 'o-aaaa00000001', 9001, 'a1')
        with patch.object(rt, 'public_ledger_get', lambda *a: {'rows': [pub]}), \
                patch.object(rt, 'status', lambda r: self.fail('facts computed after failed read')):
            out = self.cli()
        self.assertEqual(out['outcome'], 'hold_sale_read_unavailable')
        self.assertIn('restock_receipt_read_fixed_orders_only', out['error'])
        self.assertFalse((self.root / rt.FACTS / 'o-aaaa00000001.json').exists())
        self.assertEqual(self.sent, [])

    def test_cached_proofs_immutable_and_real_orders_not_refetched(self):
        st = self.root / rt.STAGE
        rows = [json.loads(p.read_text(encoding='utf-8'))[0] for p in sorted((st / 'facts').glob('o-*.json'))]
        public = [{'seq': x['seq'], 'kind': 'settle', 'round': 4,
                   'data': {'order': x['data']['order'], 'shop': x['data']['shop'], 'sealed': x['sealed']}} for x in rows]
        rt.collect_sales(self.root, lambda: public, lambda s: [next(x for x in rows if x['seq'] == s)])
        snap = {p: p.read_bytes() for p in (st / 'sale_proofs').glob('*.json')} | {p: p.read_bytes() for p in (st / 'facts').glob('*.json')}
        got = rt.collect_sales(self.root, lambda: public, lambda s: self.fail('cached order refetched'))
        self.assertEqual(got['new_proofs'], [])
        self.assertEqual({p: p.read_bytes() for p in snap}, snap)

    def test_multi_sku_and_next_same_sku_cycle_need_fresh_exact_proof(self):
        settle_cycle(self.root, A, 1, 'u-newa0000001')
        rec1, pub1 = sale(self.root, A, 'u-newa0000001', 'o-aaaa00000001', 9001, 'a1')
        before = rt.status(self.root)['skus']
        self.assertIsNone(before[A]['prior_sale_order'])                           # not yet discovered
        self.assertEqual(rt.journal_block(self.root, A), 'unresolved_checkout_reservation')
        reads = {9001: [rec1]}
        got = rt.collect_sales(self.root, lambda: [pub1], lambda s: reads[s])
        self.assertEqual(got['new_proofs'], ['o-aaaa00000001'])
        s = rt.status(self.root)['skus']
        self.assertEqual((s[A]['next_cycle'], s[A]['prior_sale_order']), (2, 'o-aaaa00000001'))
        self.assertIsNone(rt.journal_block(self.root, A))
        self.assertTrue(rt.unit_settled(self.root, A, f'{A}.c1', 'o-aaaa00000001'))
        self.assertFalse(rt.unit_settled(self.root, A, f'{A}.c1', 'o-bbbb00000002'))
        for other in (B, C):                                                        # other SKUs unaffected
            self.assertEqual(s[other], before[other])
        # cycle 2 of the same SKU: the cycle-1 proof must NOT carry over to the new unit
        settle_cycle(self.root, A, 2, 'u-newa0000002')
        s = rt.status(self.root)['skus']
        self.assertEqual((s[A]['next_cycle'], s[A]['prior_sale_order']), (3, None))
        self.assertFalse(rt.unit_settled(self.root, A, f'{A}.c2', 'o-aaaa00000001'))
        rec2, pub2 = sale(self.root, A, 'u-newa0000002', 'o-aaaa00000002', 9002, 'a2')
        reads[9002] = [rec2]
        self.assertEqual(rt.collect_sales(self.root, lambda: [pub1, pub2], lambda s: reads[s])['new_proofs'],
                         ['o-aaaa00000002'])
        self.assertTrue(rt.unit_settled(self.root, A, f'{A}.c2', 'o-aaaa00000002'))
        self.assertEqual(rt.status(self.root)['skus'][A]['prior_sale_order'], 'o-aaaa00000002')


if __name__ == '__main__':
    unittest.main()

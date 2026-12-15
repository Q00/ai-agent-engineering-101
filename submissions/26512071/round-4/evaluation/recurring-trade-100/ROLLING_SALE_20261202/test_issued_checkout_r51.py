"""r51: issued checkouts come from SIGN_JOURNAL (not the activation) and reach the converse facts. Offline, no network."""
import importlib.util, json, sys, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
SALE = HERE.parent / 'OWNER_BATCH_1575881874717548565' / 'SALE_NATIVE_OPUS_20261201'
sys.path.insert(0, str(SALE))
spec = importlib.util.spec_from_file_location('sale_service_r51', HERE / 'staged' / 'sale_service.py')
ss = importlib.util.module_from_spec(spec); sys.modules['sale_service_r51'] = ss
ss.__file__ = str(SALE / 'sale_service.py'); spec.loader.exec_module(ss)
NOW = 1_000_000.0


def rec(event, task, unit, at, **kw):
    return dict(kw, event=event, task=task, unit=unit, sku='G18ec050a', grade='B', price=15322, at=at)


class T(unittest.TestCase):
    def rt(self, rows, offers=()):
        d = Path(tempfile.mkdtemp())
        (d / 'SIGN_JOURNAL.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows), encoding='utf-8')
        rt = ss.SaleRuntime.__new__(ss.SaleRuntime)
        rt.dir, rt.clock, rt.activation = d, (lambda: NOW), {}
        ss.offers_of = lambda a: list(offers)
        return rt

    def rows(self):
        return [rec('PRESIGN', 't1', 'u-1', NOW - 600, buyer_claim_unverified='안요한-bd91'),
                rec('SIGNED', 't1', 'u-1', NOW - 590, deadline=NOW + 3600, signed_price=15322),
                rec('PRESIGN', 't0', 'u-0', NOW - 9000, buyer_claim_unverified='x'),
                rec('SIGNED', 't0', 'u-0', NOW - 8990, deadline=NOW - 10, signed_price=1)]

    def test_issued_not_in_activation_is_listed(self):
        out = self.rt(self.rows()).issued_checkouts('안요한-bd91')
        self.assertEqual([c['unit'] for c in out], ['u-1'])
        c = out[0]
        self.assertTrue(c['issued_to_this_customer'])
        self.assertEqual((c['price_credits'], c['grade'], c['sku']), (15322, 'B', 'G18ec050a'))
        self.assertTrue(c['issued_kst'] and c['pay_by_kst'])

    def test_other_customer_flag_false(self):
        self.assertFalse(self.rt(self.rows()).issued_checkouts('누군가')[0]['issued_to_this_customer'])
        self.assertFalse(self.rt(self.rows()).issued_checkouts(None)[0]['issued_to_this_customer'])

    def test_expired_skipped(self):
        self.assertNotIn('u-0', [c['unit'] for c in self.rt(self.rows()).issued_checkouts()])

    def test_sold_unit_skipped_when_inventory_known(self):
        self.assertEqual(self.rt(self.rows()).issued_checkouts(None, {'u-9': {}}), [])
        self.assertEqual(len(self.rt(self.rows()).issued_checkouts(None, {'u-1': {}})), 1)

    def test_latest_signed_per_unit(self):
        rows = self.rows() + [rec('SIGNED', 't2', 'u-1', NOW - 10, deadline=NOW + 7200, signed_price=14862)]
        out = self.rt(rows).issued_checkouts()
        self.assertEqual([c['price_credits'] for c in out if c['unit'] == 'u-1'], [14862])

    def test_aborted_only_not_listed(self):
        rows = [rec('PRESIGN', 't3', 'u-3', NOW - 5), rec('ABORTED_AFTER_CLAIM', 't3', 'u-3', NOW - 2)]
        self.assertEqual(self.rt(rows).issued_checkouts(), [])

    def test_bad_journal_is_empty(self):
        rt = self.rt([])
        (rt.dir / 'SIGN_JOURNAL.jsonl').write_text('not json\n', encoding='utf-8')
        self.assertEqual(rt.issued_checkouts(), [])

    def test_real_journal_readonly(self):
        rt = ss.SaleRuntime.__new__(ss.SaleRuntime)
        rt.dir = SALE / 'service_state'
        import time as _t
        rt.clock, rt.activation = _t.time, json.loads((rt.dir / 'SALE_SERVICE_ACTIVATION.json').read_text(encoding='utf-8'))
        ss.offers_of = lambda a: a.get('offers') or []
        out = rt.issued_checkouts()
        print('\n  live pending from journal:', [(c['sku'], c['price_credits'], c['pay_by_kst']) for c in out])
        self.assertIsInstance(out, list)


if __name__ == '__main__':
    unittest.main()

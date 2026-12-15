"""B1: owned new-lot fact -> bounds rebind -> genuine frozen-v4 refresh -> reader -> publisher.
Fixture roots only (test_price_consumers.Consumers); the real pipeline produces every proposal. No live files."""
import copy
import hashlib
import json
import os
import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'evaluation/market-pricing-claude'), str(ROOT)]
import test_price_consumers as C          # noqa: E402
import restock_price_integration as R     # noqa: E402

T, ps, pr = C.T, C.ps, C.pr
K, TI = C.K, C.TI
OLD, NEW = 'u-dd53f4c44960', 'u-0123456789ab'
TX = '0x' + 'ab' * 32
SHOP = 'kimchyoungman'
SOURCES = ('price_snapshot.py', 'price_snapshot_child.py', 'frozen/adaptive_price_refresh@4.logic.py',
           'price_reader.py', 'price_refresh_hook.py')


def evidence(value=9400 * 10 ** 15 + 123, gas_used=63000, egp=10 ** 9, max_gas=300000 * 5 * 10 ** 9, **over):
    e = {'schema': R.EVIDENCE_SCHEMA, 'confirmed': True, 'sku': TI, 'unit': NEW, 'shop': SHOP, 'kind': 'goods',
         'tx_hash': TX, 'quote': {'quote_id': 'q-1', 'sku': TI, 'unit': NEW, 'value_wei': value},
         'receipt': {'tx_hash': TX, 'status': 1, 'block_number': 123, 'gas_used': gas_used,
                     'effective_gas_price_wei': egp},
         'value_wei': value, 'max_gas_wei': max_gas,
         'all_in_wei': value + gas_used * egp, 'all_in_upper_wei': value + max_gas}
    e.update(over)
    return e


def new_inventory(unit=NEW, grade='C', **cert_over):
    inv = T.inventory()
    for u in inv['units']:
        if u['sku'] == TI:
            u['unit'], u['grade'] = unit, grade
            u['cert']['cert'].update(unit=unit, grade=grade)
            u['cert']['cert'].update(cert_over)
    return inv


def tree(root):
    out = {}
    for d, _, fs in os.walk(root):
        for f in fs:
            p = os.path.join(d, f)
            with open(p, 'rb') as fh:
                out[os.path.relpath(p, root)] = hashlib.sha256(fh.read()).hexdigest()
    return out


class B1(C.Consumers):
    def setUp(self):
        super().setUp()
        self.good()
        self.activate()
        for rel in ('checkout_journal.json', 'demand_checkout_records/o-1.json'):   # stand-in signed journals
            os.makedirs(os.path.dirname(os.path.join(self.root, rel)) or self.root, exist_ok=True)
            with open(os.path.join(self.root, rel), 'w') as f:
                json.dump({'state': 'Signed', 'unit': OLD}, f)
        self.calls, self.seen = [], []
        self.srcs = {f: ps.sha_file(os.path.join(ROOT, f)) for f in SOURCES}

    def refresh(self, root):                     # genuine stage: current bounds file, fresh new-lot inventory
        return ps.propose(root, ps.load_bounds(root), T.ledger(T.c_rows([7000, 7600, 8000])),
                          T.inv_ok(new_inventory()), T.NOW, ('https://own-shop.example',))

    def call_tool(self, name, args):
        self.calls.append((name, args))
        self.seen.append(pr.price_for(self.root, TI, grades={NEW: 'C'}))
        return {'ok': True, 'result': {'ok': True}}

    def run_t(self, ev=None, inv=None, refresh=None):
        return R.transition(self.root, evidence() if ev is None else ev,
                            T.inv_ok(new_inventory() if inv is None else inv), refresh or self.refresh,
                            self.call_tool, allowed_skus=(TI,), shop=SHOP)

    def test_positive_new_unit_greater_cost_genuine_native_price(self):
        b0, a0, before = ps.load_bounds(self.root), ps.strict_load(os.path.join(self.root, ps.ACTIVATION)), tree(self.root)
        self.assertEqual(pr.price_for(self.root, TI, grades={OLD: 'C'}), 9692)
        out = self.run_t()
        self.assertEqual(out['status'], 'published', out)
        b1 = ps.load_bounds(self.root)
        s = b1['skus'][TI]
        self.assertEqual((s['unit'], s['all_in_cost_credits'], s['cost_upper_bound_credits']), (NEW, 9401, 9402))
        self.assertEqual(s['acquisition_wei']['all_in_wei'], 9400 * 10 ** 15 + 123 + 63000 * 10 ** 9)
        self.assertEqual(s['acquisition_wei']['tx_hash'], TX)
        self.assertEqual({k: v for k, v in s.items() if k not in R.REBOUND}, {k: v for k, v in b0['skus'][TI].items()
                                                                              if k not in R.REBOUND})
        self.assertEqual({k: v for k, v in b1.items() if k != 'skus'}, {k: v for k, v in b0.items() if k != 'skus'})
        self.assertEqual({k: v for k, v in b1['skus'].items() if k != TI}, {k: v for k, v in b0['skus'].items() if k != TI})
        rec = ps.strict_load(os.path.join(self.root, ps.PROPOSAL))
        e, n = rec['prices'][TI], rec['raw_native_output']['prices'][TI]
        self.assertEqual((e['unit'], e['price']), (NEW, n['price']))
        self.assertGreaterEqual(e['price'], pr.floor_price(9402, b1['seller_fee']))
        self.assertEqual(pr.floor_price(9402, b1['seller_fee']), 9710)
        self.assertEqual(pr.price_for(self.root, TI, grades={NEW: 'C'}), e['price'])
        self.assertIsNone(pr.price_for(self.root, TI, grades={OLD: 'C'}))            # old unit no longer priced
        self.assertIsNone(pr.price_for(self.root, TI, grades={NEW: 'B'}))            # fresh grade bound
        self.assertEqual(pr.price_for(self.root, K, grades={'u-e5500db82f4b': 'C'}), 7300)
        self.assertEqual(self.calls, [('publish_shop_card', {})])
        self.assertEqual(self.seen, [e['price']])
        a1 = ps.strict_load(os.path.join(self.root, ps.ACTIVATION))
        self.assertEqual({k: v for k, v in a1.items() if k != 'original_bounds_sha256'},
                         {k: v for k, v in a0.items() if k != 'original_bounds_sha256'})
        self.assertEqual(a1['original_bounds_sha256'], ps.sha_file(os.path.join(self.root, ps.BOUNDS)))
        after = tree(self.root)
        changed = {k for k in set(before) | set(after) if before.get(k) != after.get(k)}
        self.assertEqual(changed, {ps.BOUNDS, os.path.normpath(ps.ACTIVATION), ps.PROPOSAL})   # journals untouched
        self.assertEqual({f: ps.sha_file(os.path.join(ROOT, f)) for f in SOURCES}, self.srcs)
        self.assertFalse(os.path.exists(os.path.join(self.root, R.LEASE)))

    def test_old_proposal_rejected_after_transition_and_stale_racer(self):
        old_bounds, old_prop = ps.load_bounds(self.root), open(os.path.join(self.root, ps.PROPOSAL), 'rb').read()
        self.run_t()
        with open(os.path.join(self.root, ps.PROPOSAL), 'wb') as f:                  # replay old accepted proposal
            f.write(old_prop)
        for g in ({OLD: 'C'}, {NEW: 'C'}, None):
            self.assertIsNone(pr.price_for(self.root, TI, grades=g))
        ps.propose(self.root, old_bounds, T.ledger(T.c_rows([7000, 7600, 8000])), T.inv_ok(), T.NOW,
                   ('https://own-shop.example',))                                    # racer that loaded old bounds
        self.assertIsNone(pr.price_for(self.root, TI, grades={OLD: 'C'}))
        self.assertIsNone(pr.price_for(self.root, TI, grades={NEW: 'C'}))
        self.assertEqual(pr.price_for(self.root, K, grades={'u-e5500db82f4b': 'C'}), 7300)

    def test_mid_write_failure_fails_closed_then_resumes(self):
        real, n = ps.atomic_write, []

        def flaky(path, obj):
            n.append(path)
            if path.endswith('SNAPSHOT_ACTIVATION.json'):
                raise OSError('crash before activation pin')
            return real(path, obj)
        with mock.patch.object(R, '_write', flaky):
            with self.assertRaises(OSError):
                self.run_t()
        self.assertEqual(pr.activation(self.root)[0], 'closed')
        for sku, g in ((TI, {OLD: 'C'}), (TI, {NEW: 'C'}), (K, None)):
            self.assertIsNone(pr.price_for(self.root, sku, legacy=20000, grades=g))
        self.assertFalse(os.path.exists(os.path.join(self.root, R.LEASE)))
        with self.assertRaises(R.Rejected):                                          # different lot cannot resume
            self.run_t(ev=evidence(value=9500 * 10 ** 15))
        self.assertEqual(self.run_t()['status'], 'published')                       # same exact lot resumes

    def test_refresh_failure_or_unaccepted_never_prices(self):
        def boom(root):
            raise RuntimeError('ledger down')
        out = self.run_t(refresh=boom)
        self.assertEqual(out['status'], 'refresh_failed')
        self.assertEqual(pr.state(self.root), ('active', {}))
        self.assertEqual(self.calls, [])

        def old_inv(root):                                                           # refresh sees no new unit
            return ps.propose(root, ps.load_bounds(root), T.ledger(T.c_rows([7000])), T.inv_ok(), T.NOW, ())
        self.assertEqual(self.run_t(refresh=old_inv)['status'], 'not_priced')         # same-lot retry allowed
        with self.assertRaises(R.Rejected):
            self.run_t(ev=evidence(value=9500 * 10 ** 15))                            # other lot on same unit
        self.assertIsNone(pr.price_for(self.root, TI, grades={NEW: 'C'}))
        self.assertIsNone(pr.price_for(self.root, TI, grades={OLD: 'C'}))
        self.assertEqual(self.calls, [])

    def test_rejections_write_nothing(self):
        ev = evidence()
        bad_ev = [
            evidence(confirmed=False), evidence(receipt=None), evidence(quote=None),
            evidence(tx_hash='0x' + 'cd' * 32), evidence(tx_hash='abc'),
            evidence(receipt=dict(ev['receipt'], status=0)),
            evidence(receipt=dict(ev['receipt'], gas_used=True)),
            evidence(quote=dict(ev['quote'], unit='u-other')), evidence(quote=dict(ev['quote'], value_wei=1)),
            evidence(value_wei=float(ev['value_wei'])), evidence(value_wei=True), evidence(value_wei=float('nan')),
            evidence(value_wei=-5), evidence(all_in_wei=ev['all_in_wei'] - 1), evidence(all_in_upper_wei=10 ** 18),
            evidence(max_gas=10),                                                    # reservation < actual gas fee
            evidence(unit=OLD, quote=dict(ev['quote'], unit=OLD)),                   # unchanged old unit
            evidence(sku=K), evidence(kind='food'), evidence(shop='other'),
            evidence(value=20000 * 10 ** 15),                                        # floor above owner ceiling
            dict((k, v) for k, v in ev.items() if k != 'all_in_wei'), 'not-a-dict',
        ]
        bad_inv = [T.inventory(), new_inventory(grade='Z'), new_inventory(shop='other'),
                   new_inventory(sku=K), new_inventory(unit='u-x'), new_inventory(kind='food')]
        bad_inv[5]['units'][0]['cert']['cert']['kind'] = 'food'
        before = tree(self.root)
        for e in bad_ev:
            with self.subTest(e=str(e)[:80]), self.assertRaises(R.Rejected):
                self.run_t(ev=e)
        for i, inv in enumerate(bad_inv):
            with self.subTest(inv=i), self.assertRaises(R.Rejected):
                self.run_t(inv=inv)
        stale = T.inv_ok(new_inventory())
        stale['fetched_at'] -= R.INVENTORY_MAX_AGE + 1
        forged = T.inv_ok(new_inventory())
        forged['raw']['units'][0]['grade'] = 'A'                                     # raw no longer matches sha
        for inv in (stale, forged, {'ok': False}):
            with self.assertRaises(R.Rejected):
                R.transition(self.root, evidence(), inv, self.refresh, self.call_tool, allowed_skus=(TI,), shop=SHOP)
        with self.assertRaises(R.Rejected):                                          # default approval list
            R.transition(self.root, evidence(sku='Gzzzzzzzz'), T.inv_ok(new_inventory()), self.refresh, self.call_tool)
        open(os.path.join(self.root, R.LEASE), 'w').close()
        with self.assertRaises(R.Rejected):
            self.run_t()
        os.unlink(os.path.join(self.root, R.LEASE))
        self.activate(accepted=False)                                                # never transition non-active
        with self.assertRaises(R.Rejected):
            self.run_t()
        self.activate()
        self.assertEqual(tree(self.root), before)
        self.assertEqual(self.calls, [])


if __name__ == '__main__':
    unittest.main()

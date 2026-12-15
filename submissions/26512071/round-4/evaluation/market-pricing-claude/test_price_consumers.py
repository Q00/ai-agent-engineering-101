"""Consumer stage: hardened shared reader (price_reader.py), owned desk overlay, owned lazy hook.
Same real pipeline as test_price_snapshot.py (frozen v4 in its child) produces every proposal used here.
Run separately from test_price_snapshot.py (it moves that module's NOW to the real clock)."""
import json
import os
import shutil
import sys
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import test_price_snapshot as T       # noqa: E402
import price_snapshot as ps           # noqa: E402
import price_reader as pr             # noqa: E402
import price_refresh_hook as hook     # noqa: E402
import customer_desk                  # noqa: E402

K, TI = T.KIMCHI, T.TISSUE
CLOSURE_FILES = ('price_snapshot.py', 'price_snapshot_child.py', 'frozen/adaptive_price_refresh@4.logic.py')


class Consumers(T.Base):
    def setUp(self):
        super().setUp()
        self.old_now, T.NOW = T.NOW, int(time.time())
        for f in CLOSURE_FILES:
            os.makedirs(os.path.dirname(os.path.join(self.root, f)), exist_ok=True)
            shutil.copy(os.path.join(ROOT, f), os.path.join(self.root, f))

    def tearDown(self):
        T.NOW = self.old_now
        super().tearDown()

    def activate(self, accepted=True, **over):
        a = dict(ps.closure_hashes(self.root), schema=ps.ACTIVATION_SCHEMA, owner_message_id='1575301022505508996')
        if accepted:
            a.update(accepted=True, reader_sha256=ps.sha_file(pr.__file__))
        else:
            a.update(accepted=False, generation_only=True)
        a.update(over)
        with open(os.path.join(self.root, ps.ACTIVATION), 'w') as f:
            json.dump(a, f)

    def good(self):
        rec = self.propose(T.c_rows([7000, 7600, 8000]))
        self.assertEqual(rec['status'], 'accepted')
        return rec

    def rewrite(self, fn):
        p = os.path.join(self.root, ps.PROPOSAL)
        rec = ps.strict_load(p)
        fn(rec)
        ps.atomic_write(p, rec)


class Reader(Consumers):
    def test_active_positive_and_price_for(self):
        self.good()
        self.activate()
        self.assertEqual(pr.state(self.root), ('active', {K: 7300, TI: 9692}))
        self.assertEqual(pr.price_for(self.root, K, legacy=7500, grades={'u-e5500db82f4b': 'C'}), 7300)

    def test_staging_keeps_only_legacy_and_closed_fails(self):
        self.good()
        self.activate(accepted=False)
        self.assertEqual(pr.state(self.root), ('staging', {}))
        self.assertEqual(pr.price_for(self.root, K, legacy=7500), 7500)
        self.assertIsNone(pr.price_for(self.root, K, legacy=None))
        self.activate(accepted=False, generation_only=False)                  # neither staging nor accepted
        self.assertEqual(pr.price_for(self.root, K, legacy=7500), None)
        self.activate(accepted=True, generation_only=True)                    # mode flag cannot self-approve
        self.assertEqual(pr.state(self.root)[0], 'closed')
        self.activate(reader_sha256='0' * 64)
        self.assertEqual(pr.state(self.root)[0], 'closed')
        with open(os.path.join(self.root, ps.ACTIVATION), 'w') as f:
            f.write('{"schema": NaN}')
        self.assertIsNone(pr.price_for(self.root, K, legacy=7500))
        os.unlink(os.path.join(self.root, ps.ACTIVATION))
        self.assertIsNone(pr.price_for(self.root, K, legacy=7500))

    def test_self_reported_metadata_is_rechecked(self):
        self.good()
        self.activate()
        self.rewrite(lambda r: r['prices'][K].update(price=7400))             # != raw native output
        self.assertEqual(pr.state(self.root), ('active', {TI: 9692}))
        self.rewrite(lambda r: r['raw_native_output']['prices'][K].update(price=7400))   # raw hash now wrong
        self.assertEqual(pr.state(self.root), ('active', {}))
        self.good()
        self.rewrite(lambda r: r['ledger_status'].update(gaps=[[1, 2]]))
        self.assertEqual(pr.state(self.root), ('active', {}))
        self.good()
        self.rewrite(lambda r: r['inventory_status'].update(fetched_at=r['generated_at'] - 4000))
        self.assertEqual(pr.state(self.root), ('active', {}))
        self.good()
        self.assertEqual(pr.state(self.root, grades={'u-e5500db82f4b': 'B', 'u-dd53f4c44960': 'C'})[1], {TI: 9692})
        self.assertEqual(pr.state(self.root, now=T.NOW + 3601), ('active', {}))


class Desk(Consumers):
    def offers(self):
        inv = T.inventory()
        cat = [{'sku': u['sku'], 'name': u['name'], 'list_price': u['list_price']} for u in inv['units']]
        prices = customer_desk.snapshot_prices(self.root, {K: 7500, TI: 20000}, inv)
        return {o['sku']: o['price'] for o in customer_desk.snapshot(inv, cat, set(), time.time(), prices)}

    def test_desk_facts_follow_reader_mode(self):
        self.good()
        self.activate(accepted=False)
        self.assertEqual(self.offers(), {K: 7500, TI: 20000})                 # explicit staging only
        self.activate()
        self.assertEqual(self.offers(), {K: 7300, TI: 9692})                  # same real proposal
        os.unlink(os.path.join(self.root, ps.ACTIVATION))
        self.assertEqual(self.offers(), {})                                   # closed: never catalog/legacy


class Hook(Consumers):
    def call_tool(self, name, args):
        assert name == 'shop_inventory_read' and args == {}
        return {'ok': True, 'result': {'status': 200, 'inventory': T.inventory()}}

    def fetch(self):
        # Full-history API fixture must start at seq1 (after=0), not a bounded seq100 tail.
        rows = T.chain(T.c_rows([7000, 7600, 8000], start=1))
        return lambda url, params: [r for r in rows if r['seq'] > params['after']]

    def test_inactive_in_staging(self):
        self.activate(accepted=False)
        self.assertEqual(hook.maybe_refresh(self.root, self.call_tool, fetch=self.fetch()), 'inactive')
        self.assertFalse(os.path.exists(os.path.join(self.root, ps.PROPOSAL)))

    def test_active_refresh_then_throttled_and_single_flight(self):
        self.activate()
        self.assertEqual(hook.maybe_refresh(self.root, self.call_tool, fetch=self.fetch(), background=False), 'accepted')
        self.assertEqual(pr.state(self.root), ('active', {K: 7300, TI: 9692}))
        self.assertEqual(hook.maybe_refresh(self.root, self.call_tool, fetch=self.fetch()), 'fresh')
        os.unlink(os.path.join(self.root, hook.STAMP))
        out = []
        ts = [threading.Thread(target=lambda: out.append(hook.maybe_refresh(self.root, self.call_tool, fetch=self.fetch(),
                                                                            background=False))) for _ in range(5)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(sorted(out).count('accepted'), 1, out)

    def test_failed_refresh_supersedes_and_fails_closed(self):
        self.activate()
        hook.maybe_refresh(self.root, self.call_tool, fetch=self.fetch(), background=False)
        os.unlink(os.path.join(self.root, hook.STAMP))

        def broken(name, args):
            return {'ok': False, 'error': 'down'}
        self.assertEqual(hook.maybe_refresh(self.root, broken, fetch=self.fetch(), background=False), 'rejected')
        self.assertEqual(pr.state(self.root), ('active', {}))


if __name__ == '__main__':
    unittest.main()
